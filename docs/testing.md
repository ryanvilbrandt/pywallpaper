# Testing

Use the repo's [local Windows setup](dev_setup.md). Tests use the standard library's `unittest` and `unittest.mock`.

## Unit tests

Run from the repo root. Select the unit directory explicitly so discovery reaches the test files.

```powershell
.\venv\Scripts\python.exe -m unittest discover -s tests/unit -v
.\venv\Scripts\python.exe -m unittest tests.unit.test_wallpaper_worker -v
```

[Unit tests](../tests/unit) cover wallpaper selection and rendering, GUI layout, keybindings, history, threading, and deletion. Use temporary paths or mocks for files, SQLite connections, clocks, Windows APIs, and GUI scheduling as appropriate. For thread dispatch, assert which action was queued and run it explicitly in the test. Avoid timing sleeps.

## SQLite integration tests

The [database suite](../tests/integration/database/test_db.py) opens `database/main.db` relative to its working directory and clears rows in its test list. Run it in a disposable workspace. This PowerShell block loads the suite from the checkout, initializes a fresh SQLite file in a temporary working directory, and restores the original directory before cleanup.

```powershell
@'
import os
import sys
import tempfile
import unittest
from pathlib import Path

from src.db import Db

suite = unittest.defaultTestLoader.loadTestsFromName(
    "tests.integration.database.test_db"
)
with tempfile.TemporaryDirectory(prefix="pywallpaper-db-") as scratch:
    previous = Path.cwd()
    try:
        os.chdir(scratch)
        Path("database").mkdir()
        with Db() as db:
            db.migrate()
        result = unittest.TextTestRunner(verbosity=2).run(suite)
    finally:
        os.chdir(previous)
sys.exit(not result.wasSuccessful())
'@ | .\venv\Scripts\python.exe -
```

## Upgrade tests

For a new migration, build a small fixture with a representative older schema and rows. Exercise the normal upgrade path and assert that the data survives, the version advances, and a second startup succeeds. Exercise a failed migration when it can leave state partially changed. For a settings change, cover an older file and a fresh install, plus the startup message for an unsupported or invalid file where applicable.

## Manual Windows smoke checklist

When a change affects the tray, wallpaper rendering, keybindings, dialogs, or shutdown, run the relevant checks on Windows with a disposable file list and image copies. Use Windows 11 first and repeat on Windows 10 when available and relevant.

- [ ] **Delete Image**, then **No**, closes the dialog and leaves the image and database entry in place.
- [ ] **Delete Image**, then **Yes**, moves the image to the configured deletion path, removes its entry, shows a notification, and advances the wallpaper.
- [ ] **Advance Image** on an empty list opens a dismissible dialog.
- [ ] **Show Window** restores the app window from the tray.
- [ ] **Show Logs Folder** opens a dismissible error dialog when no file logger is configured.
- [ ] **Exit** closes the tray icon and app without a late callback error.
- [ ] Repeated rapid **Advance Image** requests admit one wallpaper job at a time.
- [ ] **Show Previous Image** reapplies the preceding wallpaper from history.
- [ ] Padding preview and filepath text match their settings.
- [ ] The keybinding dialog saves and closes, and the saved shortcut invokes its action.

Record the app version, Windows version, checks run, and any failures in the change's PR, release notes, or handoff.
