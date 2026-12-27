---
name: plan
description: '[AI Agent Toolkit] Plan a larger pyWallpaper feature or fix. Create a focused design and ordered task list before implementation.'
category: workflow
---

# Plan

1. Read `AGENTS.md`, the relevant guides it links to, and the code that owns the behavior. Check the architecture, thread ownership, and compatibility guidance when those areas are involved.
2. Confirm the goal, user-visible behavior, and scope. Ask only about uncertainties that would change the design. Record reasonable assumptions.
3. Write `specs/plan.md` with the goal, testable requirements, technical approach, edge cases, upgrade impact when applicable, and verification. Record any unresolved decisions that affect implementation.
4. Write `specs/tasks.md` as an ordered checklist. Include target files and a verification step for each meaningful behavior change.
5. Confirm that every requirement maps to a task. Report the plan and task paths and surface any decisions that need the user's input.

If delegation is appropriate, include an optional `agent:` name in the plan or an `(agent: <name>)` suffix on an individual task. Use a name only if the current client can invoke that agent. In local Codex, check `.codex/agents/*.toml` for native project agents. Treat a Markdown definition in `.agents/agents` as instructions to read when a native registration is unavailable.

Keep the plan local under the ignored `specs/` directory. Put the information that contributors need to review in the pull request.
