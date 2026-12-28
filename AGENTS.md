# Repository instructions

Edit this file; `CLAUDE.md` is a relative symlink to `AGENTS.md`.

## Tooling and checks

- Use `pip` and `python -m pytest`; do not switch this repo to `uv`.
- Run commands from the repository root with the appropriate environment activated.
- The root test suite does **not** collect scraper tests. Run both suites for changes affecting both applications.
- Scraper dependencies are separate; use its test environment as described in `docs/ekreta.md`.
- No CI test workflow runs on push; verify locally before committing or pushing.

```bash
python -m pytest                          # main application
python -m pytest -c src/ekreta-scraper/pytest.ini src/ekreta-scraper/tests/
ruff check src tests
ruff format --check src tests
mypy src/familylink src/familylink_server
```

## Deployment trap

The committed Traefik basic-auth label intentionally uses single `$` characters for
Coolify. Plain Docker Compose needs `$$` instead. Do not change the Coolify escaping
just to silence local Compose interpolation warnings.

## Graphify overrides

- When the graph exists, use `graphify query`, `path`, or `explain` **before** reading `GRAPH_REPORT.md`. Read the report only for broad architecture review or insufficient query results.
- Dirty `graphify-out/` files are expected after hooks/updates; they are not a reason to skip the graph. Skip only when investigating stale/incorrect graph output or when explicitly requested.
- Use `graphify-out/wiki/index.md` for broad navigation when present.
- After code changes, run `graphify update .` (AST-only, no LLM).
- For `/graphify`, follow the installed Graphify skill or instructions first.
