"""The tool list's groups (ADR-0183): one module per group, each holding its tools as `TOOLS`, a tuple of `tool_list.Tool`. A group edits
only its own module, so the groups that move their tools into the list side by side never edit one file. `tool_list.GROUPS` names them in
the list's order."""
