# E2B Sandbox

`easy_agent` is E2B-first.

## Required env

```bash
E2B_API_KEY=e2b_...
```

## CLI

```bash
python examples/easy_api.py --environment e2b
```

Verbose runtime logs:

```bash
python examples/easy_api.py --environment e2b --e2b-verbose
```

## Notes

- Local backend remains available for tests/dev via `--environment local`.
- Tool behavior stays the same across backends (`read_file`, `edit_file`, `run_shell`).
- `E2B_API_KEY` is the primary env var. `e2b_key` is also accepted as a local fallback alias.
