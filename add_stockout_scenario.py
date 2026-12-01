
import csv
import sqlite3
from pathlib import Path
from datetime import date, timedelta

BASE = Path(__file__).resolve().parent
CSV_FILE = BASE / "real_inventory.csv"
DB_FILE = BASE / "backend" / "inventory.db"

PRODUCT_NAME = "Britannia Good Day Butter Cookies 600g"

branches = [
    ("BR001", "Hampankatta", 0, 12, 50, 4.2),
    ("BR002", "Kadri",       0, 12, 50, 4.2),
    ("BR003", "Bejai",      85, 12, 100, 1.0),
    ("BR004", "Kankanady",  70, 15, 100, 1.0),
    ("BR005", "Urwa",      60, 18, 100, 1.0),
]

manufacture_date = date(2026, 5, 1)
received_date = date(2026, 11, 1)

# Read CSV and determine the next unused product code.
with open(CSV_FILE, newline="", encoding="utf-8-sig") as f:
    reader = csv.DictReader(f)
    fieldnames = reader.fieldnames
    rows = list(reader)

existing_codes = {
    row["Product ID"].strip() for row in rows
}

numbers = [
    int(code.replace("PROD", ""))
    for code in existing_codes
    if code.startswith("PROD") and code[4:].isdigit()
]

next_number = max(numbers, default=0) + 1
product_code = "PROD022"

# Prepare all five branch records.
new_rows = []

for branch_id, branch_name, stock, days_left, received_qty, sales_rate in branches:
    expiry_date = date.today() + timedelta(days=days_left)

    new_rows.append({
        "Product ID": product_code,
        "Product Name": PRODUCT_NAME,
        "Branch ID": branch_id,
        "Branch Name": branch_name,
        "Manufacture Date": manufacture_date.strftime("%d-%m-%Y"),
        "Expiry Date": expiry_date.strftime("%d-%m-%Y"),
        "Branch Received Date": received_date.strftime("%d-%m-%Y"),
        "Days Left to Expire": days_left,
        "Quantity Received": received_qty,
        "Units Sold per Day": sales_rate,
        "Current Stock": stock,
        "Unit Cost (INR)": 35,
        "Selling Price (INR)": 50,
        "Original MRP (INR)": 60,
        "Shelf Life (Days)": (expiry_date - manufacture_date).days,
    })

# Check both sources before making changes.
connection = sqlite3.connect(DB_FILE)

try:
    csv_has_product = any(
        row["Product ID"].strip() == product_code
        for row in rows
    )

    db_has_product = connection.execute(
        "SELECT COUNT(*) FROM inventory WHERE product_code = ?",
        (product_code,)
    ).fetchone()[0]

    if csv_has_product or db_has_product:
        raise RuntimeError(
            "Product code already exists. No changes made."
        )

    db_rows = []

    for row in new_rows:
        batch_id = (
            f"BATCH-{product_code}-{row['Branch ID']}"
        )

        db_rows.append((
            batch_id,
            product_code,
            PRODUCT_NAME,
            row["Branch Name"],
            row["Current Stock"],
            row["Days Left to Expire"],
            row["Unit Cost (INR)"],
            row["Selling Price (INR)"],
            row["Branch ID"],
            row["Manufacture Date"],
            row["Expiry Date"],
            row["Branch Received Date"],
            row["Quantity Received"],
            row["Units Sold per Day"],
            row["Original MRP (INR)"],
            row["Shelf Life (Days)"],
        ))

    connection.executemany("""
        INSERT INTO inventory (
            batch_id, product_code, product_name, branch,
            quantity, days_left, unit_cost, selling_price,
            branch_id, manufacture_date, expiry_date,
            branch_received_date, quantity_received,
            units_sold_per_day, original_mrp, shelf_life_days
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    """, db_rows)

    connection.commit()

    with open(CSV_FILE, "a", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writerows(new_rows)

    print("SUCCESS! Product added to CSV and database.")
    print("Product:", PRODUCT_NAME)
    print("Product Code:", product_code)
    print("New branch records:", len(new_rows))

except Exception:
    connection.rollback()
    raise

finally:
    connection.close()
