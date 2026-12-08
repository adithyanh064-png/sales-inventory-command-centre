# Memory

## Current state

- Phase: Core application, pipeline, UI, and tests implemented locally; PostgreSQL/Docker/Neon/Render deployment pending external services.
- Next task: Start PostgreSQL (via Docker Compose or Neon), run `python -m app.pipeline.run data/sample --apply-schema`, and execute full PostgreSQL `pytest` suite.
- Live URL: none yet

## Installed versions

- Python 3.12.10
- fastapi==0.115.12
- jinja2==3.1.6
- uvicorn[standard]==0.34.0
- python-multipart==0.0.20
- sqlalchemy==2.0.40
- psycopg[binary]==3.2.6
- pandas==2.2.3
- python-dotenv==1.1.0
- pytest==8.3.5
- httpx==0.28.1
- CDN: htmx.org@2.0.4, chart.js@4.4.7
