# Coding principles

## Python and application boundaries

- Keep changes compatible with Python 3.11. Use the standard library or existing dependencies when they fit.
- Use `snake_case` for functions and values and `PascalCase` for types. Name persisted keys and user-facing options consistently with their existing meaning.
- Keep wx access and GUI-owned state on the main thread. Use [Thread ownership](threading.md) to choose the correct dispatch path. Keep wallpaper worker requests and results self-contained.
- Bind SQL values as parameters. Where a statement needs a table identifier, use a validated name from the app's table mapping and quote it as an identifier.
- Report failures with enough context for the user to act. Use the app's logging for diagnostic details and keep sensitive data out of logs and fixtures. Measure wallpaper hot paths before optimizing them.

## Backwards compatibility

**Keep existing installs working by default.** Users usually pull `master` directly and may skip many commits. Consider persisted settings, file-list data, existing workflows, and the supported Python version when changing behavior. Internal refactors can proceed as long as those contracts still hold.

### Config and saved settings

- Treat `conf/config.ini` and `conf/settings.json` as user data. Supply defaults for new options when they are absent and preserve explicit values, including valid false, zero, or empty values. Keep [`conf/config.ini.dist`](../conf/config.ini.dist) aligned with the loader's defaults and documented options.
- Handle renamed keys and legacy values at load time when there is a clear conversion. Prefer the current key if both are present and leave user-edited INI files in place. If a file must be rewritten, preserve unrelated settings and user comments where practical, keep a recoverable copy for format changes, and replace the file only after a successful write.
- If a file cannot be safely read or converted, stop startup with a human-readable message identifying the file, the offending setting or format when known, and the next step. Make the message visible from a normal tray launch. Keep the original and put the technical details in the log.

### SQLite migrations

- Extend the numbered sequence in [`Db.migrate`](../src/db.py). Keep previously shipped steps usable so a database can upgrade from an older supported version through every intervening migration. Preserve file lists, file paths, selection counters, and other user state.
- Make each new schema step and its version update atomic. Advance the version only after the schema change and any backfill succeed. An interrupted step should roll back or be safely retryable. If a database was written by a newer app and cannot be opened safely, explain how to use a compatible app version or restore a backup before attempting writes.
- Prefer additive changes and backfills over deleting or recreating tables. For a risky or irreversible change, provide a backup and recovery path and verify it on a copy. Document any limit on opening migrated data with older code.

### Deliberate breaks

The maintainer may approve a break when keeping the old format or behavior would cost more than the users gain. Agree on the upgrade or recovery path before landing it. Tell the regular users what changed and what to do before they next pull `master`. Put essential upgrade steps in the README, with the affected version and any backup or restore instructions.

Use [Semantic Versioning](https://semver.org/) for versions in [`src/version.py`](../src/version.py). While the app is on `0.x`, use a new minor version for a deliberate break and flag it explicitly. Once the public compatibility contract is stable at `1.0.0`, breaking changes require a major version bump. Keep this communication independent of any formal release process.

See [Upgrade tests](testing.md#upgrade-tests) for examples of what to exercise.
