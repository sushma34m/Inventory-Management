
import sqlite3
import shutil
from pathlib import Path
from datetime import datetime, date

import pandas as pd

from backend.database import initialize_database, get_connection


BASE_DIR = Path(__file__).resolve().parent
CSV_PATH = BASE_DIR / "real_inventory.csv"
DATABASE_PATH = BASE_DIR / "backend" / "inventory.db"
BACKUP_DIR = BASE_DIR / "backup_before_real_inventory"


EXPECTED_BRANCHES = {
    "Hampankatta",
    "Kadri",
    "Bejai",
    "Kankanady",
    "Urwa"
}

EXPECTED_DUMMY_BATCHES = {
    "B1001", "B1002", "B1003", "B1004", "B1005",
    "B1006", "B1007", "B1008", "B1009", "B1010"
}

TEST_SALES = [
    ("Biscuits", "Hampankatta", "2026-11-20", 5),
    ("Biscuits", "Hampankatta", "2026-11-21", 7),
    ("Bread", "Hampankatta", "2026-11-22", 3),
    ("Biscuits", "Hampankatta", "2026-11-23", 4),
    ("Bread", "Hampankatta", "2026-11-24", 6),
]

REQUIRED_COLUMNS = [
    "Product ID",
    "Product Name",
    "Branch ID",
    "Branch Name",
    "Manufacture Date",
    "Expiry Date",
    "Branch Received Date",
    "Quantity Received",
    "Units Sold per Day",
    "Current Stock",
    "Unit Cost (INR)",
    "Selling Price (INR)",
    "Original MRP (INR)",
    "Shelf Life (Days)"
]


def parse_date(value):
    return datetime.strptime(str(value).strip(), "%d-%m-%Y").date()


def main():
    print("\nStarting real inventory import...\n")

    if not CSV_PATH.exists():
        raise FileNotFoundError(
            f"CSV file not found: {CSV_PATH}"
        )

    initialize_database()

    df = pd.read_csv(CSV_PATH)

    missing_columns = [
        col for col in REQUIRED_COLUMNS if col not in df.columns
    ]

    if missing_columns:
        raise ValueError(f"Missing CSV columns: {missing_columns}")

    if len(df) != 100:
        raise ValueError(
            f"Expected 100 records, but found {len(df)}."
        )

    if df[REQUIRED_COLUMNS].isnull().any().any():
        raise ValueError("CSV contains missing required values.")

    branches = set(df["Branch Name"].astype(str).str.strip())

    if branches != EXPECTED_BRANCHES:
        raise ValueError(
            f"Unexpected branch names: {branches}"
        )

    if df.duplicated(subset=["Product ID", "Branch ID"]).any():
        raise ValueError(
            "Duplicate Product ID and Branch ID combinations found."
        )

    # Prepare all records before changing the database.
    records = []
    today = date.today()

    for _, row in df.iterrows():
        product_id = str(row["Product ID"]).strip()
        branch_id = str(row["Branch ID"]).strip()
        product_name = str(row["Product Name"]).strip()
        branch_name = str(row["Branch Name"]).strip()

        manufacture_date = parse_date(row["Manufacture Date"])
        expiry_date = parse_date(row["Expiry Date"])
        received_date = parse_date(row["Branch Received Date"])

        days_left = (expiry_date - today).days

        batch_id = f"BATCH-{product_id}-{branch_id}"

        records.append((
            batch_id,
            product_id,
            product_name,
            branch_name,
            int(row["Current Stock"]),
            days_left,
            float(row["Unit Cost (INR)"]),
            float(row["Selling Price (INR)"]),
            branch_id,
            manufacture_date.isoformat(),
            expiry_date.isoformat(),
            received_date.isoformat(),
            int(row["Quantity Received"]),
            float(row["Units Sold per Day"]),
            float(row["Original MRP (INR)"]),
            int(row["Shelf Life (Days)"])
        ))

    # Confirm that the current inventory contains only the
    # 10 dummy records we previously inspected.
    with get_connection() as connection:
        existing_batches = {
            row["batch_id"]
            for row in connection.execute(
                "SELECT batch_id FROM inventory"
            ).fetchall()
        }

        if existing_batches != EXPECTED_DUMMY_BATCHES:
            raise RuntimeError(
                "Existing inventory does not match the 10 "
                "expected dummy records. Import stopped safely."
            )

        # Confirm that exactly the five approved test sales exist.
        existing_sales = connection.execute("""
            SELECT product_name, branch, sale_date, units_sold
            FROM sales
        """).fetchall()

        actual_sales = [
            (
                row["product_name"],
                row["branch"],
                row["sale_date"],
                row["units_sold"]
            )
            for row in existing_sales
        ]

        if len(actual_sales) != 5 or set(actual_sales) != set(TEST_SALES):
            raise RuntimeError(
                "Sales records do not match the five approved "
                "test entries. Import stopped safely."
            )

    # Create a fresh backup before modifying anything.
    BACKUP_DIR.mkdir(exist_ok=True)

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    backup_path = BACKUP_DIR / f"inventory_before_import_{timestamp}.db"

    shutil.copy2(DATABASE_PATH, backup_path)

    print(f"Database backup created: {backup_path}")

    # Replace only the verified dummy inventory and test sales.
    with get_connection() as connection:

        connection.execute("DELETE FROM inventory")

        for product, branch, sale_date, units in TEST_SALES:
            cursor = connection.execute("""
                DELETE FROM sales
                WHERE product_name = ?
                  AND branch = ?
                  AND sale_date = ?
                  AND units_sold = ?
            """, (product, branch, sale_date, units))

            if cursor.rowcount != 1:
                raise RuntimeError(
                    f"Could not safely remove test sale: {sale_date}"
                )

        connection.executemany("""
            INSERT INTO inventory (
                batch_id,
                product_code,
                product_name,
                branch,
                quantity,
                days_left,
                unit_cost,
                selling_price,
                branch_id,
                manufacture_date,
                expiry_date,
                branch_received_date,
                quantity_received,
                units_sold_per_day,
                original_mrp,
                shelf_life_days
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, records)

    # Verify the import.
    with get_connection() as connection:
        inventory_count = connection.execute(
            "SELECT COUNT(*) FROM inventory"
        ).fetchone()[0]

        sales_count = connection.execute(
            "SELECT COUNT(*) FROM sales"
        ).fetchone()[0]

        branch_counts = connection.execute("""
            SELECT branch, COUNT(*)
            FROM inventory
            GROUP BY branch
            ORDER BY branch
        """).fetchall()

    if inventory_count != 100 or sales_count != 0:
        raise RuntimeError(
            "Final database verification failed."
        )

    print("\nIMPORT SUCCESSFUL!")
    print(f"Inventory records imported: {inventory_count}")
    print(f"Remaining sales records: {sales_count}")
    print("\nBranch-wise inventory:")

    for branch, count in branch_counts:
        print(f"{branch}: {count}")

    print("\nYour original database backup is preserved.")
    print("You can now continue with the application.")


if __name__ == "__main__":
    main()
