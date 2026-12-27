# pyWallpaper

pyWallpaper is a Windows system tray app that cycles images from a list you choose as your desktop wallpaper. It applies the same background to all monitors, so monitors with different sizes or orientations may display it differently.

## Getting started

1. Follow [Local setup](docs/dev_setup.md#first-time-setup) to install dependencies and prepare the checkout.
2. Run [`run.bat`](run.bat) from the checkout folder.
3. Right-click the pyWallpaper tray icon and select **Show Window**.
4. Select the file list you want to use, then click **Open File Viewer**. Use **Add Files** to pick individual images or **Add Folder** to include a folder.

In File Viewer, double-click a **Filepath** to open the image or folder. **Delete Selected** removes the selected entries from the list database. The tray menu's **Remove Image** marks the current image inactive in the list and leaves the file in place. **Delete Image** asks for confirmation, then moves the file to the configured deletion path and removes its entry from the list.

## Configuration

On first launch, the app copies [`conf/config.ini.dist`](conf/config.ini.dist) to `conf/config.ini`. Edit your local `conf/config.ini` and restart the app to load the changes.

### Random algorithm

Set `Random algorithm` under `[Settings]` to choose how the app picks wallpapers.

- **Pure** picks randomly from the available images.
- **Weighted** gives less frequently used images a higher chance of being picked.
- **Least used** picks randomly from the images that have been used the fewest times.

## Troubleshooting

If `run.bat` exits before the tray icon appears, follow [Startup troubleshooting](docs/dev_setup.md#startup-troubleshooting) to see the error and check first-run files or missing dependencies.

If the wallpaper is sized for the wrong monitor, set `Force monitor size` under `[Settings]` in `conf/config.ini`. Use the target display's width and height in pixels, with a space after the comma.

```ini
Force monitor size = 1920, 1080
```

For project work, see [Contributing](docs/contributing.md) and the [Feature backlog](docs/backlog.md).
