"""Deterministic synthetic data generator for Sales & Inventory Command Centre.

Generates products.csv, stores.csv, sales_transactions.csv (~90,000 rows),
inventory_snapshots.csv (weekly snapshots), targets.csv, and a 20-row
sample_sales_with_errors.csv (with 3 bad rows) into data/sample/.
"""

from __future__ import annotations

import argparse
import csv
import random
from collections import Counter
from datetime import date, timedelta
from pathlib import Path

SEED = 42
START_DATE = date(2025, 12, 1)
END_DATE = date(2026, 11, 30)

CATEGORIES: dict[str, list[str]] = {
    "Carbonated Soft Drinks": [
        "Nimbu Fizz Classic Lime Sparkle 300 ml",
        "Ginger Zest Botanical Cola 330 ml",
        "Kala Khatta Jamun Soda Craft Edition 250 ml",
        "Jeera Masala Refreshing Spiced Cooler 300 ml",
        "Kokum Tangy Coastal Spritzer 330 ml",
        "Tamarind Chilli Zing Craft Soda 250 ml",
        "Alphonso Mango Fizz Tropical Reserve 300 ml",
        "Blood Orange Sparkling Cane Tonic 330 ml",
        "Green Apple Crisp Club Soda 250 ml",
        "Zero Sugar Classic Cola Heritage Can 330 ml",
        "Cardamom & Mint Fizzy Sharbat 300 ml",
        "Darjeeling Peach Iced Soda Blend 330 ml",
    ],
    "Cold Brew & Iced Coffee": [
        "Deccan Craft Cold Brew Arabica & Roasted Chicory Zero Sugar 330 ml",
        "Coorg Estate Single Origin Black Cold Brew 250 ml",
        "Chikmagalur Dark Roast Oat Milk Latte Can 250 ml",
        "Nilgiri Espresso & Jaggery Iced Coffee 250 ml",
        "Salted Caramel Cold Brew Reserve Bottle 300 ml",
        "Cardamom Spiced Filter Kaapi Ready-to-Drink 250 ml",
        "Hazelnut Velvet Nitro Cold Brew 250 ml",
        "Unsweetened Monsoon Malabar Cold Brew 330 ml",
        "Mocha Cocoa Bean Iced Coffee 250 ml",
        "Vanilla Bean Slow-Steeped Cold Coffee 300 ml",
        "Double Shot Bold Espresso Tonic 250 ml",
        "Cinnamon Almond Milk Cold Brew 250 ml",
    ],
    "Craft Fruit Juices": [
        "Ratnagiri Alphonso Mango Cold-Pressed Nectar 250 ml",
        "Himachal Crisp Orchard Apple Juice 300 ml",
        "Nagpur Valencia Orange Morning Press 300 ml",
        "Nashik Red Pomegranate Antioxidant Press 250 ml",
        "Coorg Wild Honey & Guava Pink Nectar 250 ml",
        "Muzaffarpur Lychee Harvest Nectar 250 ml",
        "Kutch Kesar Mango & Passionfruit Blend 300 ml",
        "Assam Pineapple & Mint Cold-Pressed Juice 300 ml",
        "Saharanpur Jamun & Black Salt Wellness Juice 250 ml",
        "Malabar Tender Coconut & Watermelon Cooler 330 ml",
        "Mixed Berry & Hibiscus Cold-Pressed Elixir 250 ml",
        "Sweet Lime Mosambi Fresh Harvest Press 300 ml",
    ],
    "Electrolyte & Sports Hydration": [
        "ActivePeak Lemon Lime Isotonic Hydration 500 ml",
        "ActivePeak Orange Citrus Electrolyte Recovery 500 ml",
        "Coastal Tender Coconut Mineral Hydrator 330 ml",
        "Himalayan Pink Salt & Berry Endurance Drink 500 ml",
        "Zero Calorie Watermelon BCAA Hydration 500 ml",
        "Mango Passion Electrolyte Replenisher 500 ml",
        "Green Apple Zinc & Vitamin C Sports Drink 500 ml",
        "Cranberry Tart Recovery Hydration Formula 500 ml",
        "Ginger Lemon Marathon Hydration 500 ml",
        "Blueberry Mint Low-Sodium Electrolyte 500 ml",
        "Guava Chilli Post-Workout Hydrator 500 ml",
        "Unflavoured Pure Mineral Hydration Water 500 ml",
    ],
    "Sparkling Botanical Waters": [
        "Himalayan Spring Sparkling Mineral Water 330 ml",
        "Tulsi & Lemon Verbena Infused Sparkling Water 330 ml",
        "Kashmiri Rose & Lychee Botanical Seltzer 330 ml",
        "Cucumber Mint Zero-Calorie Sparkling Infusion 330 ml",
        "Vetiver Khus & Lime Artisanal Sparkling Water 330 ml",
        "Elderflower & White Tea Botanical Fizz 330 ml",
        "Grapefruit & Rosemary Craft Seltzer 330 ml",
        "Lemongrass & Ginger Sparkling Botanical 330 ml",
        "Hibiscus & Cranberry Zero-Sugar Seltzer 330 ml",
        "Yuzu Citrus & Basil Sparkling Water 330 ml",
        "Saffron & Almond Blossom Light Seltzer 330 ml",
        "Pure Still Mineral Spring Reserve 500 ml",
    ],
}

STORES_DATA: list[tuple[str, str, str, str, str]] = [
    # North (5)
    ("STR-01", "New Delhi Connaught Place Outer Circle Hub", "New Delhi", "Delhi", "North"),
    ("STR-02", "Gurugram CyberHub Beverage Emporium", "Gurugram", "Haryana", "North"),
    ("STR-03", "Noida Sector 18 Express Mart", "Noida", "Uttar Pradesh", "North"),
    ("STR-04", "Jaipur MI Road Heritage Store", "Jaipur", "Rajasthan", "North"),
    ("STR-05", "Chandigarh Sector 17 Plaza Depot", "Chandigarh", "Chandigarh", "North"),
    # South (5)
    ("STR-06", "Bengaluru Indiranagar 100 Feet Road Flagship Outlet", "Bengaluru", "Karnataka", "South"),
    ("STR-07", "Bengaluru Koramangala 4th Block Corner", "Bengaluru", "Karnataka", "South"),
    ("STR-08", "Hyderabad Jubilee Hills Road 36 Hub", "Hyderabad", "Telangana", "South"),
    ("STR-09", "Chennai T Nagar Pondy Bazaar Store", "Chennai", "Tamil Nadu", "South"),
    ("STR-10", "Kochi MG Road Coastal Beverage Centre", "Kochi", "Kerala", "South"),
    # East (5)
    ("STR-11", "Kolkata Park Street Heritage Corner Store", "Kolkata", "West Bengal", "East"),
    ("STR-12", "Kolkata Salt Lake Sector V Tech Mart", "Kolkata", "West Bengal", "East"),
    ("STR-13", "Bhubaneswar Saheed Nagar Central Outlet", "Bhubaneswar", "Odisha", "East"),
    ("STR-14", "Patna Boring Road Market Hub", "Patna", "Bihar", "East"),
    ("STR-15", "Guwahati GS Road Gateway Store", "Guwahati", "Assam", "East"),
    # West (5)
    ("STR-16", "Mumbai Lower Parel High Street Beverage Depot", "Mumbai", "Maharashtra", "West"),
    ("STR-17", "Mumbai Bandra Linking Road Express", "Mumbai", "Maharashtra", "West"),
    ("STR-18", "Pune Koregaon Park Lane 7 Store", "Pune", "Maharashtra", "West"),
    ("STR-19", "Ahmedabad CG Road Navrangpura Hub", "Ahmedabad", "Gujarat", "West"),
    ("STR-20", "Surat Vesu VIP Road Outlet", "Surat", "Gujarat", "West"),
]

MONTH_MULTIPLIER: dict[int, float] = {
    12: 0.95,  # Dec
    1: 0.85,   # Jan
    2: 0.90,   # Feb
    3: 1.15,   # Mar (summer starts)
    4: 1.32,   # Apr (peak summer)
    5: 1.40,   # May (peak summer)
    6: 1.24,   # Jun
    7: 0.96,   # Jul (monsoon)
    8: 0.94,   # Aug
    9: 1.02,   # Sep
    10: 1.25,  # Oct (festive)
    11: 1.22,  # Nov (festive)
}

REGION_VOLUME_WEIGHT: dict[str, float] = {
    "West": 1.18,
    "South": 1.15,
    "North": 1.05,
    "East": 0.78,
}


def build_products(rng: random.Random) -> list[dict[str, object]]:
    """Build 60 deterministic beverage products across 5 categories."""
    products: list[dict[str, object]] = []
    idx = 1
    for category, names in CATEGORIES.items():
        base_cost_range = {
            "Carbonated Soft Drinks": (18, 32),
            "Cold Brew & Iced Coffee": (42, 78),
            "Craft Fruit Juices": (35, 65),
            "Electrolyte & Sports Hydration": (28, 52),
            "Sparkling Botanical Waters": (30, 58),
        }[category]

        for pos, name in enumerate(names):
            product_id = f"PRD-{idx:03d}"
            unit_cost = round(rng.uniform(*base_cost_range), 2)
            margin_factor = rng.uniform(1.42, 1.85)
            list_price = round(unit_cost * margin_factor, 2)

            # Assign velocity tier: fast, medium, slow, dormant (for overstock/no-recent-sales)
            if pos in (0, 1, 2):
                velocity = "fast"
                reorder_point = rng.randint(60, 110)
            elif pos in (10,):
                velocity = "slow"
                reorder_point = rng.randint(15, 25)
            elif pos == 11 and idx in (12, 24, 36, 48, 60):
                velocity = "dormant"  # Zero sales in last 28+ days -> tests "No recent sales" overstock
                reorder_point = 15
            else:
                velocity = "medium"
                reorder_point = rng.randint(30, 60)

            products.append(
                {
                    "product_id": product_id,
                    "product_name": name,
                    "category": category,
                    "unit_cost": unit_cost,
                    "list_price": list_price,
                    "reorder_point": reorder_point,
                    "_velocity": velocity,
                }
            )
            idx += 1
    return products


def build_stores() -> list[dict[str, str]]:
    """Return the 20 deterministic stores across 4 regions."""
    return [
        {
            "store_id": sid,
            "store_name": name,
            "city": city,
            "state": state,
            "region": region,
        }
        for sid, name, city, state, region in STORES_DATA
    ]


def generate_dataset(output_dir: Path) -> dict[str, object]:
    """Generate all 5 CSV files + sample_sales_with_errors.csv deterministically."""
    rng = random.Random(SEED)
    output_dir.mkdir(parents=True, exist_ok=True)

    products = build_products(rng)
    stores = build_stores()

    # Track per-(store, product) stock levels across the year
    stock: dict[tuple[str, str], int] = {}
    in_transit: dict[tuple[str, str], list[tuple[date, int]]] = {}

    for st in stores:
        for pr in products:
            key = (st["store_id"], str(pr["product_id"]))
            vel = pr["_velocity"]
            if vel == "fast":
                stock[key] = rng.randint(140, 240)
            elif vel == "medium":
                stock[key] = rng.randint(80, 160)
            elif vel == "slow":
                stock[key] = rng.randint(120, 220)  # Intentionally heavy for overstock
            else:  # dormant
                stock[key] = rng.randint(90, 160)
            in_transit[key] = []

    # Weekly snapshot dates ending cleanly on END_DATE (2026-11-30)
    snapshot_dates: set[date] = set()
    d = END_DATE
    while d >= START_DATE:
        snapshot_dates.add(d)
        d -= timedelta(days=7)

    sales_rows: list[dict[str, object]] = []
    inventory_rows: list[dict[str, object]] = []
    monthly_region_revenue: dict[tuple[str, str], float] = Counter()

    # Pre-assign product weights for realistic demand distribution
    product_weights: list[float] = []
    for pr in products:
        vel = pr["_velocity"]
        if vel == "fast":
            product_weights.append(4.2)
        elif vel == "medium":
            product_weights.append(1.6)
        elif vel == "slow":
            product_weights.append(0.30)
        else:
            product_weights.append(0.25)

    store_weights = [REGION_VOLUME_WEIGHT[s["region"]] for s in stores]

    # Pick a few store-product pairs to experience intentional stockout/low-stock at year end
    low_stock_targets = {
        ("STR-01", "PRD-001"),
        ("STR-06", "PRD-002"),
        ("STR-16", "PRD-013"),
        ("STR-11", "PRD-025"),
        ("STR-08", "PRD-037"),
        ("STR-02", "PRD-014"),
        ("STR-17", "PRD-026"),
        ("STR-09", "PRD-038"),
    }

    txn_counter = 1
    current_date = START_DATE
    total_days = (END_DATE - START_DATE).days + 1
    # Target ~90,000 valid sales rows across 365 days -> avg ~246.6 txns/day
    while current_date <= END_DATE:
        # Process arriving restocks first
        for key, shipments in in_transit.items():
            arrived = [qty for arr_date, qty in shipments if arr_date <= current_date]
            if arrived:
                stock[key] += sum(arrived)
                in_transit[key] = [(arr_date, qty) for arr_date, qty in shipments if arr_date > current_date]

        month_mult = MONTH_MULTIPLIER[current_date.month]
        weekend_mult = 1.18 if current_date.isoweekday() >= 6 else 1.0
        daily_txns = int(round(227 * month_mult * weekend_mult + rng.randint(-12, 12)))

        # Dormant products stop selling in the last 45 days so they trigger "No recent sales"
        in_dormant_quiet_window = (END_DATE - current_date).days <= 45

        for _ in range(daily_txns):
            st = rng.choices(stores, weights=store_weights, k=1)[0]
            pr = rng.choices(products, weights=product_weights, k=1)[0]
            if in_dormant_quiet_window and pr["_velocity"] == "dormant":
                pr = products[0]  # Shift demand to a fast product

            key = (st["store_id"], str(pr["product_id"]))
            avail = stock[key]
            if avail <= 0:
                # Reorder if nothing in transit and not an intentional end-of-year stockout pair
                if not in_transit[key] and not (
                    key in low_stock_targets and (END_DATE - current_date).days <= 21
                ):
                    lead_days = rng.randint(5, 10)
                    reorder_qty = int(pr["reorder_point"]) * 3 + rng.randint(40, 90)
                    in_transit[key].append((current_date + timedelta(days=lead_days), reorder_qty))
                continue

            max_qty = 6 if pr["_velocity"] == "fast" else 4
            qty = min(avail, rng.randint(1, max_qty))
            # Small promotional discount on ~15% of transactions
            base_price = float(pr["list_price"])
            if rng.random() < 0.15:
                unit_price = round(base_price * rng.uniform(0.92, 0.98), 2)
            else:
                unit_price = base_price

            revenue = round(qty * unit_price, 2)
            stock[key] -= qty

            # Trigger replenishment when below reorder point
            if stock[key] < int(pr["reorder_point"]) and not in_transit[key]:
                if not (key in low_stock_targets and (END_DATE - current_date).days <= 25):
                    lead_days = rng.randint(4, 9)
                    reorder_qty = int(pr["reorder_point"]) * 3 + rng.randint(30, 80)
                    in_transit[key].append((current_date + timedelta(days=lead_days), reorder_qty))

            sales_rows.append(
                {
                    "transaction_id": f"TXN-{txn_counter:06d}",
                    "sale_date": current_date.isoformat(),
                    "store_id": st["store_id"],
                    "product_id": pr["product_id"],
                    "quantity": qty,
                    "unit_price": f"{unit_price:.2f}",
                    "revenue": f"{revenue:.2f}",
                }
            )
            monthly_region_revenue[(current_date.strftime("%Y-%m"), st["region"])] += revenue
            txn_counter += 1

        # Record weekly inventory snapshot at end of snapshot day
        if current_date in snapshot_dates:
            for st in stores:
                for pr in products:
                    key = (st["store_id"], str(pr["product_id"]))
                    transit_qty = sum(q for _, q in in_transit[key])
                    inventory_rows.append(
                        {
                            "snapshot_date": current_date.isoformat(),
                            "store_id": st["store_id"],
                            "product_id": pr["product_id"],
                            "stock_on_hand": stock[key],
                            "stock_in_transit": transit_qty,
                        }
                    )

        current_date += timedelta(days=1)

    valid_sales_count = len(sales_rows)
    valid_inventory_count = len(inventory_rows)

    # Build realistic monthly regional targets (some slightly above actual, some beaten)
    target_rows: list[dict[str, object]] = []
    months_sorted = sorted({m for m, _ in monthly_region_revenue.keys()})
    for month_str in months_sorted:
        for region in ("North", "South", "East", "West"):
            actual = monthly_region_revenue[(month_str, region)]
            # East slightly harder to hit target, West/South frequently exceed
            bias = {"West": 0.94, "South": 0.97, "North": 1.01, "East": 1.07}[region]
            target_val = round(actual * bias * rng.uniform(0.96, 1.05), -2)
            target_rows.append(
                {
                    "month": month_str,
                    "region": region,
                    "target_sales": f"{max(target_val, 50000.0):.2f}",
                }
            )

    # Inject deterministic bad rows into sales_rows (keeping total rejection << 20%)
    sales_bad_counts: Counter[str] = Counter()
    bad_sales: list[dict[str, object]] = []

    def add_bad_sale(rule: str, row: dict[str, object]) -> None:
        bad_sales.append(row)
        sales_bad_counts[rule] += 1

    # 1. MISSING_VALUE (12 rows)
    for i in range(12):
        add_bad_sale(
            "MISSING_VALUE",
            {
                "transaction_id": f"TXN-BAD-MV-{i+1:03d}",
                "sale_date": "2026-11-15",
                "store_id": stores[i % len(stores)]["store_id"],
                "product_id": "" if i % 2 != 0 else products[i % len(products)]["product_id"],
                "quantity": 2,
                "unit_price": "" if i % 2 == 0 else "45.00",
                "revenue": "90.00",
            },
        )

    # 2. INVALID_NUMBER (12 rows)
    for i in range(12):
        qty = 0 if i % 2 == 0 else -3
        add_bad_sale(
            "INVALID_NUMBER",
            {
                "transaction_id": f"TXN-BAD-IN-{i+1:03d}",
                "sale_date": "2026-11-16",
                "store_id": stores[i % len(stores)]["store_id"],
                "product_id": products[i % len(products)]["product_id"],
                "quantity": qty,
                "unit_price": "50.00",
                "revenue": "100.00",
            },
        )

    # 3. UNKNOWN_STORE (10 rows)
    for i in range(10):
        add_bad_sale(
            "UNKNOWN_STORE",
            {
                "transaction_id": f"TXN-BAD-US-{i+1:03d}",
                "sale_date": "2026-11-17",
                "store_id": f"STR-9{i:02d}",
                "product_id": products[i]["product_id"],
                "quantity": 3,
                "unit_price": "40.00",
                "revenue": "120.00",
            },
        )

    # 4. UNKNOWN_PRODUCT (10 rows)
    for i in range(10):
        add_bad_sale(
            "UNKNOWN_PRODUCT",
            {
                "transaction_id": f"TXN-BAD-UP-{i+1:03d}",
                "sale_date": "2026-11-18",
                "store_id": stores[i]["store_id"],
                "product_id": f"PRD-9{i:02d}",
                "quantity": 2,
                "unit_price": "55.00",
                "revenue": "110.00",
            },
        )

    # 5. INVALID_DATE (10 rows)
    bad_dates = ["2026-13-45", "not-a-date", "31/02/2026", "2026-00-10", "99-99-9999"]
    for i in range(10):
        add_bad_sale(
            "INVALID_DATE",
            {
                "transaction_id": f"TXN-BAD-ID-{i+1:03d}",
                "sale_date": bad_dates[i % len(bad_dates)],
                "store_id": stores[i]["store_id"],
                "product_id": products[i]["product_id"],
                "quantity": 1,
                "unit_price": "60.00",
                "revenue": "60.00",
            },
        )

    # 6. FUTURE_DATE (10 rows using year 2099 so tests stay stable)
    for i in range(10):
        add_bad_sale(
            "FUTURE_DATE",
            {
                "transaction_id": f"TXN-BAD-FD-{i+1:03d}",
                "sale_date": f"2099-06-{10 + i:02d}",
                "store_id": stores[i]["store_id"],
                "product_id": products[i]["product_id"],
                "quantity": 2,
                "unit_price": "48.00",
                "revenue": "96.00",
            },
        )

    # 7. REVENUE_MISMATCH (10 rows)
    for i in range(10):
        add_bad_sale(
            "REVENUE_MISMATCH",
            {
                "transaction_id": f"TXN-BAD-RM-{i+1:03d}",
                "sale_date": "2026-11-19",
                "store_id": stores[i]["store_id"],
                "product_id": products[i]["product_id"],
                "quantity": 4,
                "unit_price": "50.00",
                "revenue": "175.00",  # Should be 200.00
            },
        )

    # 8. DUPLICATE_ROW (10 rows repeating existing valid transaction_ids)
    for i in range(10):
        dup = dict(sales_rows[i * 100])
        add_bad_sale("DUPLICATE_ROW", dup)

    # Interleave bad sales deterministically near the end
    sales_rows.extend(bad_sales)

    # Inject deterministic bad rows into inventory_snapshots.csv
    inv_bad_counts: Counter[str] = Counter()
    bad_inventory: list[dict[str, object]] = []

    def add_bad_inv(rule: str, row: dict[str, object]) -> None:
        bad_inventory.append(row)
        inv_bad_counts[rule] += 1

    for i in range(4):
        add_bad_inv(
            "INVALID_NUMBER",
            {
                "snapshot_date": "2026-11-29",
                "store_id": stores[i]["store_id"],
                "product_id": products[i]["product_id"],
                "stock_on_hand": -5,
                "stock_in_transit": 10,
            },
        )
    for i in range(4):
        add_bad_inv(
            "FUTURE_DATE",
            {
                "snapshot_date": "2099-01-15",
                "store_id": stores[i]["store_id"],
                "product_id": products[i]["product_id"],
                "stock_on_hand": 20,
                "stock_in_transit": 0,
            },
        )
    for i in range(4):
        dup_inv = dict(inventory_rows[i * 50])
        add_bad_inv("DUPLICATE_ROW", dup_inv)

    inventory_rows.extend(bad_inventory)

    # Write CSVs
    _write_csv(
        output_dir / "products.csv",
        ["product_id", "product_name", "category", "unit_cost", "list_price", "reorder_point"],
        [
            {
                "product_id": p["product_id"],
                "product_name": p["product_name"],
                "category": p["category"],
                "unit_cost": f"{p['unit_cost']:.2f}",
                "list_price": f"{p['list_price']:.2f}",
                "reorder_point": p["reorder_point"],
            }
            for p in products
        ],
    )
    _write_csv(
        output_dir / "stores.csv",
        ["store_id", "store_name", "city", "state", "region"],
        stores,
    )
    _write_csv(
        output_dir / "sales_transactions.csv",
        ["transaction_id", "sale_date", "store_id", "product_id", "quantity", "unit_price", "revenue"],
        sales_rows,
    )
    _write_csv(
        output_dir / "inventory_snapshots.csv",
        ["snapshot_date", "store_id", "product_id", "stock_on_hand", "stock_in_transit"],
        inventory_rows,
    )
    _write_csv(
        output_dir / "targets.csv",
        ["month", "region", "target_sales"],
        target_rows,
    )

    # Generate downloadable sample with errors: 20 sales rows, 3 of them bad (15% < 20%)
    sample_err_rows: list[dict[str, object]] = []
    for i in range(17):
        pr = products[i]
        st = stores[i % len(stores)]
        qty = (i % 4) + 1
        price = float(pr["list_price"])
        sample_err_rows.append(
            {
                "transaction_id": f"TXN-DEMO-{i+1:03d}",
                "sale_date": "2026-11-30",
                "store_id": st["store_id"],
                "product_id": pr["product_id"],
                "quantity": qty,
                "unit_price": f"{price:.2f}",
                "revenue": f"{qty * price:.2f}",
            }
        )
    # 3 bad rows
    sample_err_rows.append(
        {
            "transaction_id": "TXN-DEMO-BAD-01",
            "sale_date": "2026-11-30",
            "store_id": "STR-999",
            "product_id": "PRD-001",
            "quantity": 2,
            "unit_price": "45.00",
            "revenue": "90.00",
        }
    )
    sample_err_rows.append(
        {
            "transaction_id": "TXN-DEMO-BAD-02",
            "sale_date": "2099-05-01",
            "store_id": "STR-01",
            "product_id": "PRD-002",
            "quantity": 3,
            "unit_price": "50.00",
            "revenue": "150.00",
        }
    )
    sample_err_rows.append(
        {
            "transaction_id": "TXN-DEMO-BAD-03",
            "sale_date": "2026-11-30",
            "store_id": "STR-02",
            "product_id": "PRD-003",
            "quantity": 4,
            "unit_price": "60.00",
            "revenue": "190.00",
        }
    )
    _write_csv(
        output_dir / "sample_sales_with_errors.csv",
        ["transaction_id", "sale_date", "store_id", "product_id", "quantity", "unit_price", "revenue"],
        sample_err_rows,
    )

    summary = {
        "products": len(products),
        "stores": len(stores),
        "valid_sales": valid_sales_count,
        "total_sales": len(sales_rows),
        "sales_bad_counts": dict(sorted(sales_bad_counts.items())),
        "valid_inventory": valid_inventory_count,
        "total_inventory": len(inventory_rows),
        "inventory_bad_counts": dict(sorted(inv_bad_counts.items())),
        "targets": len(target_rows),
        "sample_with_errors": len(sample_err_rows),
    }
    return summary


def _write_csv(path: Path, fieldnames: list[str], rows: list[dict[str, object]]) -> None:
    with path.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate deterministic synthetic beverage retail CSVs.")
    parser.add_argument(
        "--output",
        type=Path,
        default=Path("data/sample"),
        help="Target directory for CSV files (default: data/sample)",
    )
    args = parser.parse_args()
    summary = generate_dataset(args.output)

    print(f"Generated dataset in {args.output}:")
    print(f"  products.csv:               {summary['products']} rows")
    print(f"  stores.csv:                 {summary['stores']} rows")
    print(f"  sales_transactions.csv:     {summary['total_sales']} rows ({summary['valid_sales']} valid)")
    print("  Injected sales bad rows:")
    for rule, count in summary["sales_bad_counts"].items():
        print(f"    {rule:<20} {count}")
    print(f"  inventory_snapshots.csv:    {summary['total_inventory']} rows ({summary['valid_inventory']} valid)")
    print("  Injected inventory bad rows:")
    for rule, count in summary["inventory_bad_counts"].items():
        print(f"    {rule:<20} {count}")
    print(f"  targets.csv:                {summary['targets']} rows")
    print(f"  sample_sales_with_errors.csv: {summary['sample_with_errors']} rows (3 bad)")


if __name__ == "__main__":
    main()
