# Power BI Companion Guide (Phase 7)

This folder documents how to build the companion Power BI Desktop report against the same PostgreSQL database so all totals match the web app.

## 1. Star Schema Relationships (One-to-Many)

Import these tables/views from PostgreSQL:
- Dimensions: `dim_date`, `dim_product`, `dim_store`
- Facts / Views: `fact_sales`, `v_latest_inventory`, `sales_target`

Relationships (single-direction, one-to-many):
- `dim_date[date_key]` (1) -> `fact_sales[sale_date]` (*)
- `dim_store[store_id]` (1) -> `fact_sales[store_id]` (*)
- `dim_product[product_id]` (1) -> `fact_sales[product_id]` (*)
- `dim_store[store_id]` (1) -> `v_latest_inventory[store_id]` (*)
- `dim_product[product_id]` (1) -> `v_latest_inventory[product_id]` (*)
- `dim_date[date_key]` (1) -> `sales_target[month]` (*)

## 2. Core DAX Measures (Do not use calculated columns for metrics)

```dax
Today Anchor = MAX(fact_sales[sale_date])

Total Sales = SUM(fact_sales[revenue])

Gross Margin =
SUMX(
    fact_sales,
    fact_sales[revenue] - (fact_sales[quantity] * RELATED(dim_product[unit_cost]))
)

Gross Margin % = DIVIDE([Gross Margin], [Total Sales], 0)

Stock On Hand = SUM(v_latest_inventory[stock_on_hand])

Low Stock Pairs =
COUNTROWS(
    FILTER(
        v_latest_inventory,
        v_latest_inventory[stock_on_hand] < RELATED(dim_product[reorder_point])
    )
)

Avg Daily Units 28D =
VAR AnchorDate = [Today Anchor]
VAR Units28 =
    CALCULATE(
        SUM(fact_sales[quantity]),
        DATESBETWEEN(dim_date[date_key], AnchorDate - 27, AnchorDate)
    )
RETURN
DIVIDE(Units28, 28, 0)

Target Sales = SUM(sales_target[target_sales])

Target Attainment % = DIVIDE([Total Sales], [Target Sales], BLANK())
```

## 3. Recommended Report Pages

1. **Executive Overview**: Total Sales, Gross Margin, MoM Growth, Stock On Hand, Low Stock Pairs, Monthly Trend vs Target.
2. **Inventory Health**: Low-stock and Stockout-risk matrix using `v_latest_inventory`, Stock by Region & Category.
3. **Regional Performance**: Sales vs Target by Region, Top/Bottom Stores, Category Performance.
