"""Idempotent synthetic demonstration data generator for jury presentation.

Preserves all pre-existing user/legacy inventory, transfer requests, recovery
decisions, and notifications while populating the 5 Mangalore branches with
25 distinct approved products each (from the 30-product catalogue), realistic
14-day fluctuating sales histories, and every required recovery scenario.
"""

from __future__ import annotations

import csv
import random
from datetime import date, datetime, timedelta
from pathlib import Path

from backend.database import DATABASE_PATH, get_connection, initialize_database

BASE_DIR = Path(__file__).resolve().parent
DEMO_INVENTORY_CSV = BASE_DIR / "demo_inventory.csv"
DEMO_SALES_CSV = BASE_DIR / "demo_sales.csv"
BRANCH_CSV_DIR = BASE_DIR / "branch_csv_files"

BRANCHES = [
    ("BR001", "Hampankatta"),
    ("BR002", "Kadri"),
    ("BR003", "Bejai"),
    ("BR004", "Kankanady"),
    ("BR005", "Urwa"),
]

# Exact 30 approved branded products (no generic substitutions)
APPROVED_CATALOGUE = [
    ("PROD001", "Sunfeast Dark Fantasy Choco Fills", 150, 105.0, 135.0, "ITC Limited"),
    ("PROD002", "Sunfeast Dark Fantasy Bourbon", 150, 48.0, 65.0, "ITC Limited"),
    ("PROD003", "Britannia Good Day Butter Cookies", 180, 38.0, 50.0, "Britannia Industries"),
    ("PROD004", "Britannia Good Day Cashew", 180, 44.0, 58.0, "Britannia Industries"),
    ("PROD005", "Britannia Treat Chocolate", 180, 22.0, 30.0, "Britannia Industries"),
    ("PROD006", "Britannia Treat Jim Jam", 180, 26.0, 35.0, "Britannia Industries"),
    ("PROD007", "Cadbury Oreo Original", 210, 32.0, 42.0, "Mondelez India"),
    ("PROD008", "Cadbury Oreo Choco Creme", 210, 34.0, 45.0, "Mondelez India"),
    ("PROD009", "Parle-G Gold", 240, 65.0, 85.0, "Parle Products"),
    ("PROD010", "Sunfeast Mom's Magic Cashew & Almond", 180, 42.0, 55.0, "ITC Limited"),
    ("PROD011", "Cadbury Dairy Milk Silk Roast Almond", 270, 138.0, 175.0, "Mondelez India"),
    ("PROD012", "Cadbury Dairy Milk Fruit & Nut", 270, 110.0, 140.0, "Mondelez India"),
    ("PROD013", "Cadbury 5 Star", 270, 15.0, 20.0, "Mondelez India"),
    ("PROD014", "Cadbury Perk", 270, 11.0, 15.0, "Mondelez India"),
    ("PROD015", "Nestlé KitKat", 270, 22.0, 30.0, "Nestlé India"),
    ("PROD016", "Nestlé Munch", 270, 14.0, 20.0, "Nestlé India"),
    ("PROD017", "Ferrero Rocher", 300, 420.0, 525.0, "Ferrero India"),
    ("PROD018", "Cadbury Gems", 270, 15.0, 20.0, "Mondelez India"),
    ("PROD019", "Lay's India's Magic Masala", 120, 38.0, 50.0, "PepsiCo India"),
    ("PROD020", "Lay's Classic Salted", 120, 38.0, 50.0, "PepsiCo India"),
    ("PROD021", "Lay's American Style Cream & Onion", 120, 38.0, 50.0, "PepsiCo India"),
    ("PROD022", "Bingo! Mad Angles Achaari Masti", 120, 36.0, 48.0, "ITC Limited"),
    ("PROD023", "Bingo! Tedhe Medhe Masala Tadka", 120, 15.0, 20.0, "ITC Limited"),
    ("PROD024", "Bingo! Original Style Chilli Sprinkled", 120, 36.0, 48.0, "ITC Limited"),
    ("PROD025", "Kurkure Masala Munch", 120, 15.0, 20.0, "PepsiCo India"),
    ("PROD026", "Haldiram's Aloo Bhujia", 180, 68.0, 85.0, "Haldiram Snacks"),
    ("PROD027", "Haldiram's Moong Dal", 180, 64.0, 80.0, "Haldiram Snacks"),
    ("PROD028", "Sunfeast YiPPee! Magic Masala Noodles", 270, 82.0, 102.0, "ITC Limited"),
    ("PROD029", "Maggi 2-Minute Masala Noodles", 270, 96.0, 120.0, "Nestlé India"),
    ("PROD030", "Tata Tea Premium", 365, 195.0, 245.0, "Tata Consumer Products"),
]

PRODUCT_BY_CODE = {p[0]: p for p in APPROVED_CATALOGUE}
ALL_CODES = [p[0] for p in APPROVED_CATALOGUE]

# Distinct 25-product subsets per branch (leaving 5 different products out at each branch)
# Ensures all scenario products exist in their designated branches.
BRANCH_PRODUCT_SUBSETS = {
    "Hampankatta": [c for c in ALL_CODES if c not in {"PROD005", "PROD014", "PROD022", "PROD024", "PROD027"}],
    "Kadri":       [c for c in ALL_CODES if c not in {"PROD004", "PROD016", "PROD021", "PROD023", "PROD026"}],
    "Bejai":       [c for c in ALL_CODES if c not in {"PROD006", "PROD013", "PROD018", "PROD024", "PROD028"}],
    "Kankanady":   [c for c in ALL_CODES if c not in {"PROD003", "PROD012", "PROD015", "PROD022", "PROD025"}],
    "Urwa":        [c for c in ALL_CODES if c not in {"PROD002", "PROD008", "PROD010", "PROD023", "PROD029"}],
}


def _make_daily_series(avg_rate: float, days: int, rng: random.Random) -> list[int]:
    """Generate realistic fluctuating daily sales without identical repeated counts."""
    if avg_rate <= 0.0:
        return [0] * days
    series = []
    for i in range(days):
        weekend_boost = 1.15 if (i % 7 in (5, 6)) else 0.95
        noise = rng.uniform(0.65, 1.35)
        val = max(0, int(round(avg_rate * weekend_boost * noise)))
        series.append(val)
    # Adjust last 7 days subtly if needed so empirical 7-day average stays close to target
    if avg_rate >= 0.8 and sum(series[-7:]) == 0:
        series[-1] = max(1, int(round(avg_rate)))
    return series


def build_demo_dataset(reference_date: date | None = None):
    today = reference_date or date.today()
    rng = random.Random(20261210)

    # Deliberately designed demand overrides (units/day average for 7-day window)
    # Keys: (branch_name, product_code) -> target daily demand
    demand_overrides: dict[tuple[str, str], float] = {
        # --- Scenario E: Critical 45-unit, 10-day Partial Batch Allocation (PROD001 at Hampankatta) ---
        ("Hampankatta", "PROD001"): 1.43,  # Keep ~12 + Markdown ~4
        ("Kadri", "PROD001"): 2.29,        # Nearby (3.5 km, 1d transit) absorbs ~18 Transfer units
        ("Bejai", "PROD001"): 1.10,
        ("Kankanady", "PROD001"): 0.85,
        ("Urwa", "PROD001"): 0.70,

        # --- Scenario 1: KEEP (healthy sell-through within remaining shelf life) ---
        ("Kadri", "PROD029"): 3.40,        # Maggi at Kadri: 32 units, 16d -> Keep
        ("Bejai", "PROD009"): 3.00,        # Parle-G Gold at Bejai: 28 units, 14d -> Keep
        ("Hampankatta", "PROD011"): 2.60,  # Silk Roast Almond: 25 units, 15d -> Keep
        ("Urwa", "PROD007"): 2.80,         # Oreo Original: 22 units, 12d -> Keep

        # --- Scenario 2: MARKDOWN (slow near-expiry, return_accepted=0, low other demand) ---
        # Note: With ~0.5-1.0/day and return_accepted=0, Monte Carlo Markdown beats Keep via lower expiry variance
        ("Bejai", "PROD002"): 0.86,        # Dark Fantasy Bourbon: 18 units, 6d, non-returnable
        ("Kankanady", "PROD019"): 1.00,    # Lay's Magic Masala: 30 units, 8d, non-returnable
        ("Kadri", "PROD020"): 0.57,        # Lay's Classic Salted: 15 units, 8d, non-returnable

        # --- Scenario 3 & 4: TRANSFER & TRANSPORTATION ---
        # Feasible Transfer: Hampankatta -> Kadri (3.5 km, 1d transit)
        ("Hampankatta", "PROD028"): 0.29,  # YiPPee low demand at Hampankatta (surplus 36u, 9d left)
        ("Kadri", "PROD028"): 4.86,        # High demand at Kadri
        ("Bejai", "PROD028"): 0.40,
        ("Kankanady", "PROD028"): 0.50,
        ("Urwa", "PROD028"): 0.40,

        # Feasible Transfer: Kadri -> Bejai (3.2 km, 1d transit)
        ("Kadri", "PROD012"): 0.29,        # Dairy Milk Fruit & Nut slow at Kadri (28u, 7d left)
        ("Bejai", "PROD012"): 5.00,        # High demand at Bejai

        # Infeasible Transport by duration: Urwa <-> Kankanady (9.5 km, 3d transit), days_left=2
        ("Urwa", "PROD021"): 0.0,          # Explicit 0 sales at Urwa
        ("Kankanady", "PROD021"): 4.50,    # Needs it, if route is 3d vs 2d left -> infeasible!
        ("Hampankatta", "PROD021"): 0.0,
        ("Kadri", "PROD021"): 0.0,
        ("Bejai", "PROD021"): 0.0,

        # --- Scenario 5: MANAGER-INITIATED TRANSFER REQUEST ---
        # Slow / zero local sales in source branch while another branch shows steady demand
        ("Kankanady", "PROD017"): 0.0,     # Ferrero Rocher not selling in Kankanady (18u, 22d left)
        ("Hampankatta", "PROD017"): 2.86,  # Strong festive demand at Hampankatta
        ("Kadri", "PROD017"): 2.14,        # Out-of-stock (0u) at Kadri with active demand!
        ("Bejai", "PROD017"): 1.29,
        ("Urwa", "PROD017"): 1.57,

        ("Bejai", "PROD025"): 0.14,        # Very slow Kurkure at Bejai (eligible for manager request)
        ("Hampankatta", "PROD025"): 3.43,

        # --- Scenario 6: DISTRIBUTOR RETURN (Eligible vs Ineligible) ---
        # Eligible return_accepted=1 beats Keep/Markdown/blocked Transfer
        ("Kankanady", "PROD026"): 0.14,    # Haldiram's Aloo Bhujia: 40u, 5d left, slow all around, returnable (60% refund)
        ("Hampankatta", "PROD026"): 0.29,
        ("Bejai", "PROD026"): 0.29,
        ("Urwa", "PROD026"): 0.29,

        ("Urwa", "PROD018"): 0.14,         # Cadbury Gems: 42u, 4d left, returnable (50% refund)
        ("Hampankatta", "PROD018"): 0.14,
        ("Kadri", "PROD018"): 0.14,
        ("Kankanady", "PROD018"): 0.14,

        # --- Scenario 7: NO FEASIBLE RECOVERY ---
        ("Hampankatta", "PROD023"): 0.0,   # Already expired (-2d)
        ("Bejai", "PROD016"): 0.0,         # Damaged + return_accepted=0 + transfer_eligible=0
        ("Kankanady", "PROD014"): 0.0,     # Near-expiry 1d left, 0 sales, return_accepted=0

        # --- Scenario 8: OUT-OF-STOCK (0 units in selected branch, available elsewhere) ---
        ("Hampankatta", "PROD030"): 2.43,  # Tata Tea Premium = 0 units at Hampankatta, stocked at Kadri & Bejai
        ("Bejai", "PROD020"): 2.29,        # Lay's Classic Salted = 0 units at Bejai, stocked at Hampankatta & Urwa
        ("Urwa", "PROD003"): 2.00,         # Britannia Good Day Butter = 0 units at Urwa, stocked elsewhere
    }

    # Explicit scenario batch overrides: (branch_name, product_code) -> list of batch configs
    scenario_batches: dict[tuple[str, str], list[dict]] = {
        # Scenario E: 45-unit, 10-day critical batch + healthy secondary batch
        ("Hampankatta", "PROD001"): [
            {"suffix": "A", "qty": 45, "days_left": 10, "return_accepted": 1, "return_rate": 0.50, "transfer_eligible": 1, "condition": "Good"},
            {"suffix": "B", "qty": 32, "days_left": 115, "return_accepted": 1, "return_rate": 0.50, "transfer_eligible": 1, "condition": "Good"},
        ],
        # Scenario 1: KEEP + multiple batches
        ("Kadri", "PROD029"): [
            {"suffix": "A", "qty": 32, "days_left": 16, "return_accepted": 1, "return_rate": 0.50, "transfer_eligible": 1, "condition": "Good"},
            {"suffix": "B", "qty": 55, "days_left": 195, "return_accepted": 1, "return_rate": 0.50, "transfer_eligible": 1, "condition": "Good"},
        ],
        ("Bejai", "PROD009"): [
            {"suffix": "A", "qty": 28, "days_left": 14, "return_accepted": 1, "return_rate": 0.50, "transfer_eligible": 1, "condition": "Good"},
        ],
        ("Hampankatta", "PROD011"): [
            {"suffix": "A", "qty": 25, "days_left": 15, "return_accepted": 1, "return_rate": 0.50, "transfer_eligible": 1, "condition": "Good"},
        ],
        ("Urwa", "PROD007"): [
            {"suffix": "A", "qty": 22, "days_left": 12, "return_accepted": 1, "return_rate": 0.50, "transfer_eligible": 1, "condition": "Good"},
        ],
        # Scenario 2: MARKDOWN (slow near-expiry, non-returnable, no stronger transfer)
        ("Bejai", "PROD002"): [
            {"suffix": "A", "qty": 18, "days_left": 6, "return_accepted": 0, "return_rate": 0.0, "transfer_eligible": 0, "condition": "Good"},
        ],
        ("Kankanady", "PROD019"): [
            {"suffix": "A", "qty": 30, "days_left": 8, "return_accepted": 0, "return_rate": 0.0, "transfer_eligible": 0, "condition": "Good"},
        ],
        ("Kadri", "PROD020"): [
            {"suffix": "A", "qty": 15, "days_left": 8, "return_accepted": 0, "return_rate": 0.0, "transfer_eligible": 0, "condition": "Good"},
        ],
        # Scenario 3 & 4: TRANSFER & TRANSPORTATION
        ("Hampankatta", "PROD028"): [
            {"suffix": "A", "qty": 36, "days_left": 9, "return_accepted": 1, "return_rate": 0.45, "transfer_eligible": 1, "condition": "Good"},
        ],
        ("Kadri", "PROD012"): [
            {"suffix": "A", "qty": 28, "days_left": 7, "return_accepted": 1, "return_rate": 0.45, "transfer_eligible": 1, "condition": "Good"},
        ],
        # Infeasible duration (Urwa -> Kankanady takes 3d, days_left=2)
        ("Urwa", "PROD021"): [
            {"suffix": "A", "qty": 20, "days_left": 2, "return_accepted": 0, "return_rate": 0.0, "transfer_eligible": 1, "condition": "Good"},
        ],
        # Scenario 5: MANAGER TRANSFER REQUEST
        ("Kankanady", "PROD017"): [
            {"suffix": "A", "qty": 18, "days_left": 22, "return_accepted": 0, "return_rate": 0.0, "transfer_eligible": 1, "condition": "Good"},
        ],
        ("Bejai", "PROD025"): [
            {"suffix": "A", "qty": 44, "days_left": 18, "return_accepted": 1, "return_rate": 0.45, "transfer_eligible": 1, "condition": "Good"},
        ],
        # Scenario 6: DISTRIBUTOR RETURN
        ("Kankanady", "PROD026"): [
            {"suffix": "A", "qty": 40, "days_left": 5, "return_accepted": 1, "return_rate": 0.60, "transfer_eligible": 1, "condition": "Good"},
        ],
        ("Urwa", "PROD018"): [
            {"suffix": "A", "qty": 42, "days_left": 4, "return_accepted": 1, "return_rate": 0.55, "transfer_eligible": 1, "condition": "Good"},
        ],
        # Scenario 7: NO FEASIBLE RECOVERY
        ("Hampankatta", "PROD023"): [
            {"suffix": "A", "qty": 16, "days_left": -2, "return_accepted": 0, "return_rate": 0.0, "transfer_eligible": 0, "condition": "Expired"},
        ],
        ("Bejai", "PROD016"): [
            {"suffix": "A", "qty": 14, "days_left": 25, "return_accepted": 0, "return_rate": 0.0, "transfer_eligible": 0, "condition": "Damaged"},
        ],
        ("Kankanady", "PROD014"): [
            {"suffix": "A", "qty": 22, "days_left": 1, "return_accepted": 0, "return_rate": 0.0, "transfer_eligible": 1, "condition": "Good"},
        ],
        # Scenario 8: OUT-OF-STOCK (0 units in selected branch, healthy elsewhere)
        ("Hampankatta", "PROD030"): [
            {"suffix": "A", "qty": 0, "days_left": 120, "return_accepted": 1, "return_rate": 0.50, "transfer_eligible": 1, "condition": "Good"},
        ],
        ("Kadri", "PROD017"): [
            {"suffix": "A", "qty": 0, "days_left": 90, "return_accepted": 1, "return_rate": 0.50, "transfer_eligible": 1, "condition": "Good"},
        ],
        ("Bejai", "PROD020"): [
            {"suffix": "A", "qty": 0, "days_left": 45, "return_accepted": 1, "return_rate": 0.50, "transfer_eligible": 1, "condition": "Good"},
        ],
        ("Urwa", "PROD003"): [
            {"suffix": "A", "qty": 0, "days_left": 60, "return_accepted": 1, "return_rate": 0.50, "transfer_eligible": 1, "condition": "Good"},
        ],
    }

    inventory_rows = []
    sales_rows = []

    for b_idx, (branch_id, branch_name) in enumerate(BRANCHES):
        codes = BRANCH_PRODUCT_SUBSETS[branch_name]
        assert len(codes) == 25, f"{branch_name} must have 25 distinct products"

        for p_idx, p_code in enumerate(codes):
            _, p_name, shelf_life, unit_cost, selling_price, supplier = PRODUCT_BY_CODE[p_code]

            # Determine realistic demand for this (branch, product)
            if (branch_name, p_code) in demand_overrides:
                avg_demand = demand_overrides[(branch_name, p_code)]
            else:
                # Deterministic varied demand across branches (some fast, some slow)
                base_profiles = [0.6, 1.2, 1.8, 2.5, 3.2]
                avg_demand = base_profiles[(b_idx * 3 + p_idx) % len(base_profiles)]

            # Generate 14 days of fluctuating historical sales ending yesterday
            daily_units = _make_daily_series(avg_demand, 14, rng)
            # Keep exact deterministic tail for critical/key scenario averages
            if (branch_name, p_code) == ("Hampankatta", "PROD001"):
                daily_units[-7:] = [1, 2, 1, 2, 1, 1, 2]   # sum=10, 7-day avg=1.43
            elif (branch_name, p_code) == ("Kadri", "PROD001"):
                daily_units[-7:] = [2, 3, 2, 2, 3, 2, 2]   # sum=16, 7-day avg=2.29
            elif (branch_name, p_code) == ("Bejai", "PROD002"):
                daily_units[-7:] = [1, 1, 0, 1, 1, 1, 1]   # sum=6, 7-day avg=0.86
            elif (branch_name, p_code) == ("Kankanady", "PROD019"):
                daily_units[-7:] = [1, 1, 1, 1, 1, 1, 1]   # sum=7, 7-day avg=1.00
            elif (branch_name, p_code) == ("Kadri", "PROD020"):
                daily_units[-7:] = [0, 1, 1, 0, 1, 0, 1]   # sum=4, 7-day avg=0.57
            elif (branch_name, p_code) == ("Hampankatta", "PROD028"):
                daily_units[-7:] = [0, 0, 1, 0, 0, 1, 0]   # sum=2, 7-day avg=0.29
            elif (branch_name, p_code) == ("Kadri", "PROD028"):
                daily_units[-7:] = [5, 4, 5, 5, 4, 6, 5]   # sum=34, 7-day avg=4.86
            elif (branch_name, p_code) == ("Kadri", "PROD012"):
                daily_units[-7:] = [0, 0, 1, 0, 0, 1, 0]   # sum=2, 7-day avg=0.29
            elif (branch_name, p_code) == ("Bejai", "PROD012"):
                daily_units[-7:] = [5, 5, 4, 6, 5, 5, 5]   # sum=35, 7-day avg=5.00
            elif (branch_name, p_code) == ("Kankanady", "PROD026"):
                daily_units[-7:] = [0, 0, 0, 0, 1, 0, 0]   # sum=1, 7-day avg=0.14
            elif (branch_name, p_code) == ("Urwa", "PROD018"):
                daily_units[-7:] = [0, 0, 1, 0, 0, 0, 0]   # sum=1, 7-day avg=0.14

            for offset, units in enumerate(daily_units):
                sale_dt = (today - timedelta(days=14 - offset)).isoformat()
                sales_rows.append({
                    "sale_date": sale_dt,
                    "product_code": p_code,
                    "product_name": p_name,
                    "branch": branch_name,
                    "units_sold": int(units),
                })

            total_sold_history = sum(daily_units)

            if (branch_name, p_code) in scenario_batches:
                cfgs = scenario_batches[(branch_name, p_code)]
            else:
                # Realistic mix of healthy shelf-life and batch variety; some multi-batch products
                days_left_healthy = max(35, min(shelf_life - 20, 45 + ((b_idx * 23 + p_idx * 17) % max(40, shelf_life - 60))))
                qty_healthy = 30 + ((b_idx * 11 + p_idx * 7) % 55)
                cfgs = [
                    {
                        "suffix": "A",
                        "qty": qty_healthy,
                        "days_left": days_left_healthy,
                        "return_accepted": 1 if (p_idx % 4 != 0) else 0,
                        "return_rate": 0.50 if (p_idx % 4 != 0) else 0.0,
                        "transfer_eligible": 1,
                        "condition": "Good",
                    }
                ]
                # Add a second batch with earlier expiry on selected products for multi-batch richness
                if p_idx in (3, 10, 24):
                    cfgs.append({
                        "suffix": "B",
                        "qty": 18 + ((b_idx + p_idx) % 15),
                        "days_left": min(days_left_healthy - 15, 24 + (b_idx * 2)),
                        "return_accepted": 1,
                        "return_rate": 0.50,
                        "transfer_eligible": 1,
                        "condition": "Good",
                    })

            for cfg in cfgs:
                d_left = int(cfg["days_left"])
                exp_dt = today + timedelta(days=d_left)
                mfg_dt = exp_dt - timedelta(days=shelf_life)
                # Ensure total_sold_history stays bounded by prior receipts conceptually
                received_qty = int(cfg["qty"]) + total_sold_history
                batch_id = f"DEMO-{branch_id}-{p_code}-{cfg['suffix']}"
                inventory_rows.append({
                    "batch_id": batch_id,
                    "product_code": p_code,
                    "product_name": p_name,
                    "branch_id": branch_id,
                    "branch": branch_name,
                    "quantity": int(cfg["qty"]),
                    "quantity_received": received_qty,
                    "days_left": d_left,
                    "manufacture_date": mfg_dt.isoformat(),
                    "expiry_date": exp_dt.isoformat(),
                    "shelf_life_days": shelf_life,
                    "unit_cost": unit_cost,
                    "selling_price": selling_price,
                    "supplier_name": supplier,
                    "return_accepted": cfg["return_accepted"],
                    "return_recovery_rate": cfg["return_rate"],
                    "transfer_eligible": cfg["transfer_eligible"],
                    "condition_status": cfg["condition"],
                    "is_demo": 1,
                })

    return inventory_rows, sales_rows


def sync_to_database(inventory_rows, sales_rows):
    initialize_database()
    inserted_inv = 0
    updated_inv = 0
    conflicts = []
    target_demo_ids = [row["batch_id"] for row in inventory_rows]

    with get_connection() as connection:
        if target_demo_ids:
            placeholders = ",".join("?" for _ in target_demo_ids)
            connection.execute(
                f"DELETE FROM inventory WHERE is_demo = 1 AND batch_id NOT IN ({placeholders})",
                target_demo_ids,
            )

        existing_all = {
            row["batch_id"]: dict(row)
            for row in connection.execute("SELECT batch_id, is_demo FROM inventory").fetchall()
        }

        for row in inventory_rows:
            bid = row["batch_id"]
            if bid in existing_all:
                if existing_all[bid].get("is_demo") == 1:
                    # Idempotent refresh of our synthetic demo row
                    connection.execute("""
                        UPDATE inventory
                        SET product_code = ?, product_name = ?, branch = ?,
                            quantity = ?, days_left = ?, unit_cost = ?, selling_price = ?,
                            branch_id = ?, manufacture_date = ?, expiry_date = ?,
                            shelf_life_days = ?, supplier_name = ?, return_accepted = ?,
                            return_recovery_rate = ?, transfer_eligible = ?, condition_status = ?
                        WHERE batch_id = ?
                    """, (
                        row["product_code"], row["product_name"], row["branch"],
                        row["quantity"], row["days_left"], row["unit_cost"], row["selling_price"],
                        row["branch_id"], row["manufacture_date"], row["expiry_date"],
                        row["shelf_life_days"], row["supplier_name"], row["return_accepted"],
                        row["return_recovery_rate"], row["transfer_eligible"], row["condition_status"],
                        bid,
                    ))
                    updated_inv += 1
                    continue
                else:
                    # Non-demo collision: generate safe unique fallback ID instead of overwriting
                    alt_bid = f"{bid}-V2"
                    conflicts.append((bid, alt_bid))
                    bid = alt_bid
                    if bid in existing_all:
                        continue

            connection.execute("""
                INSERT INTO inventory (
                    batch_id, product_code, product_name, branch,
                    quantity, days_left, unit_cost, selling_price,
                    branch_id, manufacture_date, expiry_date, shelf_life_days,
                    supplier_name, return_accepted, return_recovery_rate,
                    transfer_eligible, condition_status, is_demo
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 1)
            """, (
                bid, row["product_code"], row["product_name"], row["branch"],
                row["quantity"], row["days_left"], row["unit_cost"], row["selling_price"],
                row["branch_id"], row["manufacture_date"], row["expiry_date"],
                row["shelf_life_days"], row["supplier_name"], row["return_accepted"],
                row["return_recovery_rate"], row["transfer_eligible"], row["condition_status"],
            ))
            inserted_inv += 1

        # Re-run safe sales sync: replace only previously tagged synthetic sales (is_demo = 1),
        # leaving any user-entered sales (is_demo = 0) completely intact.
        connection.execute("DELETE FROM sales WHERE is_demo = 1")
        connection.executemany("""
            INSERT INTO sales (product_name, branch, sale_date, units_sold, product_code, is_demo)
            VALUES (?, ?, ?, ?, ?, 1)
        """, [
            (s["product_name"], s["branch"], s["sale_date"], s["units_sold"], s["product_code"])
            for s in sales_rows
        ])

        # Ensure one ready-to-demo Pending Manager Transfer Request exists for Jury demo
        # without duplicating on repeated runs and without touching TR-001/TR-002.
        pending_exists = connection.execute(
            "SELECT id FROM transfer_requests WHERE batch_id = ? AND status = 'Pending'",
            ("DEMO-BR004-PROD017-A",),
        ).fetchone()
        if not pending_exists:
            already_any = connection.execute(
                "SELECT id FROM transfer_requests WHERE batch_id = ?",
                ("DEMO-BR004-PROD017-A",),
            ).fetchone()
            if not already_any:
                connection.execute("""
                    INSERT INTO transfer_requests (
                        batch_id, product_code, product_name, source_branch,
                        destination_branch, quantity, transport_cost, status, reason
                    )
                    VALUES (?, ?, ?, ?, ?, ?, ?, 'Pending', ?)
                """, (
                    "DEMO-BR004-PROD017-A",
                    "PROD017",
                    "Ferrero Rocher",
                    "Kankanady",
                    "",
                    12,
                    0.0,
                    "Zero recent sales in Kankanady; requesting admin AI destination allocation before festive stock ages.",
                ))

    return inserted_inv, updated_inv, len(sales_rows), conflicts


def export_csv_snapshots(inventory_rows, sales_rows):
    inv_fields = [
        "batch_id", "product_code", "product_name", "branch_id", "branch",
        "quantity", "quantity_received", "days_left", "manufacture_date",
        "expiry_date", "shelf_life_days", "unit_cost", "selling_price",
        "supplier_name", "return_accepted", "return_recovery_rate",
        "transfer_eligible", "condition_status",
    ]
    with open(DEMO_INVENTORY_CSV, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=inv_fields, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(inventory_rows)

    sales_fields = ["sale_date", "product_code", "product_name", "branch", "units_sold"]
    with open(DEMO_SALES_CSV, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=sales_fields)
        writer.writeheader()
        writer.writerows(sales_rows)

    # Export per-branch CSV files formatted directly for app.py CSV import uploaders
    BRANCH_CSV_DIR.mkdir(exist_ok=True)
    branch_inv_fields = [
        "Batch ID", "Product Code", "Product", "Branch", "Quantity",
        "Days Left", "Unit Cost (₹)", "Selling Price (₹)",
        "Manufacture Date", "Expiry Date", "Shelf Life (Days)",
        "Supplier", "Return Eligible", "Return Recovery Rate", "Condition",
    ]
    branch_sales_fields = ["Date", "Product Code", "Product", "Branch", "Units Sold"]

    for _, branch_name in BRANCHES:
        slug = branch_name.lower()
        b_inv = [
            {
                "Batch ID": r["batch_id"],
                "Product Code": r["product_code"],
                "Product": r["product_name"],
                "Branch": r["branch"],
                "Quantity": r["quantity"],
                "Days Left": r["days_left"],
                "Unit Cost (₹)": r["unit_cost"],
                "Selling Price (₹)": r["selling_price"],
                "Manufacture Date": r["manufacture_date"],
                "Expiry Date": r["expiry_date"],
                "Shelf Life (Days)": r["shelf_life_days"],
                "Supplier": r["supplier_name"],
                "Return Eligible": "Yes" if r["return_accepted"] else "No",
                "Return Recovery Rate": r["return_recovery_rate"],
                "Condition": r["condition_status"],
            }
            for r in inventory_rows
            if r["branch"] == branch_name
        ]
        with open(BRANCH_CSV_DIR / f"{slug}_inventory.csv", "w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=branch_inv_fields)
            writer.writeheader()
            writer.writerows(b_inv)

        b_sales = [
            {
                "Date": s["sale_date"],
                "Product Code": s["product_code"],
                "Product": s["product_name"],
                "Branch": s["branch"],
                "Units Sold": s["units_sold"],
            }
            for s in sales_rows
            if s["branch"] == branch_name
        ]
        with open(BRANCH_CSV_DIR / f"{slug}_sales.csv", "w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=branch_sales_fields)
            writer.writeheader()
            writer.writerows(b_sales)


def main():
    inventory_rows, sales_rows = build_demo_dataset()
    inserted_inv, updated_inv, inserted_sales, conflicts = sync_to_database(inventory_rows, sales_rows)
    export_csv_snapshots(inventory_rows, sales_rows)

    print(f"Database updated: {DATABASE_PATH}")
    print(f"Inventory rows inserted: {inserted_inv}, refreshed (idempotent): {updated_inv}")
    if conflicts:
        print(f"ID collisions avoided: {conflicts}")
    print(f"Sales records synced (is_demo=1): {inserted_sales}")
    print(f"CSV snapshots saved: {DEMO_INVENTORY_CSV.name}, {DEMO_SALES_CSV.name}")


if __name__ == "__main__":
    main()
