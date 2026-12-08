# Architecture

## Data flow

```
CSV files -> ingest -> validate -> load -> PostgreSQL -> SQL queries -> FastAPI -> Jinja2 + HTMX pages
                          |
                          +-> data_quality_issues (rejected rows + reasons)
```

## Tech stack

| Layer | Choice |
|---|---|
| Language | Python 3.12 |
| Web | FastAPI + Jinja2 server-rendered templates |
| Interactivity | HTMX, small amounts of vanilla JavaScript |
| Charts | Chart.js |
| Styling | Plain CSS with custom properties. No Tailwind, React or Node build |
| Pipeline | pandas, hand-written validation functions |
| Database access | SQLAlchemy 2 + psycopg 3 |
| Database | PostgreSQL (Docker Compose locally, Neon free plan live) |
| Tests and CI | pytest, GitHub Actions |
| Hosting | Render free web service, built from the Dockerfile |

## Folder structure

```
sales-inventory-command-centre/
  PRD.md  Architecture.md  Rules.md  Design.md  Task.md  Memory.md  README.md
  app/
    main.py        app setup, error handlers, /health
    config.py      environment variables and thresholds
    db.py          engine and connection handling
    routes/        one module per page
    queries/       SQL, one module per page
    templates/     base layout, pages, partials, macros
    static/        tokens.css, app.css, charts.js
    pipeline/      ingest.py  validate.py  load.py  run.py
  scripts/generate_data.py
  sql/schema.sql
  data/sample/
  tests/
  powerbi/
  docs/
  Dockerfile  docker-compose.yml  requirements.txt  .env.example
  .github/workflows/test.yml
```
