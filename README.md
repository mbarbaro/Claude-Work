# Claude-Work

A shared workspace for collaborative work with [Claude Code](https://claude.ai/code).

## Structure

| Directory | Purpose |
|-----------|---------|
| `data/raw/` | Original source data — never modified |
| `data/processed/` | Cleaned, transformed, or generated outputs |
| `testing/` | Quick experiments and exploratory scripts |
| `tool/` | Reusable functions and utility modules |
| `projects/` | Larger works-in-progress, one subdirectory per project |

## Notes

- Large data files (`.csv`, `.parquet`, `.xlsx`, `.json`, `.db`) are excluded from version control.
- See `CLAUDE.md` for Claude Code conventions and session guidance.
