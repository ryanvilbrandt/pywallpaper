---
name: test
description: '[AI Agent Toolkit] Inspect a pyWallpaper change for test gaps, write focused regression tests, and run the applicable unittest checks.'
category: workflow
---

# Test

Read `AGENTS.md` and `docs/testing.md`. Choose the patch using **Selecting the Git diff** in `docs/contributing.md`.

1. Identify changed behavior and check what the existing tests already cover. Add a focused test when it can catch a concrete regression that the current suite misses.
2. Use `unittest` and the repo's existing test patterns. Use a disposable database or files for integration tests. For compatibility changes, consider an older fixture, a fresh install, and a failed or repeated upgrade as applicable.
3. Run the new or affected tests and the fast unit suite. Run isolated SQLite integration tests for data access and migration changes.
4. Treat a new failure as a possible regression. Update an existing assertion only when the intended behavior changed and explain the change in your report.
5. Report what ran, what failed, and any verification still needed on Windows.

Keep edits within test files unless the user asks for a production fix.
