I want to open the per-day and per-week numbers of the session audit in Excel.

Add a `--csv FILE` option to `session-audit/audit.py` that also writes the table of `--by day` or
`--by week` to a CSV file, one row per period, with a header row. Without `--by`, stop with an error.
Without `--csv`, nothing changes.
