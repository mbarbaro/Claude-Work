# data/

This directory holds all datasets used or produced in this workspace.

## Subdirectories

| Directory | Purpose |
|-----------|---------|
| `raw/` | Original source data. **Never modify files here.** Treat as read-only. |
| `processed/` | Outputs from cleaning, transformation, aggregation, or model runs. |

## Naming Conventions

- Use descriptive, lowercase, hyphen-separated names: `customer-orders-2026.csv`
- Include a date or version suffix when a file is expected to be updated: `sales-2026-04.parquet`
- For processed files, indicate the transformation: `customer-orders-cleaned.csv`, `revenue-monthly-aggregated.csv`

## Data Policy

Large data files are excluded from git (see root `.gitignore`). If you need to document a dataset, add a short entry below or create a companion `*.schema.md` file describing its columns and source.

## Dataset Registry

| File | Location | Description | Source | Date Added |
|------|----------|-------------|--------|------------|
| *(none yet)* | | | | |
