
import json
import sqlite3
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
DATABASE_PATH = BASE_DIR / "inventory.db"


def get_connection():
    connection = sqlite3.connect(DATABASE_PATH)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    return connection


def initialize_database():
    with get_connection() as connection:

        connection.execute("""
            CREATE TABLE IF NOT EXISTS inventory (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                batch_id TEXT UNIQUE NOT NULL,
                product_code TEXT,
                product_name TEXT NOT NULL,
                branch TEXT NOT NULL,
                quantity INTEGER NOT NULL CHECK (quantity >= 0),
                days_left INTEGER NOT NULL,
                unit_cost REAL NOT NULL CHECK (unit_cost >= 0),
                selling_price REAL NOT NULL CHECK (selling_price >= 0)
            )
        """)

        inventory_columns = {
            row["name"] for row in connection.execute(
                "PRAGMA table_info(inventory)"
            ).fetchall()
        }

        inventory_migrations = {
            "product_code": "TEXT",
            "branch_id": "TEXT DEFAULT ''",
            "manufacture_date": "TEXT DEFAULT ''",
            "expiry_date": "TEXT DEFAULT ''",
            "shelf_life_days": "INTEGER DEFAULT 0",
            "supplier_name": "TEXT DEFAULT ''",
            "return_accepted": "INTEGER DEFAULT 1",
            "return_recovery_rate": "REAL DEFAULT 0.50",
            "transfer_eligible": "INTEGER DEFAULT 1",
            "condition_status": "TEXT DEFAULT 'Good'",
            "is_demo": "INTEGER DEFAULT 0",
        }

        for column, definition in inventory_migrations.items():
            if column not in inventory_columns:
                connection.execute(
                    f"ALTER TABLE inventory ADD COLUMN {column} {definition}"
                )

        connection.execute("""
            CREATE TABLE IF NOT EXISTS sales (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                product_name TEXT NOT NULL,
                branch TEXT NOT NULL,
                sale_date TEXT NOT NULL,
                units_sold INTEGER NOT NULL CHECK (units_sold >= 0)
            )
        """)

        sales_columns = {
            row["name"] for row in connection.execute(
                "PRAGMA table_info(sales)"
            ).fetchall()
        }

        sales_migrations = {
            "product_code": "TEXT DEFAULT ''",
            "is_demo": "INTEGER DEFAULT 0",
        }

        for column, definition in sales_migrations.items():
            if column not in sales_columns:
                connection.execute(
                    f"ALTER TABLE sales ADD COLUMN {column} {definition}"
                )

        connection.execute("""
            CREATE TABLE IF NOT EXISTS transfer_requests (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                batch_id TEXT NOT NULL,
                source_branch TEXT NOT NULL,
                destination_branch TEXT NOT NULL,
                quantity INTEGER NOT NULL CHECK (quantity > 0),
                transport_cost REAL NOT NULL DEFAULT 0
                    CHECK (transport_cost >= 0),
                status TEXT NOT NULL DEFAULT 'Pending'
                    CHECK (status IN ('Pending', 'Approved', 'Rejected')),
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            )
        """)

        connection.execute("""
            CREATE TABLE IF NOT EXISTS admin_instructions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                batch_id TEXT,
                product TEXT,
                branch TEXT,
                quantity INTEGER,
                action TEXT,
                selling_price REAL,
                destination TEXT,
                instruction TEXT,
                status TEXT DEFAULT 'Pending',
                created_at TEXT DEFAULT CURRENT_TIMESTAMP
            )
        """)

        connection.execute("""
            CREATE TABLE IF NOT EXISTS recovery_decisions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                batch_id TEXT NOT NULL,
                product_name TEXT NOT NULL,
                source_branch TEXT NOT NULL,
                destination_branch TEXT,
                quantity INTEGER NOT NULL,
                action TEXT NOT NULL,
                selling_price REAL,
                expected_recovery REAL DEFAULT 0,
                risk_score REAL DEFAULT 0,
                cvar_10 REAL DEFAULT 0,
                expected_expired_units REAL DEFAULT 0,
                admin_username TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'Approved',
                created_at TEXT DEFAULT CURRENT_TIMESTAMP
            )
        """)

        connection.execute("""
            CREATE TABLE IF NOT EXISTS notifications (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                decision_id INTEGER NOT NULL,
                batch_id TEXT NOT NULL,
                target_branch TEXT NOT NULL,
                notification_type TEXT NOT NULL,
                message TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'Pending'
                    CHECK (
                        status IN (
                            'Pending',
                            'Accepted',
                            'In Progress',
                            'Completed',
                            'Rejected'
                        )
                    ),
                created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                updated_at TEXT DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (decision_id)
                    REFERENCES recovery_decisions(id)
            )
        """)

        recovery_columns = {
            row["name"] for row in connection.execute(
                "PRAGMA table_info(recovery_decisions)"
            ).fetchall()
        }

        recovery_migrations = {
            "destination_branch": "TEXT",
            "selling_price": "REAL",
            "expected_recovery": "REAL DEFAULT 0",
            "risk_score": "REAL DEFAULT 0",
            "cvar_10": "REAL DEFAULT 0",
            "expected_expired_units": "REAL DEFAULT 0",
            "admin_username": "TEXT",
            "status": "TEXT NOT NULL DEFAULT 'Approved'",
            "created_at": "TEXT",
            "allocation_breakdown": "TEXT DEFAULT ''",
            "inventory_applied": "INTEGER DEFAULT 0",
        }

        for column, definition in recovery_migrations.items():
            if column not in recovery_columns:
                connection.execute(
                    f"ALTER TABLE recovery_decisions "
                    f"ADD COLUMN {column} {definition}"
                )

        notification_columns = {
            row["name"] for row in connection.execute(
                "PRAGMA table_info(notifications)"
            ).fetchall()
        }

        notification_migrations = {
            "decision_id": "INTEGER",
            "batch_id": "TEXT",
            "target_branch": "TEXT",
            "notification_type": "TEXT",
            "message": "TEXT",
            "status": "TEXT DEFAULT 'Pending'",
            "created_at": "TEXT",
            "updated_at": "TEXT",
            "transfer_request_id": "INTEGER"
        }

        for column, definition in notification_migrations.items():
            if column not in notification_columns:
                connection.execute(
                    f"ALTER TABLE notifications "
                    f"ADD COLUMN {column} {definition}"
                )

        transfer_columns = {
            row["name"] for row in connection.execute(
                "PRAGMA table_info(transfer_requests)"
            ).fetchall()
        }

        transfer_migrations = {
            "product_code": "TEXT DEFAULT ''",
            "product_name": "TEXT DEFAULT ''",
            "reason": "TEXT DEFAULT ''"
        }

        for column, definition in transfer_migrations.items():
            if column not in transfer_columns:
                connection.execute(
                    f"ALTER TABLE transfer_requests "
                    f"ADD COLUMN {column} {definition}"
                )


def add_inventory_item(
    batch_id,
    product_name,
    branch,
    quantity,
    days_left,
    unit_cost,
    selling_price,
    product_code=None,
    branch_id="",
    manufacture_date="",
    expiry_date="",
    shelf_life_days=0,
    supplier_name="",
    return_accepted=1,
    return_recovery_rate=0.50,
    transfer_eligible=1,
    condition_status="Good",
    is_demo=0,
):
    with get_connection() as connection:
        connection.execute("""
            INSERT INTO inventory (
                batch_id, product_code, product_name, branch,
                quantity, days_left, unit_cost, selling_price,
                branch_id, manufacture_date, expiry_date, shelf_life_days,
                supplier_name, return_accepted, return_recovery_rate,
                transfer_eligible, condition_status, is_demo
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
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
            int(shelf_life_days or 0),
            supplier_name,
            int(bool(return_accepted)),
            float(return_recovery_rate),
            int(bool(transfer_eligible)),
            condition_status or "Good",
            int(bool(is_demo)),
        ))


def get_all_inventory():
    with get_connection() as connection:
        rows = connection.execute(
            "SELECT * FROM inventory ORDER BY id DESC"
        ).fetchall()
        return [dict(row) for row in rows]


def get_inventory_by_branch(branch):
    with get_connection() as connection:
        rows = connection.execute("""
            SELECT *
            FROM inventory
            WHERE branch = ?
            ORDER BY id DESC
        """, (branch,)).fetchall()
        return [dict(row) for row in rows]


def add_sales_record(
    product_name,
    branch,
    sale_date,
    units_sold,
    product_code="",
    is_demo=0,
):
    with get_connection() as connection:
        connection.execute("""
            INSERT INTO sales (
                product_name, branch, sale_date, units_sold, product_code, is_demo
            )
            VALUES (?, ?, ?, ?, ?, ?)
        """, (product_name, branch, sale_date, units_sold, product_code, int(bool(is_demo))))


def get_all_sales():
    with get_connection() as connection:
        rows = connection.execute("""
            SELECT *
            FROM sales
            ORDER BY sale_date DESC
        """).fetchall()
        return [dict(row) for row in rows]


def create_transfer_request(
    batch_id,
    source_branch,
    destination_branch,
    quantity,
    transport_cost=0.0,
    product_code="",
    product_name="",
    reason=""
):
    with get_connection() as connection:
        cursor = connection.execute("""
            INSERT INTO transfer_requests (
                batch_id, product_code, product_name, source_branch,
                destination_branch, quantity, transport_cost, reason
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            batch_id,
            product_code,
            product_name,
            source_branch,
            destination_branch,
            quantity,
            transport_cost,
            reason
        ))
        return cursor.lastrowid


def get_all_transfer_requests():
    with get_connection() as connection:
        rows = connection.execute("""
            SELECT *
            FROM transfer_requests
            ORDER BY id DESC
        """).fetchall()
        return [dict(row) for row in rows]


def update_transfer_request_status(
    request_id,
    status,
    destination_branch=None,
    admin_username="admin"
):
    allowed_statuses = ["Pending", "Approved", "Rejected"]
    if status not in allowed_statuses:
        raise ValueError("Invalid transfer request status")

    with get_connection() as connection:
        row = connection.execute(
            "SELECT * FROM transfer_requests WHERE id = ?",
            (request_id,)
        ).fetchone()
        if not row:
            raise ValueError("Transfer request not found")

        if destination_branch is not None:
            connection.execute("""
                UPDATE transfer_requests
                SET status = ?,
                    destination_branch = ?
                WHERE id = ?
            """, (status, destination_branch, request_id))
            final_destination = destination_branch
        else:
            connection.execute("""
                UPDATE transfer_requests
                SET status = ?
                WHERE id = ?
            """, (status, request_id))
            final_destination = row["destination_branch"]

        if status == "Approved":
            if not final_destination:
                raise ValueError("Destination branch is required to approve transfer")

            batch_id = row["batch_id"]
            source_branch = row["source_branch"]
            quantity = int(row["quantity"])
            product_code = (row["product_code"] or "").strip() if "product_code" in row.keys() else ""
            product_name = (row["product_name"] or "").strip() if "product_name" in row.keys() else ""

            if not product_name:
                inv_row = connection.execute(
                    "SELECT product_name, product_code FROM inventory WHERE batch_id = ?",
                    (batch_id,)
                ).fetchone()
                if inv_row:
                    product_name = inv_row["product_name"] or batch_id
                    if not product_code:
                        product_code = inv_row["product_code"] or ""
                else:
                    product_name = batch_id

            product_label = f"{product_name} ({product_code})" if product_code else product_name

            decision_cursor = connection.execute("""
                INSERT INTO recovery_decisions (
                    batch_id, product_name, source_branch,
                    destination_branch, quantity, action,
                    selling_price, expected_recovery, risk_score,
                    cvar_10, expected_expired_units, admin_username, status
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                batch_id,
                product_name,
                source_branch,
                final_destination,
                quantity,
                "Transportation",
                None,
                0.0,
                0.0,
                0.0,
                0.0,
                admin_username,
                "Transfer Approved"
            ))
            decision_id = decision_cursor.lastrowid

            source_message = (
                f"Transfer Request TR-{request_id:03d} approved: "
                f"Prepare {quantity} units of {product_label} (Batch {batch_id}) "
                f"for transfer to {final_destination}."
            )
            destination_message = (
                f"Incoming Transfer Request TR-{request_id:03d} approved: "
                f"{quantity} units of {product_label} (Batch {batch_id}) "
                f"will be transferred from {source_branch}. "
                f"Prepare to receive and confirm the stock."
            )

            connection.execute("""
                INSERT INTO notifications (
                    decision_id, batch_id, target_branch,
                    notification_type, message, transfer_request_id
                )
                VALUES (?, ?, ?, ?, ?, ?)
            """, (
                decision_id,
                batch_id,
                source_branch,
                "Source Branch",
                source_message,
                request_id
            ))

            connection.execute("""
                INSERT INTO notifications (
                    decision_id, batch_id, target_branch,
                    notification_type, message, transfer_request_id
                )
                VALUES (?, ?, ?, ?, ?, ?)
            """, (
                decision_id,
                batch_id,
                final_destination,
                "Destination Branch",
                destination_message,
                request_id
            ))


def create_recovery_decision(
    batch_id,
    product_name,
    source_branch,
    destination_branch,
    quantity,
    action,
    selling_price,
    expected_recovery,
    risk_score,
    cvar_10,
    expected_expired_units,
    admin_username
):
    with get_connection() as connection:
        cursor = connection.execute("""
            INSERT INTO recovery_decisions (
                batch_id, product_name, source_branch,
                destination_branch, quantity, action,
                selling_price, expected_recovery, risk_score,
                cvar_10, expected_expired_units, admin_username
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            batch_id, product_name, source_branch,
            destination_branch, quantity, action,
            selling_price, expected_recovery, risk_score,
            cvar_10, expected_expired_units, admin_username
        ))
        return cursor.lastrowid


def create_notification(
    decision_id,
    batch_id,
    target_branch,
    notification_type,
    message
):
    with get_connection() as connection:
        cursor = connection.execute("""
            INSERT INTO notifications (
                decision_id, batch_id, target_branch,
                notification_type, message
            )
            VALUES (?, ?, ?, ?, ?)
        """, (
            decision_id, batch_id, target_branch,
            notification_type, message
        ))
        return cursor.lastrowid


BRANCH_NAME_TO_ID = {
    "Hampankatta": "BR001",
    "Kadri": "BR002",
    "Bejai": "BR003",
    "Kankanady": "BR004",
    "Urwa": "BR005",
}


def _deduct_source_stock(connection, batch_id, source_branch, deduct_qty):
    """Deduct stock safely from a branch batch without dropping below zero."""
    qty_to_remove = max(0, int(deduct_qty))
    if qty_to_remove <= 0:
        return 0
    row = connection.execute(
        "SELECT id, quantity FROM inventory WHERE batch_id = ? AND branch = ?",
        (batch_id, source_branch),
    ).fetchone()
    if not row:
        row = connection.execute(
            "SELECT id, quantity FROM inventory WHERE batch_id = ?",
            (batch_id,),
        ).fetchone()
    if not row:
        return 0
    actual_deduct = min(int(row["quantity"]), qty_to_remove)
    if actual_deduct > 0:
        connection.execute(
            "UPDATE inventory SET quantity = quantity - ? WHERE id = ?",
            (actual_deduct, row["id"]),
        )
    return actual_deduct


def _transfer_stock(connection, batch_id, source_branch, destination_branch, transfer_qty):
    """Transfer units from source batch to destination branch preserving batch metadata."""
    qty_req = max(0, int(transfer_qty))
    if qty_req <= 0 or not destination_branch or destination_branch == source_branch:
        return 0

    src = connection.execute(
        "SELECT * FROM inventory WHERE batch_id = ? AND branch = ?",
        (batch_id, source_branch),
    ).fetchone()
    if not src:
        return 0

    actual_qty = min(int(src["quantity"]), qty_req)
    if actual_qty <= 0:
        return 0

    connection.execute(
        "UPDATE inventory SET quantity = quantity - ? WHERE id = ?",
        (actual_qty, src["id"]),
    )

    dest_branch_id = BRANCH_NAME_TO_ID.get(destination_branch, "")
    dest_tag = f"{batch_id}-TRF-{dest_branch_id or destination_branch[:3].upper()}"
    existing_dest = connection.execute(
        "SELECT id FROM inventory WHERE batch_id = ? AND branch = ?",
        (dest_tag, destination_branch),
    ).fetchone()

    if existing_dest:
        connection.execute(
            "UPDATE inventory SET quantity = quantity + ? WHERE id = ?",
            (actual_qty, existing_dest["id"]),
        )
    else:
        src_keys = src.keys()
        connection.execute("""
            INSERT INTO inventory (
                batch_id, product_code, product_name, branch,
                quantity, days_left, unit_cost, selling_price,
                branch_id, manufacture_date, expiry_date, shelf_life_days,
                supplier_name, return_accepted, return_recovery_rate,
                transfer_eligible, condition_status, is_demo
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            dest_tag,
            src["product_code"],
            src["product_name"],
            destination_branch,
            actual_qty,
            src["days_left"],
            src["unit_cost"],
            src["selling_price"],
            dest_branch_id,
            src["manufacture_date"] if "manufacture_date" in src_keys else "",
            src["expiry_date"] if "expiry_date" in src_keys else "",
            src["shelf_life_days"] if "shelf_life_days" in src_keys else 0,
            src["supplier_name"] if "supplier_name" in src_keys else "",
            src["return_accepted"] if "return_accepted" in src_keys else 1,
            src["return_recovery_rate"] if "return_recovery_rate" in src_keys else 0.50,
            src["transfer_eligible"] if "transfer_eligible" in src_keys else 1,
            src["condition_status"] if "condition_status" in src_keys else "Good",
            src["is_demo"] if "is_demo" in src_keys else 0,
        ))

    return actual_qty


def approve_recovery_decision(
    batch_id,
    product_name,
    source_branch,
    destination_branch,
    quantity,
    action,
    selling_price,
    expected_recovery,
    risk_score,
    cvar_10,
    expected_expired_units,
    admin_username,
    allocation_breakdown=None,
):
    valid_actions = [
        "Keep",
        "Markdown",
        "Transportation",
        "Distributor Return",
        "No Feasible Recovery",
        "Partial Allocation",
    ]

    if action not in valid_actions:
        raise ValueError("Invalid recovery action")

    alloc_dict = {}
    if isinstance(allocation_breakdown, dict):
        alloc_dict = {str(k): int(v) for k, v in allocation_breakdown.items() if int(v) > 0}
    elif isinstance(allocation_breakdown, str) and allocation_breakdown.strip():
        alloc_dict = {str(k): int(v) for k, v in json.loads(allocation_breakdown).items() if int(v) > 0}

    alloc_json = json.dumps(alloc_dict) if alloc_dict else ""
    transfer_qty = int(alloc_dict.get("Transportation", 0)) if action == "Partial Allocation" else (int(quantity) if action == "Transportation" else 0)

    if action == "Transportation" or (action == "Partial Allocation" and transfer_qty > 0):
        if not destination_branch:
            raise ValueError("Destination branch is required")
        if destination_branch == source_branch:
            raise ValueError("Destination cannot be the source branch")

    with get_connection() as connection:
        inventory_applied = 0
        if action in ("Distributor Return", "No Feasible Recovery"):
            _deduct_source_stock(connection, batch_id, source_branch, quantity)
            inventory_applied = 1
        elif action == "Keep" or action == "Markdown":
            inventory_applied = 1
        elif action == "Partial Allocation":
            immediate_deduct = (
                int(alloc_dict.get("Distributor Return", 0))
                + int(alloc_dict.get("No Feasible Recovery", 0))
                + int(alloc_dict.get("Unallocated", 0))
            )
            if immediate_deduct > 0:
                _deduct_source_stock(connection, batch_id, source_branch, immediate_deduct)
            if transfer_qty <= 0:
                inventory_applied = 1

        cursor = connection.execute("""
            INSERT INTO recovery_decisions (
                batch_id, product_name, source_branch,
                destination_branch, quantity, action,
                selling_price, expected_recovery, risk_score,
                cvar_10, expected_expired_units, admin_username,
                allocation_breakdown, inventory_applied
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            batch_id, product_name, source_branch,
            destination_branch, quantity, action,
            selling_price, expected_recovery, risk_score,
            cvar_10, expected_expired_units, admin_username,
            alloc_json, inventory_applied,
        ))

        decision_id = cursor.lastrowid

        if action == "Keep":
            message = (
                f"Admin approved KEEP for {product_name}. "
                f"Batch: {batch_id}. Sell {quantity} units "
                f"at ₹{selling_price}."
            )
        elif action == "Markdown":
            message = (
                f"Admin approved MARKDOWN for {product_name}. "
                f"Batch: {batch_id}. Sell {quantity} units "
                f"at ₹{selling_price}."
            )
        elif action == "Transportation":
            message = (
                f"Prepare {quantity} units of {product_name} "
                f"from batch {batch_id} for transfer to "
                f"{destination_branch}."
            )
        elif action == "Distributor Return":
            message = (
                f"Prepare {quantity} units of {product_name} "
                f"from batch {batch_id} for distributor return."
            )
        elif action == "No Feasible Recovery":
            message = (
                f"Admin recorded DISPOSITION / WRITE-OFF for {product_name} "
                f"(Batch {batch_id}, {quantity} units): No feasible recovery action."
            )
        else:
            split_parts = ", ".join(f"{act}: {cnt}" for act, cnt in alloc_dict.items())
            dest_note = f" (Transfer destination: {destination_branch})" if transfer_qty > 0 and destination_branch else ""
            message = (
                f"Admin approved PARTIAL ALLOCATION for {product_name} "
                f"(Batch {batch_id}, {quantity} units): {split_parts}{dest_note}."
            )

        connection.execute("""
            INSERT INTO notifications (
                decision_id, batch_id, target_branch,
                notification_type, message
            )
            VALUES (?, ?, ?, ?, ?)
        """, (
            decision_id, batch_id, source_branch,
            "Source Branch", message
        ))

        if transfer_qty > 0 and destination_branch:
            destination_message = (
                f"Incoming stock notification: {transfer_qty} units "
                f"of {product_name}, batch {batch_id}, "
                f"will be transferred from {source_branch}. "
                f"Prepare to receive and confirm the stock."
            )

            connection.execute("""
                INSERT INTO notifications (
                    decision_id, batch_id, target_branch,
                    notification_type, message
                )
                VALUES (?, ?, ?, ?, ?)
            """, (
                decision_id, batch_id, destination_branch,
                "Destination Branch", destination_message
            ))

        return decision_id


def get_recovery_decisions():
    with get_connection() as connection:
        rows = connection.execute("""
            SELECT *
            FROM recovery_decisions
            ORDER BY id DESC
        """).fetchall()
        return [dict(row) for row in rows]


def get_notifications_for_branch(branch):
    with get_connection() as connection:
        rows = connection.execute("""
            SELECT *
            FROM notifications
            WHERE target_branch = ?
            ORDER BY id DESC
        """, (branch,)).fetchall()
        return [dict(row) for row in rows]


def get_all_notifications():
    with get_connection() as connection:
        rows = connection.execute("""
            SELECT *
            FROM notifications
            ORDER BY id DESC
        """).fetchall()
        return [dict(row) for row in rows]


def update_notification_status(notification_id, status):
    allowed_statuses = [
        "Pending",
        "Accepted",
        "In Progress",
        "Completed",
        "Rejected"
    ]

    if status not in allowed_statuses:
        raise ValueError("Invalid notification status")

    with get_connection() as connection:
        notif = connection.execute(
            "SELECT * FROM notifications WHERE id = ?",
            (notification_id,),
        ).fetchone()
        if not notif:
            raise ValueError("Notification not found")

        connection.execute("""
            UPDATE notifications
            SET status = ?,
                updated_at = CURRENT_TIMESTAMP
            WHERE id = ?
        """, (status, notification_id))

        if status == "Completed" and notif["decision_id"]:
            decision = connection.execute(
                "SELECT * FROM recovery_decisions WHERE id = ?",
                (notif["decision_id"],),
            ).fetchone()
            if decision:
                dec_keys = decision.keys()
                applied = int(decision["inventory_applied"]) if "inventory_applied" in dec_keys and decision["inventory_applied"] is not None else 0
                if applied == 0:
                    action_name = decision["action"]
                    dest_branch = decision["destination_branch"]
                    transfer_qty = 0
                    if action_name == "Transportation":
                        transfer_qty = int(decision["quantity"])
                    elif action_name == "Partial Allocation":
                        raw_alloc = decision["allocation_breakdown"] if "allocation_breakdown" in dec_keys else ""
                        if raw_alloc:
                            transfer_qty = int(json.loads(raw_alloc).get("Transportation", 0))
                    if transfer_qty > 0 and dest_branch:
                        _transfer_stock(
                            connection,
                            decision["batch_id"],
                            decision["source_branch"],
                            dest_branch,
                            transfer_qty,
                        )
                        connection.execute(
                            "UPDATE recovery_decisions SET inventory_applied = 1 WHERE id = ?",
                            (decision["id"],),
                        )


def create_admin_instruction_table():
    initialize_database()


def send_admin_instruction(
    batch_id,
    product,
    branch,
    quantity,
    action,
    selling_price,
    destination,
    instruction
):
    with get_connection() as connection:
        connection.execute("""
            INSERT INTO admin_instructions (
                batch_id, product, branch, quantity,
                action, selling_price, destination, instruction
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            str(batch_id), product, branch, quantity,
            action, selling_price, destination, instruction
        ))


def get_admin_instructions(branch=None):
    with get_connection() as connection:
        if branch:
            rows = connection.execute("""
                SELECT *
                FROM admin_instructions
                WHERE branch = ?
                ORDER BY id DESC
            """, (branch,)).fetchall()
        else:
            rows = connection.execute("""
                SELECT *
                FROM admin_instructions
                ORDER BY id DESC
            """).fetchall()

        return [dict(row) for row in rows]


def update_admin_instruction_status(instruction_id, status):
    with get_connection() as connection:
        connection.execute("""
            UPDATE admin_instructions
            SET status = ?
            WHERE id = ?
        """, (status, instruction_id))


if __name__ == "__main__":
    initialize_database()
    print("Database initialized successfully!")
    print(f"Database location: {DATABASE_PATH}")
