---
name: use-instructions
description: Explain how to create, reference, and load agent instructions in Skiller. Use when working with agent instructions or configuring them in a flow.
---

# Use Instructions

## What Is an Instruction?

An instruction is Markdown text that provides an agent with guidance for its work. Skiller Runtime reads the instruction and appends its content to the agent's `system` message. The agent receives the text, not access to the source file.

## Instruction Format

Begin each instruction with YAML metadata between `---` markers. Include `name` and `description`, followed by the instruction text in Markdown. Use a lowercase name with numbers and hyphens as needed; match the instruction directory name, or the file stem for a standalone file. Write the description to explain what the instruction does and when to use it. These metadata are a convention; Runtime does not validate them.

For a multi-file instruction, give every Markdown file the same `name` as the directory and its own `description`. For example, `dev-skiller/architecture.md` and `dev-skiller/workflow.md` both use `name: dev-skiller`.

```markdown
---
name: code-review
description: Review code changes for errors and risks. Use when a code review is requested.
---

# Code Review

Review the changes and report actionable findings.
```

## Referencing Other Instructions

Refer to another instruction by name in square brackets, for example `[code-review]`, rather than linking to its source file. This is a semantic reference: Runtime does not follow it or load the referenced instruction automatically. Whoever configures the agent is responsible for adding all needed instructions to the flow.

## Adding Instructions to an Agent

Declare instructions on an agent step in the order they should appear:

```yaml
instructions:
  - code-review
  - dev-skiller/
  - "./local-rules.md"
```

`code-review` is searched in the instruction paths. `./local-rules.md` refers directly to a file relative to the flow.

## Instruction Paths

Runtime searches the packaged directory first, then each configured `instruction_paths` directory, in order. With `instruction_paths: []`, only the packaged directory is searched; the working directory is not added.

- `<instruction-name>` searches only for `<instruction-name>.md`.
- `<instruction-name>/` searches only for that directory and loads its direct `*.md` files alphabetically.

The first match wins. There is no fallback between files and directories.

Explicit file paths bypass the search paths. They accept absolute paths, `~/`, `$VAR`, and `${VAR}`. Relative paths resolve from the flow directory. Environment variables must exist and be non-empty in the Runtime process.

Runtime reads files as UTF-8 and appends their full text to `system` in the declared order, separated by blank lines. References and loaded content are not workflow-template rendered.

Missing or unreadable files, missing directories, directories without `*.md` files, and missing or empty variables produce `CONFIG_INVALID`. The model is not called. The flow continues to `next`, or completes if no next step exists, without failing the run.
