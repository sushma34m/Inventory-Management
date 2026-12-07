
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

        if "product_code" not in inventory_columns:
            connection.execute(
                "ALTER TABLE inventory ADD COLUMN product_code TEXT"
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
            "created_at": "TEXT"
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
    product_code=None
):
    with get_connection() as connection:
        connection.execute("""
            INSERT INTO inventory (
                batch_id, product_code, product_name, branch,
                quantity, days_left, unit_cost, selling_price
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            batch_id,
            product_code,
            product_name,
            branch,
            quantity,
            days_left,
            unit_cost,
            selling_price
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


def add_sales_record(product_name, branch, sale_date, units_sold):
    with get_connection() as connection:
        connection.execute("""
            INSERT INTO sales (
                product_name, branch, sale_date, units_sold
            )
            VALUES (?, ?, ?, ?)
        """, (product_name, branch, sale_date, units_sold))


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
    admin_username
):
    valid_actions = [
        "Keep",
        "Markdown",
        "Transportation",
        "Distributor Return"
    ]

    if action not in valid_actions:
        raise ValueError("Invalid recovery action")

    if action == "Transportation":
        if not destination_branch:
            raise ValueError("Destination branch is required")
        if destination_branch == source_branch:
            raise ValueError("Destination cannot be the source branch")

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
        else:
            message = (
                f"Prepare {quantity} units of {product_name} "
                f"from batch {batch_id} for distributor return."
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

        if action == "Transportation":
            destination_message = (
                f"Incoming stock notification: {quantity} units "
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
        connection.execute("""
            UPDATE notifications
            SET status = ?,
                updated_at = CURRENT_TIMESTAMP
            WHERE id = ?
        """, (status, notification_id))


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
