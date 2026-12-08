# Two-Minute Demo Script

1. **Overview (`/`) — 30 seconds**
   - Point out the headline strip: Total sales (with latest complete month-on-month comparison), Gross margin, Stock on hand (always from the latest snapshot, never summed across dates), and Low-stock items.
   - Show the date/region/store/category filter bar updating the URL and swapping the content via HTMX.
   - Open "Show data" under a chart to demonstrate keyboard/screen-reader accessibility.

2. **Inventory Health (`/inventory`) — 30 seconds**
   - Show the **Low & risk** tab highlighting Out of stock, Stockout risk (< 7 days cover including in-transit), and Low stock items.
   - Search by city or product name, sort by stock cover, and click **Export CSV** (note formula-injection escaping).
   - Switch to **Overstock** to show slow-moving stock (> 60 days cover or no recent sales).

3. **Regions (`/regions`) — 25 seconds**
   - Compare actual regional revenue against monthly targets (`sales_target`), and inspect Top 5 / Bottom 5 stores and category margins.

4. **Upload & Data Quality (`/upload` -> `/quality`) — 35 seconds**
   - Click **Download sample with errors (20 rows)** (17 valid, 3 bad = 15%, under the 20% critical failure threshold).
   - Click **Check file** (no upload key needed) to preview validation errors without writing to PostgreSQL.
   - Enter the upload key and click **Load into database**, then follow **View Data quality log** to inspect the quarantined rows and rule codes (`UNKNOWN_STORE`, `FUTURE_DATE`, `REVENUE_MISMATCH`).
