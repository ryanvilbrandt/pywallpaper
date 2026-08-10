import dataclasses
import os
import sys
import tempfile
from configparser import ConfigParser
from pathlib import Path
from unittest import TestCase
from unittest.mock import MagicMock, call, patch

from PIL import Image


SRC_DIR = Path(__file__).resolve().parents[2] / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

import wallpaper_worker as worker_module


def make_config():
    config = ConfigParser()
    config.read_dict(
        {
            "Settings": {
                "Random algorithm": "pure",
                "Background color": "black",
                "Border color": "",
                "Padding color": "",
                "Border size": "0",
                "Force monitor size": "100, 80",
            },
            "Advanced": {"Load test wallpaper": ""},
            "Filepath": {
                "Text fill": "white",
                "Stroke width": "0",
                "Stroke fill": "black",
            },
        }
    )
    return config


def make_request(**overrides):
    values = {
        "request_id": 1,
        "file_list": "Default",
        "requested_file_path": None,
        "preloaded_file_path": None,
        "preloaded_temp_file_path": None,
        "redo_colors": False,
        "add_to_history": True,
        "preload_next": True,
        "delete_missing_images": False,
        "use_common_color_cache": True,
        "render_options": worker_module.RenderOptions(False, 0, 0, 0, 0),
    }
    values.update(overrides)
    return worker_module.WallpaperJobRequest(**values)


class TestWorkerContracts(TestCase):
    def test_request_render_options_and_result_are_frozen(self):
        request = make_request()
        result = worker_module.WallpaperJobResult(
            request_id=1,
            status=worker_module.WallpaperJobStatus.SUCCESS,
        )

        for value in (request, request.render_options, result):
            with self.assertRaises(dataclasses.FrozenInstanceError):
                value.request_id = 2

    def test_worker_module_has_no_wx_dependency(self):
        source = Path(worker_module.__file__).read_text(encoding="utf-8")

        self.assertNotIn("import wx", source)
        self.assertNotIn("from wx", source)


class TestWallpaperWorkerRun(TestCase):
    def make_worker(self):
        worker = worker_module.WallpaperWorker(make_config(), MagicMock(), "temp/wallpaper")
        worker.pick_new_wallpaper = MagicMock()
        worker.make_image = MagicMock()
        worker.set_desktop_wallpaper = MagicMock(return_value=True)
        return worker

    def test_uses_preloaded_render_then_preloads_next_image(self):
        worker = self.make_worker()
        worker.pick_new_wallpaper.return_value = "future.jpg"
        worker.make_image.return_value = worker_module.RenderOutcome.success("future-rendered.png")
        request = make_request(
            preloaded_file_path="next.jpg",
            preloaded_temp_file_path="next-rendered.png",
        )

        result = worker.run(request)

        self.assertEqual(worker_module.WallpaperJobStatus.SUCCESS, result.status)
        self.assertEqual("next.jpg", result.applied_file_path)
        self.assertEqual("future.jpg", result.next_file_path)
        self.assertEqual("future-rendered.png", result.next_temp_file_path)
        worker.set_desktop_wallpaper.assert_called_once_with("next-rendered.png")
        worker.make_image.assert_called_once_with("future.jpg", request)

    def test_requested_image_is_rendered_without_discarding_existing_preload(self):
        worker = self.make_worker()
        worker.make_image.return_value = worker_module.RenderOutcome.success("requested-rendered.png")
        request = make_request(
            requested_file_path="requested.jpg",
            preloaded_file_path="next.jpg",
            preloaded_temp_file_path="next-rendered.png",
            preload_next=False,
        )

        result = worker.run(request)

        self.assertEqual(worker_module.WallpaperJobStatus.SUCCESS, result.status)
        self.assertEqual("requested.jpg", result.applied_file_path)
        self.assertEqual("next.jpg", result.next_file_path)
        self.assertEqual("next-rendered.png", result.next_temp_file_path)
        worker.make_image.assert_called_once_with("requested.jpg", request)

    def test_recoverable_render_failure_returns_retry_and_preloads_replacement(self):
        worker = self.make_worker()
        worker.pick_new_wallpaper.side_effect = ["missing.jpg", "replacement.jpg"]
        worker.make_image.side_effect = [
            worker_module.RenderOutcome.retry(),
            worker_module.RenderOutcome.success("replacement-rendered.png"),
        ]

        result = worker.run(make_request())

        self.assertEqual(worker_module.WallpaperJobStatus.RETRY, result.status)
        self.assertEqual("replacement.jpg", result.next_file_path)
        self.assertEqual("replacement-rendered.png", result.next_temp_file_path)
        worker.set_desktop_wallpaper.assert_not_called()

    def test_unreadable_render_returns_error_message(self):
        worker = self.make_worker()
        worker.pick_new_wallpaper.return_value = "bad.jpg"
        worker.make_image.return_value = worker_module.RenderOutcome.error("unreadable")

        result = worker.run(make_request(preload_next=False))

        self.assertEqual(worker_module.WallpaperJobStatus.ERROR, result.status)
        self.assertEqual("unreadable", result.user_message)

    @patch.object(worker_module, "Db")
    def test_selection_uses_fresh_database_and_configured_algorithm(self, db_class):
        worker = worker_module.WallpaperWorker(make_config(), MagicMock(), "temp/wallpaper")
        db = db_class.return_value.__enter__.return_value
        db.get_random_image.return_value = "pictures/image.jpg"

        selected = worker.pick_new_wallpaper(make_request())

        self.assertEqual("pictures\\image.jpg", selected)
        db_class.assert_called_once_with("Default")
        db.get_random_image.assert_called_once_with(increment=True)

    @patch.object(worker_module.os.path, "isdir", return_value=True)
    @patch.object(worker_module, "Db")
    def test_missing_file_cleanup_is_request_controlled(self, db_class, _isdir):
        worker = worker_module.WallpaperWorker(make_config(), MagicMock(), "temp/wallpaper")
        db = db_class.return_value.__enter__.return_value
        request = make_request(delete_missing_images=True)

        worker.delete_missing_image("pictures/missing.jpg", request)

        db.delete_image.assert_called_once_with("pictures/missing.jpg")


class TestWallpaperRendering(TestCase):
    @patch.object(worker_module, "get_common_color", return_value="chosen")
    @patch.object(worker_module, "Db")
    def test_disabled_color_cache_does_not_write_computed_colors(
        self, db_class, _get_common_color
    ):
        worker = worker_module.WallpaperWorker(make_config(), MagicMock(), "unused")
        request = make_request(use_common_color_cache=False)
        color_module = MagicMock()
        color_module.get_common_colors_from_image.return_value = [(1, 2, 3)]

        with patch.dict(sys.modules, {"kmeans": color_module}):
            result = worker.get_bg_border_padding_colors(
                Image.new("RGB", (1, 1)),
                "kmean primary",
                "",
                "",
                "source.png",
                request,
            )

        self.assertEqual(("chosen", "", ""), result)
        db_class.assert_not_called()

    @patch.object(worker_module, "get_common_color", return_value="chosen")
    @patch.object(worker_module, "Db")
    def test_redo_colors_writes_computed_colors_even_when_cache_reads_are_disabled(
        self, db_class, _get_common_color
    ):
        worker = worker_module.WallpaperWorker(make_config(), MagicMock(), "unused")
        request = make_request(use_common_color_cache=False, redo_colors=True)
        color_module = MagicMock()
        colors = [(1, 2, 3)]
        color_module.get_common_colors_from_image.return_value = colors

        with patch.dict(sys.modules, {"kmeans": color_module}):
            worker.get_bg_border_padding_colors(
                Image.new("RGB", (1, 1)),
                "kmean primary",
                "",
                "",
                "source.png",
                request,
            )

        db_class.return_value.__enter__.return_value.set_common_color_cache.assert_called_once_with(
            "source.png", colors
        )

    def test_make_image_applies_filepath_option_and_writes_temp_file(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            source_path = os.path.join(temp_dir, "source.png")
            Image.new("RGB", (20, 10), "red").save(source_path)
            worker = worker_module.WallpaperWorker(
                make_config(),
                MagicMock(),
                os.path.join(temp_dir, "wallpaper"),
            )
            worker.add_text_to_image = MagicMock()
            request = make_request(
                render_options=worker_module.RenderOptions(True, 0, 0, 0, 0)
            )

            outcome = worker.make_image(source_path, request)

            self.assertEqual(worker_module.WallpaperJobStatus.SUCCESS, outcome.status)
            self.assertTrue(os.path.isfile(outcome.temp_file_path))
            worker.add_text_to_image.assert_called_once()

    def test_resize_uses_frozen_padding_options(self):
        config = make_config()
        config.set("Settings", "Padding color", "white")
        worker = worker_module.WallpaperWorker(config, MagicMock(), "unused")
        request = make_request(
            render_options=worker_module.RenderOptions(False, 10, 5, 4, 6)
        )

        result = worker.resize_image_to_bg(
            Image.new("RGB", (20, 20), "blue"),
            "source.png",
            request,
        )

        self.assertEqual((100, 80), result.size)
        self.assertEqual((255, 255, 255), result.getpixel((0, 40)))
        self.assertEqual((255, 255, 255), result.getpixel((99, 40)))
        self.assertEqual((255, 255, 255), result.getpixel((50, 0)))
        self.assertEqual((255, 255, 255), result.getpixel((50, 79)))

    def test_missing_and_unreadable_images_return_structured_failures(self):
        worker = worker_module.WallpaperWorker(make_config(), MagicMock(), "unused")
        worker.delete_missing_image = MagicMock()
        request = make_request()

        missing = worker.make_image("missing.png", request)
        with patch.object(worker_module.Image, "open", side_effect=OSError("unreadable")):
            unreadable = worker.make_image("unreadable.png", request)

        self.assertEqual(worker_module.WallpaperJobStatus.RETRY, missing.status)
        worker.delete_missing_image.assert_called_once_with("missing.png", request)
        self.assertEqual(worker_module.WallpaperJobStatus.ERROR, unreadable.status)
        self.assertEqual("unreadable", unreadable.user_message)

    @patch.object(worker_module.win32api, "GetSystemMetrics", side_effect=[100, 80])
    def test_padding_preview_is_generated_without_gui_objects(self, _metrics):
        config = make_config()
        config.set("Settings", "Force monitor size", "")
        with tempfile.TemporaryDirectory() as temp_dir:
            worker = worker_module.WallpaperWorker(
                config,
                MagicMock(),
                os.path.join(temp_dir, "wallpaper"),
            )

            path = worker.make_padding_test_image(
                worker_module.RenderOptions(False, 10, 5, 4, 6)
            )

            self.assertTrue(os.path.isfile(path))
            with Image.open(path) as image:
                self.assertEqual((100, 80), image.size)
                self.assertEqual((255, 255, 255), image.getpixel((0, 40)))
                self.assertEqual((255, 0, 0), image.getpixel((50, 40)))
