-- Sales & Inventory Command Centre - PostgreSQL Schema
-- All tables have primary keys, foreign keys, and check constraints.

CREATE TABLE IF NOT EXISTS dim_date (
    date_key DATE PRIMARY KEY,
    year INTEGER NOT NULL,
    month INTEGER NOT NULL CHECK (month BETWEEN 1 AND 12),
    month_name VARCHAR(20) NOT NULL,
    year_month CHAR(7) NOT NULL,
    quarter INTEGER NOT NULL CHECK (quarter BETWEEN 1 AND 4),
    day_of_week INTEGER NOT NULL CHECK (day_of_week BETWEEN 1 AND 7),
    is_weekend BOOLEAN NOT NULL
);

CREATE TABLE IF NOT EXISTS dim_product (
    product_id VARCHAR(32) PRIMARY KEY,
    product_name VARCHAR(200) NOT NULL,
    category VARCHAR(80) NOT NULL,
    unit_cost NUMERIC(12, 2) NOT NULL CHECK (unit_cost > 0),
    list_price NUMERIC(12, 2) NOT NULL CHECK (list_price > 0),
    reorder_point INTEGER NOT NULL CHECK (reorder_point >= 0)
);

CREATE TABLE IF NOT EXISTS dim_store (
    store_id VARCHAR(32) PRIMARY KEY,
    store_name VARCHAR(200) NOT NULL,
    city VARCHAR(100) NOT NULL,
    state VARCHAR(100) NOT NULL,
    region VARCHAR(40) NOT NULL CHECK (region IN ('North', 'South', 'East', 'West'))
);

CREATE TABLE IF NOT EXISTS fact_sales (
    transaction_id VARCHAR(64) PRIMARY KEY,
    sale_date DATE NOT NULL REFERENCES dim_date(date_key),
    store_id VARCHAR(32) NOT NULL REFERENCES dim_store(store_id),
    product_id VARCHAR(32) NOT NULL REFERENCES dim_product(product_id),
    quantity INTEGER NOT NULL CHECK (quantity > 0),
    unit_price NUMERIC(12, 2) NOT NULL CHECK (unit_price > 0),
    revenue NUMERIC(14, 2) NOT NULL CHECK (revenue > 0)
);

CREATE INDEX IF NOT EXISTS idx_fact_sales_sale_date ON fact_sales (sale_date);
CREATE INDEX IF NOT EXISTS idx_fact_sales_product_id ON fact_sales (product_id);
CREATE INDEX IF NOT EXISTS idx_fact_sales_store_id ON fact_sales (store_id);

CREATE TABLE IF NOT EXISTS fact_inventory_snapshot (
    snapshot_id BIGSERIAL PRIMARY KEY,
    snapshot_date DATE NOT NULL REFERENCES dim_date(date_key),
    store_id VARCHAR(32) NOT NULL REFERENCES dim_store(store_id),
    product_id VARCHAR(32) NOT NULL REFERENCES dim_product(product_id),
    stock_on_hand INTEGER NOT NULL CHECK (stock_on_hand >= 0),
    stock_in_transit INTEGER NOT NULL CHECK (stock_in_transit >= 0),
    CONSTRAINT uq_inventory_snapshot UNIQUE (snapshot_date, store_id, product_id)
);

CREATE INDEX IF NOT EXISTS idx_fact_inventory_date ON fact_inventory_snapshot (snapshot_date);
CREATE INDEX IF NOT EXISTS idx_fact_inventory_store_id ON fact_inventory_snapshot (store_id);
CREATE INDEX IF NOT EXISTS idx_fact_inventory_product_id ON fact_inventory_snapshot (product_id);

CREATE TABLE IF NOT EXISTS sales_target (
    target_id BIGSERIAL PRIMARY KEY,
    month DATE NOT NULL CHECK (EXTRACT(DAY FROM month) = 1),
    region VARCHAR(40) NOT NULL CHECK (region IN ('North', 'South', 'East', 'West')),
    target_sales NUMERIC(14, 2) NOT NULL CHECK (target_sales > 0),
    CONSTRAINT uq_sales_target_month_region UNIQUE (month, region)
);

CREATE INDEX IF NOT EXISTS idx_sales_target_month ON sales_target (month);

CREATE TABLE IF NOT EXISTS pipeline_run_log (
    run_id UUID PRIMARY KEY,
    started_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    finished_at TIMESTAMPTZ,
    source_label VARCHAR(200) NOT NULL,
    file_type VARCHAR(40) NOT NULL,
    status VARCHAR(32) NOT NULL CHECK (status IN ('SUCCESS', 'FAILED', 'CRITICAL_FAILURE')),
    rows_read INTEGER NOT NULL DEFAULT 0 CHECK (rows_read >= 0),
    rows_loaded INTEGER NOT NULL DEFAULT 0 CHECK (rows_loaded >= 0),
    rows_skipped INTEGER NOT NULL DEFAULT 0 CHECK (rows_skipped >= 0),
    rows_rejected INTEGER NOT NULL DEFAULT 0 CHECK (rows_rejected >= 0),
    runtime_ms INTEGER NOT NULL DEFAULT 0 CHECK (runtime_ms >= 0),
    error_message TEXT
);

CREATE INDEX IF NOT EXISTS idx_pipeline_run_log_started ON pipeline_run_log (started_at DESC);

CREATE TABLE IF NOT EXISTS data_quality_issues (
    issue_id BIGSERIAL PRIMARY KEY,
    run_id UUID NOT NULL REFERENCES pipeline_run_log(run_id) ON DELETE CASCADE,
    file_name VARCHAR(120) NOT NULL,
    row_number INTEGER NOT NULL CHECK (row_number >= 1),
    raw_row JSONB NOT NULL,
    rule_code VARCHAR(40) NOT NULL,
    reason TEXT NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_dq_issues_run_id ON data_quality_issues (run_id);
CREATE INDEX IF NOT EXISTS idx_dq_issues_rule_code ON data_quality_issues (rule_code);
CREATE INDEX IF NOT EXISTS idx_dq_issues_created_at ON data_quality_issues (created_at DESC);

CREATE OR REPLACE VIEW v_latest_inventory AS
SELECT DISTINCT ON (store_id, product_id)
    snapshot_date,
    store_id,
    product_id,
    stock_on_hand,
    stock_in_transit
FROM fact_inventory_snapshot
ORDER BY store_id, product_id, snapshot_date DESC;
