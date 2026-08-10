import json
import logging
import os
import re
import shutil
import subprocess
import threading
import time
from configparser import ConfigParser
from io import BytesIO
from typing import Union, Optional, Any

import pystray
import win32clipboard
import wx
from PIL import Image, ImageFont
from watchdog.events import FileSystemEventHandler
from watchdog.observers import Observer
from wx import Event

import eagle
from logging_config import init_logger

init_logger()

import utils
from db import Db
from file_viewer import FileViewerFrame
from gui_thread import require_gui_thread
from keybind_listener import KeybindListener, KeybindDialog
from version import VERSION
from wallpaper_worker import (
    RenderOptions,
    WallpaperJobRequest,
    WallpaperJobResult,
    WallpaperJobStatus,
    WallpaperWorker,
)

logger = logging.getLogger(__name__)


class PyWallpaper(wx.Frame):
    config: ConfigParser
    settings: dict
    file_list: str
    delay: int
    error_delay: int
    ephemeral_refresh_delay: int
    font: ImageFont.FreeTypeFont
    temp_image_filename: str
    loading_wallpaper: bool

    original_file_path: str
    next_file_path: str
    temp_file_path: str
    file_path_history: list
    cycle_timer: wx.Timer
    observer: Observer
    event_handlers: dict
    processing_eagle: Any
    last_ephemeral_image_refresh: float

    # GUI Elements
    icon: pystray.Icon
    file_list_dropdown: wx.ComboBox
    delay_value: wx.SpinCtrl
    delay_dropdown: wx.ComboBox
    add_filepath_checkbox: wx.CheckBox
    left_padding: wx.SpinCtrl
    right_padding: wx.SpinCtrl
    top_padding: wx.SpinCtrl
    bottom_padding: wx.SpinCtrl
    padding_presets_radio: wx.RadioBox
    use_padding_test_checkbox: wx.CheckBox
    ephemeral_refresh_value: wx.SpinCtrl
    ephemeral_refresh_dropdown: wx.ComboBox
    enable_ephemeral_refresh_checkbox: wx.CheckBox
    running_ephemeral_image_refresh: bool

    keybind_listener: KeybindListener

    def __init__(self):
        super().__init__(None, title=f"pyWallpaper v{VERSION}")

        # Initialize important object attributes
        self.original_file_path = ""
        self.next_file_path = ""
        self.temp_file_path = ""
        self.loading_wallpaper = False
        self.shutting_down = False
        self.wallpaper_request_id = 0
        self.active_wallpaper_request = None
        self.file_path_history = []
        self.event_handlers = {}
        self.last_ephemeral_image_refresh = 0
        self.running_ephemeral_image_refresh = False

        self.temp_image_filename = os.path.join(os.environ["TEMP"], "wallpaper")

        self.perf = utils.PerformanceTimer()
        self.migrate_db()
        self.perf.inc("migrate_db")
        self.load_config()
        self.perf.inc("load_config")
        self.wallpaper_worker = WallpaperWorker(self.config, self.font, self.temp_image_filename)
        self.load_gui()
        self.perf.inc("load_gui")

        # Set delays from GUI elements
        self.set_delay(None)
        self.set_ephemeral_refresh_delay(None)

    @staticmethod
    def migrate_db():
        with Db() as db:
            db.migrate()

    def load_config(self):
        c = utils.load_config()
        self.config = c

        self.error_delay = int(self.parse_timestring(c.get("Settings", "Error delay")) * 1000)

        font_name = c.get("Filepath", "Font name")
        try:
            self.font = ImageFont.truetype(
                font_name,
                c.getint("Filepath", "Font size")
            )
        except OSError:
            logger.exception(f"Couldn't find font at '{font_name}'")
            self.font = ImageFont.load_default()

        # Load settings file
        if os.path.isfile("conf/settings.json"):
            with open("conf/settings.json", "r") as f:
                self.settings = json.load(f)
        else:
            self.settings = {}

    def save_setting(self, name: str, value: Any):
        self.settings[name] = value
        self.save_settings()

    def save_settings(self):
        with open("conf/settings.json", "w") as f:
            json.dump(self.settings, f)

    @staticmethod
    def parse_timestring(timestring: Union[str, int, float]) -> float:
        """
        Converts strings of 3m or 10s or 12m34s into number of seconds
        """
        if isinstance(timestring, (int, float)):
            return float(timestring)
        m = re.match(r"((\d+)h)?((\d+)m)?((\d+)s)?", timestring)
        seconds = 0.0
        try:
            seconds += int(m.group(2)) * 3600  # hours
        except (TypeError, ValueError):
            pass
        try:
            seconds += int(m.group(4)) * 60  # minutes
        except (TypeError, ValueError):
            pass
        try:
            seconds += int(m.group(6))  # seconds
        except (TypeError, ValueError):
            pass
        return seconds

    def load_gui(self):
        # Create a system tray icon
        image = Image.open(self.config.get("Advanced", "Icon path"))
        self.icon = pystray.Icon("pywallpaper", image, "pyWallpaper", self.create_tray_menu())

        # Create GUI
        p = wx.Panel(self)

        with Db() as db:
            image_tables = db.get_image_tables()
        if not image_tables:
            # No image tables in the DB. Set the file list to "Default"
            image_tables = ["Default"]
            self.file_list = "Default"
        image_tables.append("<Add new file list>")
        self.file_list_dropdown = wx.ComboBox(p, choices=image_tables, style=wx.CB_READONLY)
        self.file_list_dropdown.Bind(wx.EVT_COMBOBOX, self.select_file_list)

        # Set dropdown to the saved file list
        self.file_list_dropdown.SetValue(self.settings.get("selected_file_list", "Default"))
        # Select "default" if the selected_file_list option isn't available in the dropdown
        selected_file_list = self.file_list_dropdown.GetValue()
        if not selected_file_list or selected_file_list == "<Add new file list>":
            self.file_list_dropdown.SetValue("Default")
        self.select_file_list(None)

        self.delay_value = wx.SpinCtrl(p, min=1, initial=self.settings.get("delay_value", 3))
        self.delay_value.Bind(wx.EVT_SPINCTRL, self.set_delay)
        self.delay_value.Bind(wx.EVT_TEXT, self.set_delay)
        self.delay_dropdown = wx.ComboBox(p, choices=["seconds", "minutes", "hours"], style=wx.CB_READONLY)
        self.delay_dropdown.SetValue(self.settings.get("delay_unit", "minutes"))
        self.delay_dropdown.Bind(wx.EVT_COMBOBOX, self.set_delay)

        self.add_filepath_checkbox = wx.CheckBox(p, label="Add Filepath to Images?")
        self.add_filepath_checkbox.SetValue(self.config.getboolean("Filepath", "Add Filepath to Images"))

        padding_sizer = self._create_padding_sizer(p)

        eph_delay_settings = self.settings.get("ephemeral_refresh_delay", {})
        self.ephemeral_refresh_value = wx.SpinCtrl(
            p, min=0, max=10000, initial=eph_delay_settings.get("value", 10)
        )
        self.ephemeral_refresh_value.Bind(wx.EVT_SPINCTRL, self.set_ephemeral_refresh_delay)
        self.ephemeral_refresh_value.Bind(wx.EVT_TEXT, self.set_ephemeral_refresh_delay)
        self.ephemeral_refresh_dropdown = wx.ComboBox(
            p, choices=["seconds", "minutes", "hours"], style=wx.CB_READONLY
        )
        self.ephemeral_refresh_dropdown.SetValue(eph_delay_settings.get("unit", "minutes"))
        self.ephemeral_refresh_dropdown.Bind(wx.EVT_COMBOBOX, self.set_ephemeral_refresh_delay)
        self.enable_ephemeral_refresh_checkbox = wx.CheckBox(p, label="Enable periodic rescan of folders?")
        self.enable_ephemeral_refresh_checkbox.SetValue(self.settings.get("enable_ephemeral_refresh", True))
        self.enable_ephemeral_refresh_checkbox.Bind(wx.EVT_CHECKBOX, self.set_enable_ephemeral_refresh)
        force_ephemeral_refresh_button = wx.Button(p, label="Rescan folders now")
        force_ephemeral_refresh_button.Bind(wx.EVT_BUTTON, lambda _event: self.refresh_ephemeral_images(force_refresh=True))

        keybind_sizer = self._create_keybind_sizer(p)

        redo_colors_button = wx.Button(p, label="Redo Colors for Current Wallpaper")
        redo_colors_button.Bind(
            wx.EVT_BUTTON,
            lambda event: self.set_wallpaper(self.original_file_path, redo_colors=True)
        )

        delete_missing_images_checkbox = wx.CheckBox(p, label="Delete missing images from DB?")
        delete_missing_images_checkbox.SetValue(self.settings.get("delete_missing_images", False))
        delete_missing_images_checkbox.Bind(
            wx.EVT_CHECKBOX,
            lambda e: self.save_setting("delete_missing_images", e.EventObject.Value)
        )


        # SIZERS
        sizer = wx.BoxSizer(wx.VERTICAL)
        file_list_sizer = wx.BoxSizer(wx.HORIZONTAL)
        file_list_sizer.Add(wx.StaticText(p, label=f'Wallpaper list:'), wx.SizerFlags().Border(wx.TOP | wx.RIGHT, 3))
        file_list_sizer.Add(self.file_list_dropdown)
        sizer.Add(file_list_sizer, wx.SizerFlags().Border(wx.TOP, 10))

        delay_sizer = wx.BoxSizer(wx.HORIZONTAL)
        delay_sizer.Add(wx.StaticText(p, label=f'Delay:'), wx.SizerFlags().Border(wx.TOP | wx.RIGHT, 3))
        delay_sizer.Add(self.delay_value, wx.SizerFlags().Border(wx.RIGHT, 3))
        delay_sizer.Add(self.delay_dropdown)
        sizer.Add(delay_sizer, wx.SizerFlags().Border(wx.TOP, 10))

        open_file_viewer_btn = wx.Button(p, label="Open File Viewer")
        open_file_viewer_btn.Bind(wx.EVT_BUTTON, self.open_file_viewer_window)
        sizer.Add(open_file_viewer_btn, wx.SizerFlags().Border(wx.TOP, 10))

        sizer.Add(self.add_filepath_checkbox, wx.SizerFlags().Border(wx.TOP, 10))

        sizer.Add(padding_sizer, wx.SizerFlags().Border(wx.TOP, 20))

        ephemeral_refresh_sizer = wx.BoxSizer(wx.HORIZONTAL)
        ephemeral_refresh_sizer.Add(
            wx.StaticText(p, label=f'Rescan folders delay:'),
            wx.SizerFlags().Border(wx.TOP | wx.RIGHT, 3),
        )
        ephemeral_refresh_sizer.Add(self.ephemeral_refresh_value, wx.SizerFlags().Border(wx.RIGHT, 3))
        ephemeral_refresh_sizer.Add(self.ephemeral_refresh_dropdown)
        sizer.Add(ephemeral_refresh_sizer, wx.SizerFlags().Border(wx.TOP, 10))
        sizer.Add(self.enable_ephemeral_refresh_checkbox, wx.SizerFlags().Border(wx.TOP, 5))
        sizer.Add(force_ephemeral_refresh_button, wx.SizerFlags().Border(wx.TOP, 5))

        sizer.Add(keybind_sizer, wx.SizerFlags(1).Expand().Border(wx.TOP, 10))

        sizer.Add(redo_colors_button, wx.SizerFlags().Border(wx.TOP, 10))

        sizer.Add(delete_missing_images_checkbox, wx.SizerFlags().Border(wx.TOP, 10))

        outer_sizer = wx.BoxSizer(wx.HORIZONTAL)
        outer_sizer.Add(sizer, wx.SizerFlags(1).Expand().Border(wx.LEFT | wx.RIGHT | wx.BOTTOM, 10))

        p.SetSizerAndFit(outer_sizer)
        self.Fit()

        self.SetMinSize(self.GetSize())

        if os.getenv("PYWALLPAPER_DEBUG_MODE"):
            self.Bind(wx.EVT_CLOSE, lambda _event: self.on_exit())
            self.Show()
        else:
            # Intercept window close event
            self.Bind(wx.EVT_CLOSE, self.minimize_to_tray)

    def _create_padding_sizer(self, parent: wx.Window) -> wx.StaticBoxSizer:
        padding_sizer = wx.StaticBoxSizer(
            wx.VERTICAL,
            parent,
            "Wallpaper padding (in pixels):",
        )
        padding_box = padding_sizer.GetStaticBox()

        self.left_padding = wx.SpinCtrl(padding_box, min=0, max=10000)
        self.right_padding = wx.SpinCtrl(padding_box, min=0, max=10000)
        self.top_padding = wx.SpinCtrl(padding_box, min=0, max=10000)
        self.bottom_padding = wx.SpinCtrl(padding_box, min=0, max=10000)

        self.padding_presets_radio = wx.RadioBox(
            padding_box,
            label="Padding Presets",
            choices=["Preset 1", "Preset 2", "Preset 3"],
            majorDimension=1,
            style=wx.RA_SPECIFY_COLS,
        )
        self.padding_presets_radio.SetSelection(
            self.settings.get("selected_padding_preset", 0)
        )
        self.padding_presets_radio.Bind(wx.EVT_RADIOBOX, self.load_padding_preset)

        apply_padding_button = wx.Button(padding_box, label="Apply Padding Changes")
        apply_padding_button.Bind(wx.EVT_BUTTON, self.apply_padding)
        self.use_padding_test_checkbox = wx.CheckBox(
            padding_box,
            label="Show test wallpaper when applying padding changes?",
        )
        self.use_padding_test_checkbox.SetValue(False)

        border_sizer = wx.GridSizer(cols=3)
        border_sizer.AddMany([
            (wx.StaticText(padding_box), wx.SizerFlags()),
            (self.top_padding, wx.SizerFlags()),
            (wx.StaticText(padding_box), wx.SizerFlags()),
            (self.left_padding, wx.SizerFlags()),
            (wx.StaticText(padding_box), wx.SizerFlags()),
            (self.right_padding, wx.SizerFlags()),
            (wx.StaticText(padding_box), wx.SizerFlags()),
            (self.bottom_padding, wx.SizerFlags()),
        ])

        padding_row_sizer = wx.BoxSizer(wx.HORIZONTAL)
        padding_row_sizer.Add(border_sizer, wx.SizerFlags().Expand())
        padding_row_sizer.Add(
            self.padding_presets_radio,
            wx.SizerFlags().Border(wx.LEFT, 10).Align(wx.ALIGN_CENTER_VERTICAL),
        )
        padding_sizer.Add(padding_row_sizer, wx.SizerFlags().Border(wx.TOP, 5))
        padding_sizer.Add(
            apply_padding_button,
            wx.SizerFlags().Border(wx.TOP | wx.BOTTOM, 5),
        )
        padding_sizer.Add(
            self.use_padding_test_checkbox,
            wx.SizerFlags().Border(wx.TOP | wx.BOTTOM, 5),
        )

        self.load_padding_preset(None)
        return padding_sizer

    def _create_keybind_sizer(self, parent: wx.Window) -> wx.StaticBoxSizer:
        keybind_sizer = wx.StaticBoxSizer(
            wx.VERTICAL,
            parent,
            "Universal Keybinds (usable everywhere)",
        )
        keybind_box = keybind_sizer.GetStaticBox()

        keybind_controls = []
        for keybind_name, label in (
            ("previous", "Previous image:"),
            ("next", "Next image:"),
            ("delete", "Delete image:"),
        ):
            keybind_value = wx.StaticText(
                keybind_box,
                label=self.settings.get(f"{keybind_name}_image_keybind", "<not set>"),
            )
            set_button = wx.Button(keybind_box, label="Set")
            set_button.SetInitialSize(wx.Size(30, -1))
            set_button.Bind(
                wx.EVT_BUTTON,
                lambda _event, value=keybind_value, name=keybind_name: self.set_keybind(
                    value, name
                ),
            )
            clear_button = wx.Button(keybind_box, label="Clear")
            clear_button.SetInitialSize(wx.Size(40, -1))
            clear_button.Bind(
                wx.EVT_BUTTON,
                lambda _event, value=keybind_value, name=keybind_name: self.clear_keybind(
                    value, name
                ),
            )
            keybind_controls.append((label, keybind_value, set_button, clear_button))

        grid_sizer = wx.FlexGridSizer(3, 4, 5, 5)
        grid_sizer.AddGrowableCol(1)
        for label, keybind_value, set_button, clear_button in keybind_controls:
            grid_sizer.Add(
                wx.StaticText(keybind_box, label=label),
                wx.SizerFlags().Border(wx.RIGHT, 3).Align(wx.ALIGN_CENTER_VERTICAL),
            )
            grid_sizer.Add(
                keybind_value,
                wx.SizerFlags().Border(wx.RIGHT, 3).Align(wx.ALIGN_CENTER_VERTICAL),
            )
            grid_sizer.Add(set_button, wx.SizerFlags().Border(wx.RIGHT, 3))
            grid_sizer.Add(clear_button, wx.SizerFlags().Border(wx.RIGHT, 3))

        keybind_sizer.Add(grid_sizer, wx.SizerFlags(1).Expand())
        return keybind_sizer

    def create_tray_menu(self):
        """Create tray adapters that enter the wx event loop before reading GUI state."""
        return (
            pystray.MenuItem(
                "Advance Image",
                lambda: self.post_command(self.advance_image),
                default=True,
            ),
            pystray.MenuItem(
                "Open Image File",
                lambda: self.post_command(self.open_image_file),
            ),
            pystray.MenuItem(
                "Copy Image to Clipboard",
                lambda: self.post_command(self.copy_image_to_clipboard),
            ),
            pystray.MenuItem(
                "Go to Image File in Explorer",
                lambda: self.post_command(self.go_to_image_file),
            ),
            pystray.MenuItem(
                "Show Previous Image",
                lambda: self.post_command(self.show_previous_image),
            ),
            pystray.MenuItem(
                "Remove Image",
                lambda: self.post_command(self.remove_image_from_file_list),
            ),
            pystray.MenuItem(
                "Delete Image",
                lambda: self.post_command(self.delete_image),
            ),
            pystray.MenuItem("", None),
            pystray.MenuItem(
                "Show Window",
                lambda: self.post_command(self.restore_from_tray),
            ),
            pystray.MenuItem(
                "Show Logs Folder",
                lambda: self.post_command(self.show_logs_folder),
            ),
            pystray.MenuItem("Exit", lambda: self.post_command(self.on_exit)),
        )

    def post_command(self, command, /, *args, **kwargs):
        """Queue an external command and run it only while the frame is active."""
        def run_on_gui():
            require_gui_thread("posted application command")
            if self.shutting_down:
                logger.debug("Ignoring posted command during shutdown")
                return
            command(*args, **kwargs)

        wx.CallAfter(run_on_gui)

    def start_keybind_listener(self):
        try:
            self.keybind_listener = KeybindListener("Main listener")
        except ImportError:
            msg = ("The universal keybinds feature requires the pynput package to be installed.\n"
                   "Please install it using 'pip install -r requirements.txt'")
            self.post_command(utils.error_dialog, self, msg, "pynput not installed")
            return

        self.keybind_listener.register_callback(
            "previous_image",
            self.settings.get("previous_image_keybind"),
            lambda: self.post_command(self.show_previous_image),
        )
        self.keybind_listener.register_callback(
            "next_image",
            self.settings.get("next_image_keybind"),
            lambda: self.post_command(self.pick_and_set_wallpaper),
        )
        self.keybind_listener.register_callback(
            "delete_image",
            self.settings.get("delete_image_keybind"),
            lambda: self.post_command(self.delete_image),
        )

        self.keybind_listener.start()

    def post_init(self):
        """
        Runs some setup functions that are not required for GUI initialization.
        This lets the GUI load and become responsive as quickly as possible.
        """
        self.perf.inc("start run")
        self.cycle_timer = wx.Timer()
        self.cycle_timer.Bind(wx.EVT_TIMER, self.trigger_image_loop)
        self.perf.inc("cycle_timer")
        self.trigger_image_loop(None)
        self.perf.inc("trigger_image_loop")
        self.run_icon_loop()
        self.perf.inc("run_icon_loop")
        self.perf.output_to_log("App Init")

        # Run some functions in threads to not slow down app
        t = threading.Thread(name="run_watchdog", target=self.run_watchdog, daemon=True)
        t.start()

        # pynput owns its listener thread; registration itself stays on wx so it
        # snapshots settings and assigns application state on the owning thread.
        self.start_keybind_listener()

    # Loop functions
    def trigger_image_loop(self, _event: Event = None, redo_colors: bool = False):
        require_gui_thread("wallpaper timer handling")
        with Db(self.file_list) as db:
            count = db.get_all_active_count()
        if not count:
            self.Show()
            msg = 'No images have been loaded. Click "Open File Viewer" to add files or folders to the list.'
            with wx.MessageDialog(self, msg, "Empty wallpaper list") as dialog:
                dialog.ShowModal()
            return
        self.request_wallpaper_change(redo_colors=redo_colors)

    def pick_and_set_wallpaper(self, redo_colors: bool = False):
        self.request_wallpaper_change(redo_colors=redo_colors)

    def is_screensaver_running(self) -> bool:
        return False

    def set_wallpaper(self, file_path: str, redo_colors: bool = False):
        """For setting wallpapers outside the normal image progression"""
        self.request_wallpaper_change(
            requested_file_path=file_path,
            redo_colors=redo_colors,
            add_to_history=False,
            preload_next=False,
        )

    def request_wallpaper_change(
        self,
        requested_file_path: str | None = None,
        redo_colors: bool = False,
        add_to_history: bool = True,
        preload_next: bool = True,
    ) -> None:
        """Admit one wallpaper job from the GUI thread using a frozen state snapshot."""
        require_gui_thread("wallpaper request admission")
        if self.shutting_down:
            logger.debug("Ignoring wallpaper request during shutdown")
            return
        if self.loading_wallpaper:
            logger.debug("Wallpaper is loading. Skipping.")
            return
        self.cycle_timer.Stop()
        if requested_file_path is None and self.is_screensaver_running():
            self.cycle_timer.StartOnce(self.delay)
            return

        self.loading_wallpaper = True
        self.wallpaper_request_id += 1
        render_options = RenderOptions(
            add_filepath=self.add_filepath_checkbox.IsChecked(),
            left_padding=self.left_padding.GetValue(),
            right_padding=self.right_padding.GetValue(),
            top_padding=self.top_padding.GetValue(),
            bottom_padding=self.bottom_padding.GetValue(),
        )
        request = WallpaperJobRequest(
            request_id=self.wallpaper_request_id,
            file_list=self.file_list,
            requested_file_path=requested_file_path,
            preloaded_file_path=self.next_file_path or None,
            preloaded_temp_file_path=self.temp_file_path or None,
            redo_colors=redo_colors,
            add_to_history=add_to_history,
            preload_next=preload_next,
            delete_missing_images=self.settings.get("delete_missing_images", False),
            use_common_color_cache=self.settings.get("use_common_color_cache", True),
            render_options=render_options,
        )
        self.active_wallpaper_request = request
        threading.Thread(
            name=f"wallpaper_worker_{request.request_id}",
            target=self.run_wallpaper_job,
            args=(request,),
            daemon=True,
        ).start()

    def run_wallpaper_job(self, request: WallpaperJobRequest) -> None:
        result = self.wallpaper_worker.run(request)
        wx.CallAfter(self.complete_wallpaper_change, result)

    def complete_wallpaper_change(self, result: WallpaperJobResult) -> None:
        """Commit a worker result on wx, ignoring shutdown and stale completions."""
        require_gui_thread("wallpaper request completion")
        if self.shutting_down:
            logger.debug("Ignoring wallpaper result %s during shutdown", result.request_id)
            return
        request = self.active_wallpaper_request
        if request is None or result.request_id != request.request_id:
            logger.warning("Ignoring stale wallpaper result %s", result.request_id)
            return

        self.next_file_path = result.next_file_path or ""
        self.temp_file_path = result.next_temp_file_path or ""
        if result.status is WallpaperJobStatus.SUCCESS and result.applied_file_path:
            self.original_file_path = result.applied_file_path
            if request.add_to_history:
                self.add_to_history(result.applied_file_path)
            timer_delay = self.delay
        else:
            timer_delay = self.error_delay
            if result.status is WallpaperJobStatus.ERROR and result.user_message:
                utils.error_dialog(self, result.user_message)

        self.loading_wallpaper = False
        self.active_wallpaper_request = None
        self.cycle_timer.StartOnce(timer_delay)
        if request.preload_next:
            self.refresh_ephemeral_images()

    def add_to_history(self, file_path: str):
        self.file_path_history.append(file_path)
        history_size = self.config.getint("Settings", "History size")
        self.file_path_history = self.file_path_history[-1 * history_size:]
        logger.debug(f"History: {self.file_path_history}")

    def show_previous_image(self):
        if not self.file_path_history:
            msg = "No previous images in history."
            with wx.MessageDialog(self, msg, "Empty history list") as dialog:
                dialog.ShowModal()
            return
        self.file_path_history.pop()
        self.original_file_path = self.file_path_history[-1]
        logger.debug(f"History: {self.file_path_history}")
        self.set_wallpaper(self.original_file_path)

    def run_icon_loop(self):
        threading.Thread(name="icon.run()", target=self.icon.run, daemon=True).start()

    def run_watchdog(self):
        self.observer = Observer()
        with Db(self.file_list) as db:
            folders = db.get_active_folders()
            for folder in folders:
                eagle_folder_ids = None
                if folder["eagle_folder_data"] is not None:
                    eagle_folder_ids = list(json.loads(folder["eagle_folder_data"]).values())
                self.add_observer_schedule(
                    folder["filepath"],
                    folder["include_subdirectories"],
                    eagle_folder_ids,
                )
        try:
            self.observer.start()
        except OSError:
            logger.exception("")

    def add_observer_schedule(self, dir_path: str, include_subfolders: bool = False,
                              eagle_folder_ids: Optional[list[str]] = None):
        is_eagle = eagle_folder_ids is not None
        if dir_path not in self.event_handlers:
            event_handler = MyEventHandler(self.file_list, dir_path, is_eagle, eagle_folder_ids)
            self.event_handlers[dir_path] = event_handler
        elif is_eagle:
            event_handler = self.event_handlers[dir_path]
            event_handler.eagle_folder_ids = eagle_folder_ids
        else:
            return
        self.observer.schedule(
            event_handler,
            dir_path,
            recursive=include_subfolders or is_eagle
        )
        logger.info("Scheduled watchdog for folder {}".format(dir_path))

    # GUI Functions
    def select_file_list(self, _event):
        selected_file_list = self.file_list_dropdown.GetValue()
        if selected_file_list == "<Add new file list>":
            dlg = wx.TextEntryDialog(self, "Enter the name of the new file list:", "Creating New File List", "")
            if dlg.ShowModal() == wx.ID_CANCEL:
                self.file_list_dropdown.SetValue(self.settings.get("selected_file_list", "Default"))
                return
            self.file_list = dlg.GetValue()
            with Db(self.file_list) as db:
                image_tables = db.get_image_tables()
                self.file_list_dropdown.Set(image_tables + ["<Add new file list>"])
                self.file_list_dropdown.SetValue(self.file_list)
        else:
            self.file_list = selected_file_list
        if _event:
            # Only advance image if it was in response to a GUI event
            self.advance_image()
        self.save_setting("selected_file_list", self.file_list)

    def set_delay(self, _event):
        value = self.delay_value.GetValue()
        units = {"seconds": 1, "minutes": 60, "hours": 3600}
        unit = self.delay_dropdown.GetValue()
        self.delay = value * units[unit] * 1000  # ms
        logger.debug(self.delay)
        if _event:
            self.settings["delay_value"] = value
            self.settings["delay_unit"] = unit
            self.save_settings()

    def set_enable_ephemeral_refresh(self, _event):
        value = self.enable_ephemeral_refresh_checkbox.GetValue()
        self.save_setting("enable_ephemeral_refresh", value)

    def set_ephemeral_refresh_delay(self, _event):
        value = self.ephemeral_refresh_value.GetValue()
        units = {"seconds": 1, "minutes": 60, "hours": 3600}
        unit = self.ephemeral_refresh_dropdown.GetValue()
        self.ephemeral_refresh_delay = value * units[unit]  # seconds
        logger.debug(self.ephemeral_refresh_delay)
        if _event:
            self.save_setting("ephemeral_refresh_delay", {"value": value, "unit": unit})

    def apply_padding(self, _event):
        idx = self.padding_presets_radio.GetSelection()
        d = {
            "left": self.left_padding.GetValue(),
            "right": self.right_padding.GetValue(),
            "top": self.top_padding.GetValue(),
            "bottom": self.bottom_padding.GetValue(),
        }
        self.save_setting(f"padding_preset_{idx}", d)
        if self.use_padding_test_checkbox.GetValue():
            render_options = RenderOptions(
                add_filepath=False,
                left_padding=d["left"],
                right_padding=d["right"],
                top_padding=d["top"],
                bottom_padding=d["bottom"],
            )
            temp_file_path = self.wallpaper_worker.make_padding_test_image(render_options)
            self.wallpaper_worker.set_desktop_wallpaper(temp_file_path)
        else:
            self.set_wallpaper(self.original_file_path)

    def load_padding_preset(self, _event):
        idx = self.padding_presets_radio.GetSelection()
        preset = self.settings.get(f"padding_preset_{idx}", {})
        self.left_padding.SetValue(preset.get("left", 0))
        self.right_padding.SetValue(preset.get("right", 0))
        self.top_padding.SetValue(preset.get("top", 0))
        self.bottom_padding.SetValue(preset.get("bottom", 0))
        if self.original_file_path:
            self.set_wallpaper(self.original_file_path)
        self.save_setting("selected_padding_preset", idx)

    def set_keybind(self, label: wx.StaticText, keybind_name: str):
        require_gui_thread("keybinding dialog")
        # self.keybind_listener.stop()
        with KeybindDialog(self) as dialog:
            dialog.ShowModal()
            keybinds = dialog.key_binds
        dialog.Destroy()
        if keybinds:
            self.keybind_listener.update_keybind(keybind_name + "_image", keybinds)
            label.SetLabel(keybinds)
            self.settings[keybind_name + "_image_keybind"] = keybinds
            self.save_settings()
    def clear_keybind(self, label: wx.StaticText, keybind_name: str):
        self.keybind_listener.update_keybind(keybind_name + "_image", None)
        label.SetLabel("<not set>")
        del self.settings[keybind_name + "_image_keybind"]
        self.save_settings()

    def refresh_ephemeral_images(self, force_refresh: bool = False):
        # Do not run more than one refresh at once
        if self.running_ephemeral_image_refresh:
            return
        # Check ephemeral image refresh delay first, and end early if we need to wait longer.
        if not force_refresh:
            if not self.settings.get("enable_ephemeral_refresh", True):
                return
            if self.last_ephemeral_image_refresh + self.ephemeral_refresh_delay > time.time():
                return
        try:
            self.running_ephemeral_image_refresh = True
            with Db(self.file_list) as db:
                utils.refresh_ephemeral_images(db, force_refresh=force_refresh)
        finally:
            self.running_ephemeral_image_refresh = False
            self.last_ephemeral_image_refresh = time.time()

    def advance_image(self):
        self.trigger_image_loop(None)

    def open_image_file(self):
        subprocess.run(["cmd", "/c", "start", "", os.path.abspath(self.original_file_path)])

    def copy_image_to_clipboard(self):
        img = Image.open(self.original_file_path)

        # Convert the image to a format suitable for the clipboard (DIB)
        output = BytesIO()
        img.convert("RGB").save(output, "BMP")
        data = output.getvalue()[14:]
        output.close()

        # Open the clipboard and set the image data
        win32clipboard.OpenClipboard()
        win32clipboard.EmptyClipboard()
        win32clipboard.SetClipboardData(win32clipboard.CF_DIB, data)
        win32clipboard.CloseClipboard()

    def go_to_image_file(self):
        subprocess.Popen(["explorer", "/select,", os.path.abspath(self.original_file_path)])

    def remove_image_from_file_list(self):
        with Db(self.file_list) as db:
            db.set_active_flag(self.original_file_path, False)
        self.advance_image()

    def delete_image(self):
        require_gui_thread("image deletion")
        path = self.original_file_path
        title, message = "Delete image?", f"Are you sure you want to delete {path}"
        with wx.MessageDialog(self, message, title, style=wx.ICON_WARNING | wx.YES_NO) as messageDialog:
            answer = messageDialog.ShowModal()
        if answer != wx.ID_YES:
            return
        if not path or self.original_file_path != path:
            logger.warning("Image changed while delete confirmation was open; ignoring delete")
            return
        if not os.path.isfile(path):
            utils.error_dialog(self, f"Could not find {path}", "Could not delete image")
            return
        ext = os.path.splitext(path)[1]
        backup_path = self.config.get("Advanced", "Deleted image path") + ext
        logger.info(f"Moving {path} to {backup_path}")
        try:
            shutil.move(path, backup_path)
        except OSError as exc:
            logger.exception("Could not move image to deletion backup")
            utils.error_dialog(self, str(exc), "Could not delete image")
            return
        with Db(self.file_list) as db:
            db.delete_image(path)
        notification = f"{os.path.basename(path)} has been deleted."
        if len(notification) > 64:
            notification = "..." + notification[-61:]
        self.icon.notify("Deleted wallpaper", notification)

        self.trigger_image_loop(None)

    def minimize_to_tray(self, _event):
        self.Hide()  # Hide the main window

    def restore_from_tray(self):
        self.Show()  # Restore the main window

    def show_logs_folder(self):
        for handler in logging.getLogger().handlers:
            if isinstance(handler, logging.FileHandler):
                subprocess.Popen(["explorer", "/select,", os.path.abspath(handler.baseFilename)])
                return

        # Create error modal if we couldn't find a logs folder
        msg = "Could not open logs folder - no active file logger was found."
        utils.error_dialog(self, msg)

    def on_exit(self):
        require_gui_thread("application shutdown")
        if self.shutting_down:
            return
        self.shutting_down = True
        if getattr(self, "cycle_timer", None):
            self.cycle_timer.Stop()
        if getattr(self, "icon", None):
            self.icon.stop()  # Remove the system tray icon
        if getattr(self, "observer", None):
            self.observer.stop()
        if getattr(self, "keybind_listener", None):
            self.keybind_listener.stop()
        wx.Exit()

    def open_file_viewer_window(self, _event):
        frame = FileViewerFrame(self, "File Viewer")
        frame.Show()


class MyEventHandler(FileSystemEventHandler):

    def __init__(self, file_list: str, dir_path: str, eagle_mode: bool = False,
                 eagle_folder_ids: Optional[list[str]] = None):
        super().__init__()
        self.file_list = file_list
        self.dir_path = dir_path
        self.eagle_mode = eagle_mode
        self.eagle_folder_ids = eagle_folder_ids
        self.eagle_timer = None
        self.debounce_time = 3  # seconds

    def on_created(self, event):
        if event.is_directory or event.src_path.endswith("@SynoEAStream"):
            return
        logger.debug(f"File created: {event.src_path}")
        self.add_file(event.src_path)

    def on_modified(self, event):
        # TODO Add way to remove eagle files if the folder_id in metadata.json is changed.
        if event.is_directory or event.src_path.endswith("@SynoEAStream"):
            return
        # Ignore Eagle JSON files
        if event.src_path.endswith("metadata.json"):
            return
        logger.debug(f"File modified: {event.src_path}")
        self.add_file(event.src_path)

    def add_file(self, file_path: str):
        file_path = file_path.replace("\\", "/")
        if self.eagle_mode:
            logger.debug(f"Adding '{file_path}' in Eagle mode. eagle_folder_ids={self.eagle_folder_ids}")
            base_dir = os.path.dirname(file_path)
            file_path = eagle.parse_eagle_folder(base_dir, self.eagle_folder_ids)
            eagle._save_eagle_meta_cache()
            if file_path is None:
                return
        with Db(file_list=self.file_list) as db:
            db.add_images([file_path], ephemeral=True)

    def on_deleted(self, event):
        if event.is_directory or event.src_path.endswith("@SynoEAStream"):
            return
        logger.debug(f"File deleted: {event.src_path}")
        file_path = event.src_path.replace("\\", "/")
        with Db(file_list=self.file_list) as db:
            db.delete_image(file_path)


if __name__ == '__main__':
    app = wx.App()
    try:
        PyWallpaper().post_init()
        app.MainLoop()
    except Exception:
        logger.exception("Pywallpaper halted with an error:")
        raise
