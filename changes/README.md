# What changed, one file per pull request

Every pull request into `main` adds one file here (ADR-0097 amendment 1). `CHANGELOG.md` and the table of decision records in `docs/README.md` are built from these files and from the records, and nobody edits them by hand, so two pull requests never clash there.

The file is `changes/<day>-<short-name>.md`, for example `changes/2026-12-26-change-files.md`. Each line starts with `Added: `, `Changed: ` or `Fixed: `, says in one sentence what changed for a reader, and ends with its decision record:

```
Fixed: a plate's own line in the example, one sentence long (ADR-0097 amendment 1).
```

A new or amended decision record also carries its row of the table, in its header, after the Area line: `- Index: <one sentence> (proposed; <what each amendment changed>)`.

- `node scripts/change-files.mjs check --base origin/main` says what is missing. The check "change-lines" runs it on every pull request into `main`.
- `node scripts/change-files.mjs move --base origin/main` moves what a branch wrote into the two lists the old way. Run it before taking `main` in, and there is nothing left to clash.
- `node scripts/change-files.mjs gather` builds the two lists and removes the files here. The merge desk does it about once a week, in a pull request of its own.
