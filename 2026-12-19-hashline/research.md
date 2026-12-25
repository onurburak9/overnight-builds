# Research

- oh-my-pi README (raw.githubusercontent.com/can1357/oh-my-pi/HEAD/README.md, read Dec 19 11:24 PM):
  fork of Mario Zechner's Pi, "A coding agent with the IDE wired in"; hashline edits ("points at
  anchors instead of retyping the lines"; stale files rejected), TTSR stream rules (rule dormant
  until a regex matches model output, then abort, inject, retry), advisor (second model reviews
  each turn), LSP-aware renames, reads CLAUDE.md and .claude skills/MCP. MIT.
- omp source, public shallow clone at d2bc257 (Dec 20 04:24 +0100):
  - packages/coding-agent/src/edit/hashline-compact.md: the model-facing format. Header
    `[PATH#TAG]` with a 4-hex snapshot tag; ops `PUT N.=M:` (replace inclusive range with `+` body),
    `PUT <N:` insert before, `PUT >N:` after, `PUT >$:` append, `CUT N.=M` delete, `N*` syntax
    block ops, `@name` registers, `REM`, `MV`. Body rows start with `+`; lone `+` is a blank line.
    "Re-read after each edit: tag/numbers change."
  - packages/natives/native/index.d.ts: `hashlineFileHash(text)` -> 4-hex tag for the whole file;
    `hashlineFormatNumberedLines` -> `N:line` rows; `EditStore.recordSnapshot` keeps session
    snapshots and seen lines; failed apply carries errorKind (`unseen_lines`, `stale_tag`, `parse`).
  - packages/coding-agent/CHANGELOG.md: "Stale hashline edits show where anchored lines moved or
    changed and reject edits aimed at an old line number that now points to unrelated text."
  - packages/metaharness: omp has its own edit benchmark adapter (adapters/edit) comparing edit
    strategies across models; prior art for tonight's bake-off.
- Claude Code's Edit tool (known behaviour): exact `old_string` must be unique unless replace_all;
  refuses if the file was not read or changed since it was read.
- Claude Code hooks docs (https://code.claude.com/docs/en/hooks, read Dec 20 ~12:00 AM PT; first
  100k of 120k chars): "Exit with code 2 to block the action ... a `PreToolUse` hook blocks the
  tool call"; "The message that comes with the block is your hook's stderr"; Claude gets it as the
  tool's error ("PreToolUse:Bash hook error: [...]: ..."); "Claude never sees stderr from a hook
  that exits 0". Input on stdin with tool_name, tool_input, tool_use_id. MCP tools are named
  `mcp__<server>__<tool>`; a server-wide matcher needs `.*` (e.g. `mcp__hashline__.*`).
  stream_rules.py matches that contract; the settings example names the tools explicitly.
- Claude Code MCP docs (https://code.claude.com/docs/en/mcp, read Dec 20 ~2:35 AM PT, first 100k of 120k chars):
  `claude mcp add [options] <name> -- <command> [args...]`; "`--env` accepts multiple `KEY=value` pairs ... place
  at least one other option, such as `--transport stdio`, between `--env` and the server name"; `--scope project`
  -> `.mcp.json`; "Claude Code prompts for approval in interactive sessions before using project-scoped servers
  from `.mcp.json` files"; `claude -p` loads them without asking.
- Claude Code settings docs (https://code.claude.com/docs/en/settings, read ~2:36 AM): permissions allow/deny
  lists in .claude/settings.local.json etc.; "Rules take the form Tool or Tool(content)"; deny rules apply right
  away (allow rules in a committed project file wait for workspace trust).
