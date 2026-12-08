# Tasks

## Phase 1: Setup and data
- [x] 1.1 Folder structure, requirements.txt, .env.example, .gitignore.
- [ ] 1.2 docker-compose.yml for PostgreSQL (file created; Docker not installed in local environment).
- [x] 1.3 Data generator, products and stores.
- [x] 1.4 Data generator, sales, inventory and targets.
- [x] 1.5 Inject bad rows and print counts.

## Phase 2: Database and pipeline
- [ ] 2.1 sql/schema.sql with constraints, indexes and view (file created; awaits PostgreSQL instance).
- [x] 2.2 Ingest and standardise.
- [x] 2.3 Validation rules and their tests.
- [ ] 2.4 Load, quarantine and run log (implemented; integration test awaits PostgreSQL instance).
- [ ] 2.5 Conflict and critical failure handling, with tests (unit-tested; DB rollback test awaits PostgreSQL instance).

## Phase 3: Pages (working, plain)
- [x] 3.1 App skeleton, base layout, /health, error handlers.
- [x] 3.2 Overview queries, page and metric tests.
- [x] 3.3 Shared filters kept in the URL.
- [x] 3.4 Inventory page with sort, search, pagination and CSV export.
- [x] 3.5 Regions page.
- [x] 3.6 Upload page: check, load with key, sample file with errors.
- [x] 3.7 Data quality page.

## Phase 4: Design pass
- [x] 4.1 Apply tokens and type scale from Design.md.
- [x] 4.2 Loading, empty and error states.
- [x] 4.3 Mobile layout at 360 and 768 px.
- [x] 4.4 Keyboard, focus, chart text alternatives, dark mode check.

## Phase 5: Go live
- [ ] 5.1 Dockerfile (created; Docker build awaits Docker daemon).
- [ ] 5.2 Neon database, schema applied, sample data loaded from your machine.
- [x] 5.3 GitHub Actions workflow created (`.github/workflows/test.yml`).
- [ ] 5.4 Render service with environment variables, deploying after tests pass.

## Phase 6: Document
- [x] 6.1 README: architecture diagram, metric definitions, setup steps, synthetic data note.
- [x] 6.2 Two-minute demo script (`docs/demo-script.md`; screenshots to be added after live run).

## Phase 7: Power BI (needs Windows for Power BI Desktop)
- [ ] 7.1 Connect to the database and build the star schema with one-to-many relationships.
- [ ] 7.2 Measures (not calculated columns), using `v_latest_inventory` for stock (DAX documented in `powerbi/README.md`).
- [ ] 7.3 Pages: Executive Overview, Inventory Health, Regional Performance.
- [ ] 7.4 Totals match the web app.
