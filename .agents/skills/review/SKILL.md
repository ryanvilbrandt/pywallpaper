---
name: review
description: '[AI Agent Toolkit] Review a pyWallpaper patch or commit range for defects, compatibility breaks, and missing tests. Use before a direct master commit or a pull request.'
category: workflow
---

# Review

Read `AGENTS.md`, `docs/coding-principles.md`, and relevant testing or design guidance. Choose the patch using **Selecting the Git diff** in `docs/contributing.md`.

1. Inspect the diff and enough surrounding code to trace how the changed behavior is reached. Check related decisions and tests.
2. Look for correctness problems, security issues, thread ownership violations, and regressions. Pay particular attention to existing INI and JSON files, SQLite upgrades, skipped updates from `master`, and failure or retry paths when relevant.
3. Identify specific missing tests or inaccurate docs when they affect confidence in the change.
4. Return findings in severity order with a file and line, impact, and the conditions that trigger the issue. Use **blocking** for issues that should be fixed before landing, **suggestion** for a concrete improvement, and **nit** for a documented minor convention.
5. State whether the change is ready and mention gaps in verification. Report an empty findings list plainly when the patch has no actionable findings.

Review the work as it stands. Make edits only if the user asks for fixes.
