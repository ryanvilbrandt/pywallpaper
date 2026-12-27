# Contributing

pyWallpaper is maintained by one developer. Review and test changes before landing them. A topic branch is useful for larger experiments or changes that benefit from review.

## Branches and pull requests

- Only `ryanvilbrandt` and `cvilbrandt` can push directly to `master` under the [GitHub ruleset](https://github.com/ryanvilbrandt/pywallpaper/rules/30647659).
- Other contributors create a topic branch from the current upstream `master` and open a GitHub pull request targeting `master`. Use a fork if you lack write access to the upstream repo.
- Each local branch tracks its same-named branch on the intended push remote. The branch you start from and the branch you track can differ. Verify the tracking and push destinations with `git branch -vv` and `git remote -v` before committing or pushing.
- Use a short, imperative commit subject. Before landing a change, inspect the diff and run the checks that apply from [Testing](testing.md). In a pull request, explain the user impact, how it was verified, and any upgrade steps.
- Keep local settings, databases, logs, credentials, and scratch plans out of commits. Follow the [compatibility policy](coding-principles.md#backwards-compatibility) when changing behavior or local data. Users who update from `master` need relevant upgrade instructions before they pull.

## Selecting the Git diff

- When the user names a commit range or patch, use that scope.
- On a topic branch, find the fork point with `git merge-base master HEAD`. Review `git diff <base>` to include staged and unstaged changes along with the branch commits. Use `origin/master` as the merge-base reference if the local `master` ref is absent.
- On `master`, use `git diff HEAD` for work before a direct commit. To include unpublished local commits in the task, compare against `origin/master` after checking which commits are ahead. For already published work, use the commit or range under review.
- Use `git status --short` to identify new files in scope, since ordinary diffs omit untracked files.

## Working with AI skills and agents

Codex discovers repo skills in [`.agents/skills`](../.agents/skills). Invoke one by name in the skill picker or use its name with the `$` prefix in a prompt. If you also use a global copy, choose the repo copy for pyWallpaper. The [`.codex/agents`](../.codex/agents) TOML files register custom subagents in local Codex. Each loads its instructions from the corresponding portable definition in [`.agents/agents`](../.agents/agents).

| Skill         | Use                                                                                 |
|---------------|-------------------------------------------------------------------------------------|
| `plan`        | Write a local design and task list for a change that needs planning.                |
| `implement`   | Execute and verify the tasks from a local plan.                                     |
| `test`        | Find coverage gaps and run focused regression tests.                                |
| `update-docs` | Bring affected docs in line with a patch or a commit range.                         |
| `review`      | Review a patch for bugs, regressions, and testing gaps before it lands.             |
| `humanizer`   | Revise prose for clarity and a natural voice while preserving the author's meaning. |

| Agent              | Use                                                        |
|--------------------|------------------------------------------------------------|
| `agent-writer`     | Define or revise custom agents.                            |
| `bulk-reader`      | Locate and summarize relevant facts in large files.        |
| `git-engineer`     | Help with Git branches, commits, and GitHub pull requests. |
| `python-engineer`  | Work on the Windows Python app, its data, and its tests.   |
| `skill-writer`     | Define or revise a repeatable skill.                       |
| `technical-writer` | Draft and revise repository guidance and change summaries. |

For a larger change, start with `plan` and `implement`. Use `test` and `update-docs` when the patch needs them. Use `review` to check the proposed change before a direct commit or PR. For a small patch, a focused diff review and the relevant test are usually sufficient. See [Planning and implementation](spec-driven-development.md) for the plan format.
