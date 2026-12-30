---
title: Custom instructions
description: Create reusable Markdown instructions and add them to an agent.
---

Create a Markdown file, add its directory to the instruction paths, and reference it from the agent's flow.

## Format

Create `~/.skiller/instructions/code-review.md`:

```markdown
---
name: code-review
description: Review changes for errors and risks. Use when reviewing Python code.
---

# Code Review

Follow [use-python-style].
Report actionable findings ordered by severity.
Identify missing tests for changed behavior.
```

- `name`: lowercase letters, numbers, and hyphens; match the filename without `.md`.
- `description`: explain what the instruction does and when to use it.
- Body: Markdown guidance that Runtime appends to the agent's system message.

Metadata are a convention, not Runtime validation. The agent receives the text, not access to the source file.

For a multi-file instruction, use a directory such as `code-review/` with direct `*.md` files. Each file uses `name: code-review` and its own description. Reference it as `code-review/`; Runtime loads the files alphabetically.

## Add to instruction paths

In `~/.skiller/settings/config.json`, add the directory containing the file. Preserve your other settings:

```json
{
  "instruction_paths": ["~/.skiller/instructions"]
}
```

The reference `code-review` now searches for `code-review.md` in that directory, after the packaged instructions. Check the effective paths with `skiller config`.

## Reference other instructions

Use a name in square brackets, as in the example:

```markdown
Follow [use-python-style].
```

This is a textual reference, not a file link or an automatic import. You must also add `use-python-style` to the agent's instruction list.

## Add to an agent

In the flow YAML:

```yaml
- agent: reviewer
  system: "Review this project's Python changes."
  instructions:
    - use-python-style
    - code-review
  task: "Review the changes and report actionable findings."
```

Runtime loads both instructions in order and appends their text to `system`.

Alternatively, use an explicit file path without configuring search paths:

```yaml
instructions:
  - use-python-style
  - "./instructions/code-review.md"
```

The explicit path is relative to the flow YAML directory. See [Instructions](/docs/configuration/instructions/) for search rules, variables, and loading errors.
