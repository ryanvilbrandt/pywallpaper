# Local setup

## First-time setup

Install [Python 3.11 or newer](https://www.python.org/downloads/) on Windows. Open PowerShell in the checkout folder and run the following commands. The launch scripts use the repo-local `venv` directory.

```powershell
python -m venv venv
.\venv\Scripts\python.exe -m pip install -r requirements.txt
New-Item -ItemType Directory -Path database -Force | Out-Null
```

If `conf/logging.yaml` is missing, save the following as that file. The application reads it at startup. This example uses console logging.

```yaml
version: 1
disable_existing_loggers: false
root:
  level: INFO
  handlers: []
```

Continue with the [README quick start](../README.md#getting-started) to launch the app and add images.

## Startup troubleshooting

Run the following from the checkout folder to see the first startup error in a console. Verify that `conf/logging.yaml` and the `database` directory exist. If an update added a dependency, rerun the dependency install command above. If the error identifies an invalid setting, compare that setting with [`conf/config.ini.dist`](../conf/config.ini.dist) and preserve the rest of your local config.

```powershell
.\run_in_debug.bat
```

### Debug mode

Set `PYWALLPAPER_DEBUG_MODE` before starting the app to enable debug logging in the console, show the main window at launch, and make its close button exit the app.

```powershell
$env:PYWALLPAPER_DEBUG_MODE = '1'
.\run_in_debug.bat
Remove-Item Env:PYWALLPAPER_DEBUG_MODE
```

The app exits before the final command clears debug mode for subsequent launches from the same PowerShell session.

## Testing upgrades

Before trying an upgrade on existing data, close the app and copy `conf/config.ini`, `conf/settings.json`, and `database/main.db` if present. Exercise the update in a separate checkout with copies of those files. See [Testing](testing.md) for isolated database test commands and [Backwards compatibility](coding-principles.md#backwards-compatibility) for upgrade expectations.
