---
name: skill-writer
description: '[AI Agent Toolkit] Create or revise a repo skill for a repeatable pyWallpaper workflow.'
category: meta
---

# Skill writer

1. Define the recurring task, its trigger, and the result the user expects. Search `.agents/skills` for an existing skill to extend.
2. Create `.agents/skills/<name>/SKILL.md` with frontmatter containing `name` and `description`. Match the folder name and describe when the skill should be used.
3. Give the workflow a short sequence with any required inputs and verification. Use repo-relative references for supporting docs and Windows commands that match this checkout.
4. Add a supporting file only when it makes the workflow easier to repeat. Validate referenced paths and run any commands you added where applicable.
