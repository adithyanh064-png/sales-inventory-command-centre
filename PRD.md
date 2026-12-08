# PRD: Sales & Inventory Command Centre

## What we are building

A small analytics web app for a fictional beverage distributor. A retail operations manager uploads sales and inventory CSV files. The app checks them, stores the trusted rows, keeps the rejected rows with reasons, and shows sales, stock health and regional performance.

This is a student portfolio project for data and analytics internships.

## The problem

- Daily files arrive with duplicates, missing prices, wrong IDs and bad dates.
- Bad rows silently distort totals.
- The manager needs to know which products will run out and which regions are behind target.

## Users

| User | Needs |
|---|---|
| Operations manager | See what changed and what needs attention today |
| Inventory planner | Find low-stock and stockout-risk items, export the list |
| Regional lead | Compare sales with target, find weak stores |
| Recruiter or interviewer | Open a public link and understand it in two minutes |

## Constraints

1. Free to build and host. No paid APIs, paid tiers, trials or credit card.
2. Easy to moderate difficulty. Every file must be explainable in an interview.
3. Live on a public URL.
4. All data is synthetic, stated in the footer and README.
5. No real company names, logos or brands.

## Features

### 1. Overview page
Total sales with month-on-month growth, gross margin, stock on hand, low-stock count, monthly trend, sales by region, top five products.

### 2. Inventory page
- Main element: low-stock and stockout-risk table (sortable, searchable, paginated, CSV export).
- Then stock by region and category, and overstocked slow movers.

### 3. Regions page
Sales vs target, top and bottom stores, category performance, monthly trend.

### 4. Upload page
- Choose a file type (products, stores, sales, inventory, targets) and a CSV file.
- **Check file**: open to anyone, validates and writes nothing.
- **Load into database**: needs the upload key.
- CSV only, 5 MB limit. This is for daily files. The full year of sample data is loaded from the command line.
- A downloadable sample with errors: 20 sales rows, 3 of them bad, so it stays under the 20% failure limit.

### 5. Data quality page
Run history and rejected rows with reasons, filterable by run and rule.

### Filters
Date range, region, store and category are kept in the URL. The date range applies to sales figures only. Stock figures always use the latest snapshot.

## Metric definitions

Show these in the app and the README.

| Metric | Definition |
|---|---|
| Today | Latest sale_date in the database (for dashboard metrics only) |
| Total sales | Sum of revenue |
| Gross margin | Revenue minus (quantity x unit_cost), as amount and percent |
| Month-on-month growth | Latest complete month against the month before |
| Stock on hand | Latest snapshot per store and product. Never summed across dates |
| Low stock | Latest stock_on_hand below reorder_point |
| Average daily units | Units sold in the 28 days ending today, divided by 28 |
| Stock cover (days) | stock_on_hand / average daily units. "No recent sales" if zero |
| Stockout risk | (stock_on_hand + stock_in_transit) / average daily units is under 7 days. Not applied when there are no recent sales |
| Overstock | Stock cover above 60 days, or stock on hand with no recent sales |
| Sales vs target | Actual divided by target, per region and month |

## Out of scope

Login and user accounts, payments, real-time data, forecasting, notifications, editing records in the app.

## Done means

- A public URL works on desktop and phone.
- Loading the same file twice creates no duplicate rows.
- Every injected bad row appears on the Data quality page with a reason.
- Tests pass in GitHub Actions.
- The README lets someone run it locally from a fresh clone.
