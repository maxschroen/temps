# AGENTS.md

Guidance for coding agents working on temps, an interactive CLI for punch-clock time tracking. The README covers usage, how balances are calculated ("How It Works") and the project structure; this file covers what is *not* obvious from the code.

## Commands
```bash
uv sync                     # install runtime + dev dependencies
uv run pytest               # tests
uv run ruff check .         # lint
uv run ruff format .        # format
uv run temps                # start the app (interactive, needs a terminal)
```
- Run `uv lock` after changing dependencies and commit `uv.lock`.
- Run tests, lint and the format check before every commit.

## The user's data is irreplaceable
- `res/temps.duckdb` (all entries since the start date) and `res/user_config.json` are gitignored and exist only on the user's machine. **Never delete, overwrite, move or "reset" them**, and never suggest doing so in error messages.
- Tests must never touch them: the autouse fixture in `tests/conftest.py` points `TEMPS_HOME` to a temp directory; keep it. Resolve paths through the functions in `config.py` at call time, never at import time.
- To try changes against real data, copy `res/` into a temp directory and run with `TEMPS_HOME=<that directory>`.
- Keep the database schema (`config.TABLE_SCHEMA`) and the stored `event_type` values (`timesheet.EventType`) unchanged. A schema change needs an explicit, non-destructive migration.
- `user_config.json` may contain keys temps does not use (e.g. `retirement_date`); they must survive saving. The optional `accent_color` key is only written once the user picked a color. `expected_daily_total_minutes` is derived but still written for compatibility with v1.0.
- `backup.py` copies both files to `res/backups/<date>/` on startup. Its rotation must only ever delete directories named `YYYY-MM-DD` inside `res/backups/`.
- Do not upgrade `duckdb` casually: a newer version may write a storage format older versions cannot read.

## Constraints that are easy to break
- **Python 3.12 is the minimum.** CI is not set up; check locally.
- **Errors are exceptions, not exits.** Modules raise their own error types (`DatabaseError`, `ConfigError`, `ExportError`); only `cli.py` prints them and turns them into exit codes (0 ok, 1 error, 2 not a terminal, 130 Ctrl+C). New error types must be added to `cli.ERRORS`. Unexpected exceptions are written to `logs/`.
- **Esc / Ctrl+Z go back to the menu**: `prompts.ask` raises `GoBack`, which `cli.run_menu` catches. Only the main menu and the first-launch config prompts are mandatory.
- Validators passed to InquirerPy must return a bool and never raise.
- `temps in` / `out` / `status` must never prompt and must work without a terminal (shell prompts, menu bar tools).
- A work entry without `clock_out` is "open" (clocked in). Open entries are excluded from balances and time totals; code summing entries must handle `actual_total_minutes` / `day_balance_minutes` being `None`.
- The accent color is runtime state (`tui.set_accent`). Read `tui.ACCENT` at call time (and use `prompts.style()`), never copy it into module-level constants.
- Use `cli.now()` / `cli.today()` instead of `datetime.now()` in workflows so tests can control the time.
- Expected minutes are stored per entry. Editing an entry uses the entry's `expected_total_minutes_work_default` and break, not the current config.
- `uv run main.py` is used by existing shell aliases; keep `main.py` as a thin wrapper around `temps.cli.main`.

## Conventions
- Work on a branch and open a pull request; do not commit directly to `main`. Keep commits small and self-contained (tests pass at each commit).
- User-facing changes: add a changelog entry in `README.md` and bump `version` in `pyproject.toml` (the single source of the version number).
- Docstrings follow the existing style (summary, `Args:`, `Returns:` sections).
- `out/` contains the user's exports. Never delete it.
