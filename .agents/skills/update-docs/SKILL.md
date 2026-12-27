---
name: update-docs
description: '[AI Agent Toolkit] Update pyWallpaper documentation affected by pending changes, recent commits, or a pull request.'
category: workflow
---

# Update docs

Read the doc index in `AGENTS.md`. Choose the patch using **Selecting the Git diff** in `docs/contributing.md`.

1. Identify changes to user-visible behavior, developer commands, architecture, configuration, saved state, or contributor workflow.
2. Update the matching guide and verify all commands and references against the code. Use the README for user-facing behavior and upgrade steps. Link to an existing source of truth when it already explains the detail.
3. For a breaking change, follow `docs/coding-principles.md`. Document affected versions, the action users need to take before or after pulling `master`, and any recovery steps.
4. Review the doc diff for obsolete instructions and broken links. Summarize the doc updates and flag related gaps outside the patch's scope.

Keep edits within the documentation.
