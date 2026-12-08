# Sales & Inventory Command Centre

An operational analytics and CSV quality quarantine web application for **Deccan Beverages Ops**, a fictional Indian beverage distributor. Uploaded sales, inventory, and target CSV files are validated row-by-row, trusted rows are stored in PostgreSQL, rejected rows are quarantined with reasons, and managers track revenue, gross margin, stock health, and regional targets.

> **Synthetic data notice:** All products, stores, transactions, inventory snapshots, and targets in this project are 100% synthetic. No real company names, brands, or customer records are used.

## Architecture

```
CSV files -> ingest -> validate -> load -> PostgreSQL -> SQL queries -> FastAPI -> Jinja2 + HTMX pages
                          |
                          +-> data_quality_issues (rejected rows + reasons)
```

| Layer | Choice |
|---|---|
| Language | Python 3.12 |
| Web | FastAPI + Jinja2 server-rendered templates |
| Interactivity | HTMX 2.0.4, vanilla JavaScript |
| Charts | Chart.js 4.4.7 |
| Styling | Plain CSS with design tokens (`prefers-color-scheme` light/dark) |
| Pipeline | pandas + hand-written validation rules |
| Database | PostgreSQL (Docker Compose locally, Neon in production) |
| DB driver | SQLAlchemy 2 + psycopg 3 |
| Tests & CI | pytest + GitHub Actions |

## Metric definitions

| Metric | Definition |
|---|---|
| **Today** | Latest `sale_date` in `fact_sales` (used as the anchor for dashboard metrics so demo data never goes stale). |
| **Total sales** | `SUM(revenue)` across filtered sales transactions. |
| **Gross margin** | `SUM(revenue - (quantity * unit_cost))`, displayed as INR amount and percentage of total sales. |
| **Month-on-month growth** | Latest complete calendar month compared against the calendar month immediately before it. |
| **Stock on hand** | Latest snapshot per `(store_id, product_id)` from `v_latest_inventory`. Never summed across dates. |
| **Low stock** | Latest `stock_on_hand < reorder_point`. |
| **Average daily units** | Units sold in the 28 days ending on Today, divided by 28. |
| **Stock cover (days)** | `stock_on_hand / average_daily_units` (`No recent sales` if zero). |
| **Stockout risk** | `(stock_on_hand + stock_in_transit) / average_daily_units < 7` days (not applied when there are no recent sales). |
| **Overstock** | Stock cover above 60 days, or stock on hand with no recent sales. |
| **Sales vs target** | Actual sales divided by monthly regional target (`sales_target`). |

## Local setup

1. **Clone and create a Python 3.12 virtual environment**
   ```bash
   python -m venv .venv
   # Windows PowerShell:
   .\.venv\Scripts\Activate.ps1
   # macOS / Linux:
   source .venv/bin/activate

   pip install -r requirements.txt
   ```

2. **Configure environment variables**
   ```bash
   cp .env.example .env
   ```
   Edit `.env` with your PostgreSQL `DATABASE_URL` and an `UPLOAD_KEY`.

3. **Start PostgreSQL (Docker Compose) and apply schema**
   ```bash
   docker compose up -d
   ```
   `docker-compose.yml` automatically applies `sql/schema.sql` on first boot. For an existing database (such as Neon), pass `--apply-schema` when running the pipeline below.

4. **Generate deterministic sample data and load into PostgreSQL**
   ```bash
   python scripts/generate_data.py --output data/sample
   python -m app.pipeline.run data/sample --apply-schema
   ```

5. **Run the web app**
   ```bash
   uvicorn app.main:app --reload
   ```
   Open `http://localhost:8000`.

6. **Run tests**
   ```bash
   pytest -v
   ```
   When `DATABASE_URL` points to a running PostgreSQL instance, PostgreSQL integration tests (schema, pipeline loading, rerun idempotency, conflict quarantine, critical failure rollback, and metric queries) execute alongside the unit tests.

## Deploy to Render with Neon PostgreSQL

1. Create a Neon PostgreSQL database and copy its connection string.
2. Push this project to a GitHub repository.
3. In Render, create a new Blueprint from the repository. Render reads `render.yaml`.
4. Enter the Neon connection string when Render requests `DATABASE_URL`.

The hosted start script applies `sql/schema.sql`, generates the deterministic
synthetic sample dataset when needed, loads it if any core table is empty, and
starts FastAPI on Render's `PORT`.
Set `BOOTSTRAP_SAMPLE_DATA=false` after the first successful deployment if you
do not want missing tables to be repopulated with sample data.
