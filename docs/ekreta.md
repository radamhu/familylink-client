# eKRÉTA homework scraping (optional)

An `ekreta-scraper` sidecar (see `docker-compose.yml`) can log into the Hungarian eKRÉTA school system on a cron schedule and post each kid's homework to the dashboard.

The standalone scraper lives in [`src/ekreta-scraper/`](../src/ekreta-scraper/).
Compose uses that directory as its build context; the service name remains `ekreta-scraper`.
Its Dockerfile and entrypoint use paths relative to that context.

| Variable                 | Description                                                                                                                                      |
| ------------------------ | ------------------------------------------------------------------------------------------------------------------------------------------------ |
| `EKRETA_INGEST_TOKEN`  | Shared secret sent as`X-Api-Key` by the scraper — must be set to the **same value** on both the `web` and `ekreta-scraper` services |
| `EKRETA_CRON_SCHEDULE` | Cron expression for scrape runs (default`0 6 * * 1-5` — weekday mornings)                                                                     |

This feature is entirely optional: if `EKRETA_INGEST_TOKEN` is left unset, the internal ingest endpoints reject every request with `401` and the dashboard simply shows no homework.

There is no admin UI yet for enabling a kid's scraping — add a row directly to the `ekreta_credentials` table:

```sql
INSERT INTO ekreta_credentials (child_id, username, password, institution_code)
VALUES ('<google-family-link-child-id>', '<ekreta-username>', '<ekreta-password>', '<institution-code>');
```

`child_id` must match the same Google Family Link member id used elsewhere in the dashboard (the same id shown against that child's other data). Look up the institution code at https://intezmenykereso.e-kreta.hu/.

## Development and testing

The scraper has separate dependencies from the web application. From the repository root,
create a dedicated environment and run its tests:

```bash
python3 -m venv src/ekreta-scraper/.venv
src/ekreta-scraper/.venv/bin/python -m pip install -r src/ekreta-scraper/requirements-dev.txt
src/ekreta-scraper/.venv/bin/python -m pytest -c src/ekreta-scraper/pytest.ini src/ekreta-scraper/tests/
```

With that environment activated, `make test-scraper` runs the same suite.
The main application's tests remain separate (`make test`).

Build the scraper image from the repository root with:

```bash
docker compose build ekreta-scraper
```

For a standalone Docker build or a separately configured Coolify service, use
`src/ekreta-scraper` as the build context and its `Dockerfile`:

```bash
docker build -t ekreta-scraper src/ekreta-scraper
```

## Weekly homework table

The expanded child card shows homework as a weekly table (Mon–Fri plus one Weekend column).
Each item sits in the column of the day the scraper first saw it (`registered_on`); items due
in a later week are also copied into the Weekend column with their deadline. Today's column is
highlighted and items whose deadline has passed are dimmed. Rows are kept until Monday of the
current week, so earlier days stay visible. A new week's table appears once the scraper first
sees homework in that week; until then (Fri–Sun, Monday before the scrape) the old week stays.
