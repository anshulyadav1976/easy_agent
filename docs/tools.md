# Tools

Built-in tools:
- `read_file`
- `edit_file`
- `run_shell`

All tools:
- use strict JSON schema (`additionalProperties: false`)
- return dicts
- return `{"error": "..."}` on failures
- enforce bounded retries through loop-level adaptive recovery
- for `run_shell`, timeout values are clamped to safe bounds

These tools are environment-backed. By default, runtime is E2B-first.
