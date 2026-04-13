# Claude-Work — Claude Code Workspace Guide

This file gives Claude Code persistent context about this repository. Read it at the start of every session.

## Repository Purpose

This is a shared workspace for collaborative work between the user (mbarbaro) and Claude Code. It is organized so Claude can find, reuse, and build on prior work across sessions.

## Directory Map

```
Claude-Work/
├── data/
│   ├── raw/        ← Original source data. Never modify files here.
│   └── processed/  ← Cleaned, transformed, or generated outputs.
├── testing/        ← Quick experiments, one-off scripts, exploratory work.
├── tool/           ← Reusable functions and modules. Check here before writing new utility code.
└── projects/       ← Larger, ongoing works-in-progress. Each project gets its own subdirectory.
```

## Conventions

### Before Starting Any Task
1. Check `tool/` for existing utilities that can be reused.
2. Check `projects/` for any in-progress work related to the task.
3. For quick experiments or prototypes, use `testing/`.

### Saving Data
- Large data files (`.csv`, `.parquet`, `.xlsx`, `.json`, `.db`) are excluded from git via `.gitignore`.
- Raw source data goes in `data/raw/` — never edit files there.
- Processed or generated data goes in `data/processed/`.
- If a dataset is small and should be version-controlled, discuss with the user first.

### Naming Conventions
- Files in `testing/`: descriptive name reflecting the experiment (e.g., `explore-api-responses.py`, `test-merge-logic.sql`).
- Files in `tool/`: verb-noun style reflecting function (e.g., `clean-text.py`, `fetch-data.sh`).
- Subdirectories in `projects/`: short kebab-case project name (e.g., `projects/sales-dashboard/`).

### Adding New Tools
When a function or script in `testing/` proves useful and generic, move or copy it to `tool/` and note it here or in `tool/README.md`.

## Data Policy
Large data files are gitignored. Only schemas, small samples, or reference tables should be committed. If the user provides a large dataset, save it to `data/raw/` and document what it is in `data/README.md`.
