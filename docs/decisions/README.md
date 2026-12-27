# Design decisions

Read the relevant decision before changing a boundary it covers. Record a new decision when the reasoning behind a lasting choice would be hard to recover from the code, such as a change to thread ownership or the format of user data. Keep everyday implementation notes with the code or in the relevant guide.

Use the [decision template](_template.md) for a new record. Link a superseding decision when a previous choice is retired.

| Decision                                                                                                                                   | Code and guidance                                                                                                                                                  |
|--------------------------------------------------------------------------------------------------------------------------------------------|--------------------------------------------------------------------------------------------------------------------------------------------------------------------|
| wx owns the GUI and its mutable state. Background work crosses the boundary with commands and immutable job data.                          | [Thread ownership](../threading.md), [main.py](../../src/main.py), [wallpaper_worker.py](../../src/wallpaper_worker.py)                                            |
| The app preserves local data and supports in-place upgrades from the versions users actually run, including skipped updates from `master`. | [Backwards compatibility](../coding-principles.md#backwards-compatibility), [db.py](../../src/db.py), [utils.py](../../src/utils.py), [main.py](../../src/main.py) |
