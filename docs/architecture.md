# Architecture

pyWallpaper is a Windows desktop application that cycles a selected image list as the desktop wallpaper. It runs locally and is controlled through a wxPython window, a system tray icon, and optional global keyboard shortcuts.

## Components

| Component | Responsibility |
| --- | --- |
| [`src/main.py`](../src/main.py) | Owns the wx window, timers, wallpaper job admission, history, and tray commands. Starts the wallpaper worker and applies its results to the UI. |
| [`src/file_viewer.py`](../src/file_viewer.py) | Owns the wx File Viewer for browsing and managing the selected file list. |
| [`src/wallpaper_worker.py`](../src/wallpaper_worker.py) | Selects, renders, applies, and preloads wallpapers. Uses Pillow for rendering and Windows APIs to set the desktop background. |
| [`src/db.py`](../src/db.py) | Owns SQLite access, migrations, file lists, image metadata, and selection history counters. |
| [`src/utils.py`](../src/utils.py) and [`src/eagle.py`](../src/eagle.py) | Load INI settings and scan ordinary folders and Eagle libraries for images. Watchdog events in `main.py` keep watched folders in sync. |
| [`src/keybind_listener.py`](../src/keybind_listener.py) | Captures and matches global keyboard shortcuts with pynput. |

## Runtime flow

1. [`run.bat`](../run.bat) starts `src/main.py`. The application migrates the database and loads local settings before starting its normal GUI and background activity.
2. A timer, GUI action, tray menu item, or shortcut requests a wallpaper change. The GUI thread admits the job and snapshots the values the worker needs.
3. The worker selects or looks up the image, renders it, and applies it to Windows. The GUI handles the posted result, updates history and timers, and presents any user-facing error.
4. Folder scans update the database independently of the GUI. Subsequent wallpaper selections see the updated image lists.

## Local state

- [`conf/config.ini.dist`](../conf/config.ini.dist) is the template for the user-edited `conf/config.ini`. The application copies it on first use.
- `conf/settings.json` stores choices saved by the application, including keybindings.
- `conf/logging.yaml` configures logging at startup. See [Local setup](dev_setup.md#first-time-setup) for a minimal example.
- `database/main.db` stores file lists and their images. The `version` table is the schema marker. `file_lists` maps display names to per-list image tables.

Read [Thread ownership](threading.md) before changing callbacks, job admission, or shutdown. See [Testing](testing.md) for the checks that cover these boundaries and [Coding principles](coding-principles.md#backwards-compatibility) for changes to saved data.
