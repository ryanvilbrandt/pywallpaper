"""wx-free wallpaper selection, rendering, application, and preload work."""

import ctypes
import logging
import os
import re
import time
from configparser import ConfigParser
from dataclasses import dataclass
from enum import Enum, auto
from typing import Any

import win32api
import win32evtlog
import win32evtlogutil
from PIL import Image, ImageDraw, ImageFont, UnidentifiedImageError

from db import Db
from image_utils import get_common_color, has_transparency


SPI_SET_DESKTOP_WALLPAPER = 0x14
logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class RenderOptions:
    add_filepath: bool
    left_padding: int
    right_padding: int
    top_padding: int
    bottom_padding: int


@dataclass(frozen=True)
class WallpaperJobRequest:
    request_id: int
    file_list: str
    requested_file_path: str | None
    preloaded_file_path: str | None
    preloaded_temp_file_path: str | None
    redo_colors: bool
    add_to_history: bool
    preload_next: bool
    delete_missing_images: bool
    use_common_color_cache: bool
    render_options: RenderOptions


class WallpaperJobStatus(Enum):
    SUCCESS = auto()
    RETRY = auto()
    ERROR = auto()


@dataclass(frozen=True)
class WallpaperJobResult:
    request_id: int
    status: WallpaperJobStatus
    applied_file_path: str | None = None
    next_file_path: str | None = None
    next_temp_file_path: str | None = None
    user_message: str | None = None


@dataclass(frozen=True)
class RenderOutcome:
    status: WallpaperJobStatus
    temp_file_path: str | None = None
    user_message: str | None = None

    @classmethod
    def success(cls, temp_file_path: str) -> "RenderOutcome":
        return cls(WallpaperJobStatus.SUCCESS, temp_file_path=temp_file_path)

    @classmethod
    def retry(cls) -> "RenderOutcome":
        return cls(WallpaperJobStatus.RETRY)

    @classmethod
    def error(cls, user_message: str) -> "RenderOutcome":
        return cls(WallpaperJobStatus.ERROR, user_message=user_message)


class WallpaperWorker:
    def __init__(
        self,
        config: ConfigParser,
        font: ImageFont.FreeTypeFont | ImageFont.ImageFont,
        temp_image_filename: str,
    ):
        self.config = config
        self.font = font
        self.temp_image_filename = temp_image_filename

    def run(self, request: WallpaperJobRequest) -> WallpaperJobResult:
        """Apply one requested/current image and optionally prepare its successor."""
        started = time.perf_counter_ns()
        logger.debug(
            "Wallpaper request %s started (requested=%s, preloaded=%s, preload_next=%s)",
            request.request_id,
            bool(request.requested_file_path),
            bool(request.preloaded_file_path and request.preloaded_temp_file_path),
            request.preload_next,
        )
        try:
            phase_started = time.perf_counter_ns()
            current_path, current_temp, render_status, user_message = self._prepare_current(request)
            logger.debug(
                "Wallpaper request %s prepared current image via %s in %.2f ms",
                request.request_id,
                (
                    "requested image"
                    if request.requested_file_path
                    else "preload"
                    if request.preloaded_file_path and request.preloaded_temp_file_path
                    else "new selection"
                ),
                (time.perf_counter_ns() - phase_started) / 1_000_000,
            )

            if render_status is WallpaperJobStatus.SUCCESS and current_temp:
                phase_started = time.perf_counter_ns()
                if not self.set_desktop_wallpaper(current_temp):
                    render_status = WallpaperJobStatus.ERROR
                    user_message = f"Could not apply rendered wallpaper {current_temp}"
                logger.debug(
                    "Wallpaper request %s applied the desktop wallpaper in %.2f ms",
                    request.request_id,
                    (time.perf_counter_ns() - phase_started) / 1_000_000,
                )

            next_path = request.preloaded_file_path if request.requested_file_path else None
            next_temp = request.preloaded_temp_file_path if request.requested_file_path else None
            if request.preload_next:
                phase_started = time.perf_counter_ns()
                next_path, next_temp = self._preload_next(request)
                logger.debug(
                    "Wallpaper request %s preloaded the next image in %.2f ms",
                    request.request_id,
                    (time.perf_counter_ns() - phase_started) / 1_000_000,
                )

            logger.debug(
                "Wallpaper request %s completed with status %s in %.2f ms",
                request.request_id,
                render_status.name,
                (time.perf_counter_ns() - started) / 1_000_000,
            )
            return WallpaperJobResult(
                request_id=request.request_id,
                status=render_status,
                applied_file_path=(
                    current_path if render_status is WallpaperJobStatus.SUCCESS else None
                ),
                next_file_path=next_path,
                next_temp_file_path=next_temp,
                user_message=user_message,
            )
        except Exception as exc:
            logger.exception("Exception while processing wallpaper request %s", request.request_id)
            return WallpaperJobResult(
                request_id=request.request_id,
                status=WallpaperJobStatus.ERROR,
                user_message=str(exc),
            )

    def _prepare_current(
        self,
        request: WallpaperJobRequest,
    ) -> tuple[str | None, str | None, WallpaperJobStatus, str | None]:
        if request.requested_file_path:
            current_path = request.requested_file_path
            outcome = self.make_image(current_path, request)
        elif request.preloaded_file_path and request.preloaded_temp_file_path:
            return (
                request.preloaded_file_path,
                request.preloaded_temp_file_path,
                WallpaperJobStatus.SUCCESS,
                None,
            )
        else:
            current_path = self.pick_new_wallpaper(request)
            outcome = self.make_image(current_path, request)

        return current_path, outcome.temp_file_path, outcome.status, outcome.user_message

    def _preload_next(self, request: WallpaperJobRequest) -> tuple[str | None, str | None]:
        next_path = self.pick_new_wallpaper(request)
        outcome = self.make_image(next_path, request)
        if outcome.status is not WallpaperJobStatus.SUCCESS:
            return None, None
        return next_path, outcome.temp_file_path

    def pick_new_wallpaper(self, request: WallpaperJobRequest) -> str:
        test_wallpaper = self.config.get("Advanced", "Load test wallpaper", fallback="").strip('"')
        if test_wallpaper:
            logger.debug("Using configured test wallpaper instead of database selection")
            return test_wallpaper

        started = time.perf_counter_ns()
        with Db(request.file_list) as db:
            connected = time.perf_counter_ns()
            logger.debug(
                "Opened wallpaper database for file list %r in %.2f ms",
                request.file_list,
                (connected - started) / 1_000_000,
            )
            algorithm = self.config.get("Settings", "Random algorithm").lower()
            selection_started = time.perf_counter_ns()
            if algorithm == "pure":
                file_path = db.get_random_image(increment=True)
            elif algorithm == "weighted":
                file_path = db.get_random_image_with_weighting(increment=True)
            elif algorithm == "least used":
                file_path = db.get_random_image_from_least_used(increment=True)
            else:
                raise ValueError(f'Invalid value in "Random algorithm" config option: {algorithm}')
            selection_elapsed = time.perf_counter_ns() - selection_started
            logger.debug(
                "Selected wallpaper using the %s algorithm in %.2f ms",
                algorithm,
                selection_elapsed / 1_000_000,
            )
            closing_started = time.perf_counter_ns()
        elapsed = time.perf_counter_ns() - started
        logger.debug(
            "Wallpaper database commit and close completed in %.2f ms",
            (time.perf_counter_ns() - closing_started) / 1_000_000,
        )
        logger.debug(
            "Full wallpaper database selection lifecycle completed in %.2f ms",
            elapsed / 1_000_000,
        )
        logger.info("Time to get random image: %.2f ms", selection_elapsed / 1_000_000)
        return file_path.replace("/", "\\")

    def make_image(self, file_path: str, request: WallpaperJobRequest) -> RenderOutcome:
        try:
            started = time.perf_counter_ns()
            phase_started = time.perf_counter_ns()
            with Image.open(file_path) as source_image:
                logger.debug(
                    "Opened image header for %r (%s, %dx%d, mode=%s) in %.2f ms",
                    file_path,
                    source_image.format,
                    source_image.width,
                    source_image.height,
                    source_image.mode,
                    (time.perf_counter_ns() - phase_started) / 1_000_000,
                )
                phase_started = time.perf_counter_ns()
                if source_image.mode == "P":
                    image = source_image.convert("RGBA")
                else:
                    image = source_image.copy()
                logger.debug(
                    "Decoded image pixels in %.2f ms",
                    (time.perf_counter_ns() - phase_started) / 1_000_000,
                )
                phase_started = time.perf_counter_ns()
                image = self.reorient_picture(image)
                logger.debug(
                    "Applied image orientation in %.2f ms",
                    (time.perf_counter_ns() - phase_started) / 1_000_000,
                )
                phase_started = time.perf_counter_ns()
                image = self.resize_image_to_bg(image, file_path, request)
                logger.debug(
                    "Built wallpaper canvas in %.2f ms",
                    (time.perf_counter_ns() - phase_started) / 1_000_000,
                )
                if request.render_options.add_filepath:
                    phase_started = time.perf_counter_ns()
                    self.add_text_to_image(image, file_path)
                    logger.debug(
                        "Rendered filepath text in %.2f ms",
                        (time.perf_counter_ns() - phase_started) / 1_000_000,
                    )

                extension = os.path.splitext(file_path)[1]
                temp_file_path = self.temp_image_filename + extension
                phase_started = time.perf_counter_ns()
                image.save(temp_file_path)
                logger.debug(
                    "Encoded and saved rendered wallpaper as %r in %.2f ms",
                    temp_file_path,
                    (time.perf_counter_ns() - phase_started) / 1_000_000,
                )

            elapsed = time.perf_counter_ns() - started
            logger.info("Time to load new image: %.2f ms", elapsed / 1_000_000)
            return RenderOutcome.success(temp_file_path)
        except (FileNotFoundError, UnidentifiedImageError):
            logger.exception("Couldn't open image path %r", file_path)
            self.delete_missing_image(file_path, request)
            return RenderOutcome.retry()
        except OSError as exc:
            logger.exception("Failed to process image file: %s", file_path)
            return RenderOutcome.error(str(exc))

    @staticmethod
    def reorient_picture(image: Image.Image) -> Image.Image:
        try:
            exif = image.getexif()
        except AttributeError:
            return image
        orientation = exif.get(274) if exif else None
        if orientation == 3:
            return image.rotate(180, expand=True)
        if orientation == 6:
            return image.rotate(270, expand=True)
        if orientation == 8:
            return image.rotate(90, expand=True)
        return image

    @staticmethod
    def str_to_color(color: str) -> str | tuple[int, int, int]:
        match = re.search(r"(\d+),\s*(\d+),\s*(\d+)", color)
        if not match:
            return color
        return int(match.group(1)), int(match.group(2)), int(match.group(3))

    def resize_image_to_bg(
        self,
        image: Image.Image,
        image_file_path: str,
        request: WallpaperJobRequest,
    ) -> Image.Image:
        started = time.perf_counter_ns()
        force_monitor_size = self.config.get("Settings", "Force monitor size")
        if force_monitor_size:
            monitor_width, monitor_height = [int(value) for value in force_monitor_size.split(", ")]
        else:
            monitor_width = win32api.GetSystemMetrics(0)
            monitor_height = win32api.GetSystemMetrics(1)

        background_color, border_color, padding_color = self.get_bg_border_padding_colors(
            image,
            self.str_to_color(self.config.get("Settings", "Background color")),
            self.str_to_color(self.config.get("Settings", "Border color")),
            self.str_to_color(self.config.get("Settings", "Padding color")),
            image_file_path,
            request,
        )
        colors_resolved = time.perf_counter_ns()
        logger.debug(
            "Resolved wallpaper colors in %.2f ms",
            (colors_resolved - started) / 1_000_000,
        )

        phase_started = time.perf_counter_ns()
        background = Image.new("RGB", (monitor_width, monitor_height), background_color)
        options = request.render_options
        background_width = background.width - options.left_padding - options.right_padding
        background_height = background.height - options.top_padding - options.bottom_padding
        image_aspect_ratio = image.width / image.height
        background_aspect_ratio = background_width / background_height
        if image_aspect_ratio > background_aspect_ratio:
            new_size = (background_width, round(background_width / image.width * image.height))
        else:
            new_size = (round(background_height / image.height * image.width), background_height)
        image = image.resize(new_size)
        logger.debug(
            "Created %dx%d canvas and resized image to %dx%d in %.2f ms",
            monitor_width,
            monitor_height,
            image.width,
            image.height,
            (time.perf_counter_ns() - phase_started) / 1_000_000,
        )
        phase_started = time.perf_counter_ns()
        paste_x = (background_width - image.width) // 2 + options.left_padding
        paste_y = (background_height - image.height) // 2 + options.top_padding

        border_size = self.config.getint("Settings", "Border size", fallback=0)
        if border_size:
            ImageDraw.Draw(background).rectangle(
                (
                    paste_x - border_size,
                    paste_y - border_size,
                    paste_x + image.width + border_size,
                    paste_y + image.height + border_size,
                ),
                fill=border_color,
            )
        background.paste(image, (paste_x, paste_y), image if has_transparency(image) else None)
        self._apply_padding(background, padding_color, options)
        logger.debug(
            "Composited wallpaper, border, and padding in %.2f ms",
            (time.perf_counter_ns() - phase_started) / 1_000_000,
        )
        return background

    @staticmethod
    def _apply_padding(
        background: Image.Image,
        padding_color: Any,
        options: RenderOptions,
    ) -> None:
        if not padding_color:
            return
        if options.left_padding:
            background.paste(
                Image.new("RGB", (options.left_padding, background.height), padding_color),
                (0, 0),
            )
        if options.right_padding:
            background.paste(
                Image.new("RGB", (options.right_padding, background.height), padding_color),
                (background.width - options.right_padding, 0),
            )
        if options.top_padding:
            background.paste(
                Image.new("RGB", (background.width, options.top_padding), padding_color),
                (0, 0),
            )
        if options.bottom_padding:
            background.paste(
                Image.new("RGB", (background.width, options.bottom_padding), padding_color),
                (0, background.height - options.bottom_padding),
            )

    def get_bg_border_padding_colors(
        self,
        image: Image.Image,
        background_color: Any,
        border_color: Any,
        padding_color: Any,
        image_file_path: str,
        request: WallpaperJobRequest,
    ) -> tuple[Any, Any, Any]:
        common_colors = None
        write_computed_colors_to_cache = (
            request.use_common_color_cache or request.redo_colors
        )

        def get_color_by_mode(config_value: Any) -> Any:
            nonlocal common_colors
            if not isinstance(config_value, str):
                return config_value
            if "kmean" not in config_value and "mean_shift" not in config_value:
                return config_value
            if common_colors is None:
                if request.use_common_color_cache and not request.redo_colors:
                    phase_started = time.perf_counter_ns()
                    with Db(request.file_list) as db:
                        common_colors = db.get_common_color_cache(image_file_path)
                    logger.debug(
                        "Looked up common-color cache (%s) in %.2f ms",
                        "hit" if common_colors is not None else "miss",
                        (time.perf_counter_ns() - phase_started) / 1_000_000,
                    )
                if common_colors is None:
                    phase_started = time.perf_counter_ns()
                    if "kmean" in config_value:
                        import kmeans

                        common_colors = kmeans.get_common_colors_from_image(image, self.config)
                        color_algorithm = "kmeans"
                    else:
                        import mean_shift

                        common_colors = mean_shift.get_common_colors_from_image(image, self.config)
                        color_algorithm = "mean shift"
                    logger.debug(
                        "Computed common colors using %s in %.2f ms",
                        color_algorithm,
                        (time.perf_counter_ns() - phase_started) / 1_000_000,
                    )
                    if write_computed_colors_to_cache:
                        phase_started = time.perf_counter_ns()
                        with Db(request.file_list) as db:
                            db.set_common_color_cache(image_file_path, common_colors)
                        logger.debug(
                            "Stored common colors in cache in %.2f ms",
                            (time.perf_counter_ns() - phase_started) / 1_000_000,
                        )
            return get_common_color(common_colors, config_value)

        return (
            get_color_by_mode(background_color),
            get_color_by_mode(border_color),
            get_color_by_mode(padding_color),
        )

    def add_text_to_image(self, image: Image.Image, text: str) -> None:
        draw = ImageDraw.Draw(image)
        _, _, text_width, text_height = draw.textbbox((0, 0), text, font=self.font)
        draw.text(
            (image.width - text_width - 10, image.height - text_height - 10),
            text,
            font=self.font,
            fill=self.config.get("Filepath", "Text fill"),
            stroke_width=self.config.getint("Filepath", "Stroke width"),
            stroke_fill=self.config.get("Filepath", "Stroke fill"),
        )

    def make_padding_test_image(self, options: RenderOptions) -> str:
        """Create the existing red-and-white padding preview without GUI inputs."""
        force_monitor_size = self.config.get("Settings", "Force monitor size")
        if force_monitor_size:
            width, height = [int(value) for value in force_monitor_size.split(", ")]
        else:
            width = win32api.GetSystemMetrics(0)
            height = win32api.GetSystemMetrics(1)
        image = Image.new("RGB", (width, height), "red")
        self._apply_padding(image, "white", options)
        temp_file_path = self.temp_image_filename + ".png"
        image.save(temp_file_path)
        return temp_file_path

    def delete_missing_image(self, file_path: str, request: WallpaperJobRequest) -> None:
        if not request.delete_missing_images:
            return
        if not os.path.isdir(os.path.dirname(file_path)):
            logger.warning("Couldn't access image directory. Not deleting image.")
            return
        with Db(request.file_list) as db:
            db.delete_image(file_path)

    def set_desktop_wallpaper(self, path: str) -> bool:
        path = os.path.abspath(path)
        if not os.path.isfile(path):
            self.create_windows_event_log(
                f"Couldn't find the file {path}",
                event_type=win32evtlog.EVENTLOG_ERROR_TYPE,
                event_id=2,
            )
            return False
        self.create_windows_event_log(f"Setting wallpaper to {path}")
        ctypes.windll.user32.SystemParametersInfoW(SPI_SET_DESKTOP_WALLPAPER, 0, path, 0)
        return True

    @staticmethod
    def create_windows_event_log(
        message: str,
        event_type: int = win32evtlog.EVENTLOG_INFORMATION_TYPE,
        event_id: int = 0,
    ) -> None:
        win32evtlogutil.ReportEvent(
            "Python Wallpaper Cycler",
            event_id,
            eventType=event_type,
            strings=[message],
        )
