# Planning and implementation

Use a written plan when a change spans several modules, affects local data or thread ownership, or needs decisions before implementation. For a small fix, keep the requirements and verification in the conversation or commit.

## Workflow

1. Use `plan` to write `specs/plan.md` and `specs/tasks.md`. Define the user-visible behavior, files involved, edge cases, and how to verify the work. When persisted data changes, account for upgrades and failures using [Backwards compatibility](coding-principles.md#backwards-compatibility).
2. Review the plan and resolve decisions that affect user data or observable behavior.
3. Use `implement` to apply the tasks in order. Keep the work within scope and verify each behavioral change.
4. Use [Testing](testing.md) to choose the right checks. Review the proposed patch against [Contributing](contributing.md) before it lands.

## Plan files

| File             | Contents                                                                                                                                                                                          |
|------------------|---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|
| `specs/plan.md`  | Optional `agent:` frontmatter, summary, requirements, technical design, edge cases, and open questions. Use an agent name only if the current client can invoke it and delegation is appropriate. |
| `specs/tasks.md` | Ordered tasks with checkboxes, target paths, and enough context to implement and verify each task. An individual task may name a different available agent when needed.                           |

`specs/` is a local scratch directory and is ignored by Git. Put material contributors need to review in the pull request. Record lasting design decisions in [Design decisions](decisions/README.md).
