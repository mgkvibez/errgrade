# Changelog

## v0.2.0 - 2026-11-02

- New mode: `errgrade responses` grades the error bodies your API returns, where `check`
  grades the strings you raise. Reads dicts that are returned, handed to `jsonify`, or
  passed as an exception's `detail`/`message` keyword.
- Rules: `leaked-internals` (high: `str(exc)`, `repr(exc)`, `traceback.format_exc()`,
  `exc.args`, or a `traceback`/`stack`/`debug` field), `internal-path` (medium: an absolute
  server path in a body), `vague-error-body` (medium), `no-machine-code` (medium: nothing a
  client can branch on).
- Fixed before release, both found by the mode's own examples: a `{"error": {"code": ...,
  "message": ...}}` body was flagged even though it is the shape callers want, because only
  the outer dict was examined; and `"…/exports/%s.csv" % name` hid its path, because a
  percent-formatted value read as computed.
- `traceback.format_exc()` takes no arguments, so requiring an argument missed the most
  common leak of all.

## v0.1.0 - 2026-11-01

First release.

- Grades every literal message at a `raise` site on three axes: what went wrong, where,
  and what to do next. `A` to `D`, with the failing axes named.
- Five rules: `vague-error` and `literal-placeholder` (high), `no-context` and
  `bare-exception` (medium), `no-next-step` (low). One primary finding per message.
- Reads messages in positional arguments and in framework keywords (`detail=`,
  `message=`, `msg=`, `reason=`), so `HTTPException(status_code=401, detail=...)` is
  graded instead of being mistaken for a bare raise.
- `literal-placeholder` catches the string that is never formatted, where the reader
  sees `{name}` instead of their name.
- Skips `build/`, `dist/`, `node_modules/`, virtualenvs and `*.egg-info`, which otherwise
  double-count every finding.
- Excludes tests by default (`--include-tests` to opt in), because their messages are not
  user-facing.
- `# errgrade: ignore` suppresses one line.
- Exit codes 0 / 1 / 2, `--json`, `--fail-on high|medium|low|none`, `--top N`.

Calibration note: the first run against our own packages flagged
`HTTPException(status_code=500, detail=...)` as a bare raise and graded
`tenant is archived` as a `D`. Both were the linter's error, and both are fixed with
regression tests. The thresholds have not been tuned against anyone else's code yet, so
treat the first run on a new codebase as a conversation, not a verdict.
