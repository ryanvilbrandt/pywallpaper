---
name: implement
description: '[AI Agent Toolkit] Implement a pyWallpaper plan in task order, verify the work, and update the local checklist.'
category: workflow
---

# Implement

1. Read `AGENTS.md`, `specs/plan.md`, `specs/tasks.md`, and the relevant guides. If a plan lives elsewhere, use the path supplied by the user.
2. Work through the tasks in dependency order. Follow the plan's design and compatibility requirements. Surface a material change to scope or behavior before committing to it.
3. If a task names a specialist, use the task override or the plan default. Delegate when authorized and the current client can invoke the agent. Otherwise, read the corresponding `.agents/agents` definition if available and complete the work directly.
4. Check the result of each task before marking its checkbox complete. Review any delegated changes yourself. Run the relevant unit tests after behavior changes and use `docs/testing.md` for isolated database tests and Windows checks.
5. Review the final diff against the plan. Report the completed work, checks run, and any remaining decisions or manual verification.

Use `docs/contributing.md` for the branch and PR workflow. A request to implement a plan authorizes edits and local verification. Follow the user's instructions for committing and publishing.
