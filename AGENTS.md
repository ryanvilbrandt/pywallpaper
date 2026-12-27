# pyWallpaper

pyWallpaper is a personal Windows desktop app that cycles a user-selected list of wallpaper images and runs in the system tray.

## Working in this repo

- GitHub allows `ryanvilbrandt` and `cvilbrandt` to push directly to `master`. Other contributors use a topic branch and a pull request targeting `master`. Follow [Contributing](docs/contributing.md) before creating branches, committing, or pushing.
- Preserve existing installs by default. Before changing configuration, saved settings, or database schemas, read [Backwards compatibility](docs/coding-principles.md#backwards-compatibility) and consider users who pull `master` after skipping commits.
- Keep local config, the wallpaper database, backups, and credentials out of commits. Use disposable data for migration and deletion tests.
- Keep wx calls and GUI-owned state on the main thread. Read [Thread ownership](docs/threading.md) before changing tray callbacks, keybindings, wallpaper work, or shutdown.
- Use Windows, Python 3.11+, and the repo's `venv`. Run the fast suite from the repo root with `venv\Scripts\python.exe -m unittest discover -s tests/unit -v`. See [Testing](docs/testing.md) for isolated SQLite integration tests.
- Keep the review and planning effort proportional to the change. Review the patch, the relevant tests, and any upgrade behavior before handing it back.

## Repository docs

| Guide | Covers |
| --- | --- |
| [README](README.md) | User installation, usage, and troubleshooting |
| [Architecture](docs/architecture.md) | Runtime flow, module responsibilities, and local state |
| [Local setup](docs/dev_setup.md) | Dependencies, first launch, and debug mode |
| [Testing](docs/testing.md) | Automated tests and manual Windows checks |
| [Contributing](docs/contributing.md) | Git workflow and the installed skills and agents |
| [Coding principles](docs/coding-principles.md) | Code conventions and compatibility policy |
| [Decisions](docs/decisions/README.md) | Design decisions that affect future changes |
| [Planning and implementation](docs/spec-driven-development.md) | Optional workflow for larger changes |
| [Feature backlog](docs/backlog.md) | Unscheduled improvements |
