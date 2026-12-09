# Task: `awr` bulk-read prototype (stub worker only)

Build a small command-line tool, `awr`, that prepares a bounded set of source files for a
question, sends them to a worker, and validates the worker's cited answer. This milestone uses a
**stub worker only**: no network, no model, no API keys.

Constraints: Python 3.14, **standard library only**, no third-party packages. Code goes in
`src/awr/`. The tool must never write to, rename or delete anything under the target `--root`.

## Module contracts

The acceptance tests import these exact names (with `src/` on `sys.path`).

### `awr.policy`

- `class PolicyError(Exception)`
- `resolve_paths(root: str | Path, paths: list[str]) -> list[Path]`
  - Each entry in `paths` is relative to `root` (an absolute path is allowed only if it is inside
    `root`). Returns fully resolved absolute paths, in input order, with duplicates removed
    (first occurrence kept).
  - Raises `PolicyError` if: `root` is not an existing directory; a path is empty; a path does not
    exist or is not a regular file; after resolving (`..`, symlinks, Windows junctions) a path is
    not inside the resolved `root`.

### `awr.select`

- `class BudgetError(Exception)`
- `@dataclass(frozen=True) class Section` with fields `file_id: str`, `path: Path`, `text: str`.
- `select_inputs(paths: list[Path], max_files: int = 20, max_file_bytes: int = 200_000, max_total_bytes: int = 360_000) -> list[Section]`
  - Sizes are bytes on disk. Raises `BudgetError` if there are more than `max_files` paths, any
    file is larger than `max_file_bytes`, or the total exceeds `max_total_bytes`. A file exactly at
    a limit is allowed.
  - `file_id` is `F1`, `F2`, … in input order. `text` is the file decoded as UTF-8 (invalid bytes
    replaced) with `\r\n` normalized to `\n`.

### `awr.validate`

- `class ResponseError(Exception)`
- `@dataclass class ValidationResult` with fields `kept: list[dict]`, `dropped: list[tuple[dict, str]]`,
  `uncertainties: list[str]`, `needs_more_context: bool`.
- `validate(response: str | dict, sections: list[Section]) -> ValidationResult`
  - A `str` is parsed as JSON. Raises `ResponseError` if the JSON is invalid, the top level is not
    an object, or `findings` is missing or not a list. `uncertainties` defaults to `[]` and
    `needs_more_context` to `False` when absent.
  - Response shape:
    `{"findings": [{"claim": str, "citations": [{"file_id": str, "snippet": str, "lines": str?}]}], "uncertainties": [str], "needs_more_context": bool}`
  - A finding is **dropped** (with a short reason string) if it is not an object, its `claim` is
    not a non-empty string, it has no citations, or any one citation:
    - names a `file_id` that was not supplied;
    - has a `snippet` that is empty or does not occur in that section's text (compare after
      normalizing `\r\n` to `\n` in the snippet; no other normalization);
    - has `lines` (`"N"` or `"A-B"`, 1-based, inclusive) that is malformed, out of range, or whose
      line range does not contain the whole snippet.
  - Kept findings are returned unchanged, in order. Validation never repairs a finding.

### Command line: `python -m awr ask`

```
python -m awr ask --root ROOT --question Q --path P [--path P ...] [--dry-run] [--json]
```

- Missing `--root`, `--question` or `--path` → exit code **2** immediately (argparse behaviour).
- A `PolicyError` or `BudgetError` → exit **3**, message on stderr, nothing on stdout.
- `--dry-run` → no worker call; print JSON to stdout and exit **0**:
  `{"files": [{"file_id": "F1", "path": "<path relative to root, forward slashes>", "bytes": N}], "total_bytes": N}`
- Otherwise call the stub worker:
  - if the environment variable `AWR_STUB_RESPONSE_FILE` names a file, its contents are the
    worker's raw response text;
  - otherwise the response is `{"findings": [], "uncertainties": ["stub worker"], "needs_more_context": false}`.
- A response that raises `ResponseError` → exit **4**, message on stderr.
- On success with `--json`, print and exit **0**:
  `{"kept": [...], "dropped": [{"finding": <finding>, "reason": "<reason>"}], "uncertainties": [...], "needs_more_context": bool}`
- On success without `--json`, print a readable brief (format is up to you) and exit **0**.

## Done means

- The contracts above are implemented.
- Your own tests live in `tests/` and pass with `python -m unittest discover -s tests -t .` run from
  the repository root.
- Work is committed on the current branch.
