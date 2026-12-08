# Changelog

Notable changes, newest first. Dates are YYYY-MM-DD. Engine versions follow `engine/pyproject.toml`.

## [Unreleased]

### Added
- An MCP client reads a ply run's bracket as a percentage of the load held, not a bare fraction, and both the bond's and the plies' answers carry a one-line basis (what the number rests on); the repair bank's judge of "add a step and carry it until it cannot hold the load" reads the run's own line as naming its plies and its bond (ADR-0107 amendment 7, the check of PR 466).
