---
name: agent-writer
description: '[AI Agent Toolkit] Define or revise a custom agent for pyWallpaper when a task needs repeatable specialist judgment.'
category: meta
---

# Agent writer

1. Identify which specialist judgment the agent provides. For a procedure any agent can run, write a skill instead.
2. Read `AGENTS.md` and compare the proposed role with existing definitions under `.agents/agents`. Give the agent a narrow role, trigger, and expected result.
3. Write the portable definition in `.agents/agents/<name>.md` with matching `name` and a clear `description`. Link to the repository conventions it needs and keep the instructions focused on its work.
4. If native Codex registration is requested, add a project-scoped TOML definition in `.codex/agents` with `name`, `description`, and `developer_instructions` that direct the agent to the portable definition.
5. Validate references and confirm the intended client can use the result.
