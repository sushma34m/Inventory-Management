import html
import json
import streamlit as st
import pandas as pd
import numpy as np
from backend.simulation import run_monte_carlo
from backend.transport import get_branch_route
from backend.database import (
    initialize_database,
    get_connection,
    add_inventory_item,
    get_all_inventory,
    get_inventory_by_branch,
    add_sales_record,
    get_all_sales,
    create_transfer_request,
    get_all_transfer_requests,
    update_transfer_request_status,
    approve_recovery_decision,
    get_recovery_decisions,
    get_notifications_for_branch,
    get_all_notifications,
    update_notification_status,
)
from ui_theme import (
    inject_custom_css,
    render_top_navbar,
    render_page_header,
    render_section_header,
    render_kpi_cards,
    render_strategy_cards,
    render_notification_stepper,
    action_badge_html,
    status_badge_html,
    urgency_label,
    build_sales_wave_chart,
    build_urgency_donut_chart,
    build_branch_summary_chart,
    build_branch_expiry_bubble_chart,
    build_strategy_mix_donut,
    build_recovery_risk_wave_chart,
    build_sold_unsold_chart,
    build_action_scores_chart,
    build_sell_through_gauge,
    build_whatif_comparison_chart,
    build_notification_status_chart,
    build_product_sales_history_chart,
)

st.set_page_config(
    page_title="Near-Expiry Inventory Recovery",
    layout="wide",
    initial_sidebar_state="collapsed",
)

BRANCHES = ["Hampankatta", "Kadri", "Bejai", "Kankanady", "Urwa"]

# Demo login credentials
USERS = {
    "admin": {"password": "Admin@123", "role": "admin", "branch": None},
    "manager1": {"password": "Branch@123", "role": "manager", "branch": "Hampankatta"},
    "manager2": {"password": "Branch@123", "role": "manager", "branch": "Kadri"},
    "manager3": {"password": "Branch@123", "role": "manager", "branch": "Bejai"},
    "manager4": {"password": "Branch@123", "role": "manager", "branch": "Kankanady"},
    "manager5": {"password": "Branch@123", "role": "manager", "branch": "Urwa"},
}

# Sample inventory: demonstration data
SAMPLE_INVENTORY = pd.DataFrame({
    "Batch ID": ["B1001", "B1002", "B1003", "B1004", "B1005",
                 "B1006", "B1007", "B1008", "B1009", "B1010"],
    "Product Code": ["P001", "P002", "P001", "P003", "P004", "P005", "P006", "P007", "P008", "P009"],
    "Product": ["Biscuits 200g", "Bread", "Biscuits", "Yogurt",
                "Juice", "Butter", "Cheese", "Cake", "Curd", "Snacks"],
    "Branch": ["Hampankatta", "Hampankatta", "Kadri", "Kadri", "Bejai",
               "Bejai", "Kankanady", "Kankanady", "Urwa", "Urwa"],
    "Quantity": [40, 25, 50, 30, 35, 20, 15, 18, 28, 45],
    "Days Left": [20, 1, 8, 3, 4, 6, 2, 1, 5, 9],
    "Unit Cost (₹)": [10, 20, 10, 18, 15, 40, 60, 25, 12, 8],
    "Selling Price (₹)": [15, 28, 15, 25, 22, 50, 75, 35, 18, 12],
})

# Sample sales records. Replace with actual store data when available.
SAMPLE_SALES = pd.DataFrame([
    ["2026-10-15", "Biscuits 200g", "Hampankatta", 8],
    ["2026-10-16", "Biscuits 200g", "Hampankatta", 10],
    ["2026-10-17", "Biscuits 200g", "Hampankatta", 9],
    ["2026-10-18", "Biscuits 200g", "Hampankatta", 11],
    ["2026-10-19", "Biscuits 200g", "Hampankatta", 10],
    ["2026-10-15", "Biscuits 200g", "Kadri", 15],
    ["2026-10-16", "Biscuits 200g", "Kadri", 16],
    ["2026-10-17", "Biscuits 200g", "Kadri", 14],
    ["2026-10-18", "Biscuits 200g", "Kadri", 17],
    ["2026-10-19", "Biscuits 200g", "Kadri", 16],
    ["2026-10-15", "Bread", "Hampankatta", 10],
    ["2026-10-16", "Bread", "Hampankatta", 12],
    ["2026-10-17", "Bread", "Hampankatta", 11],
    ["2026-10-15", "Biscuits", "Kadri", 8],
    ["2026-10-16", "Biscuits", "Kadri", 10],
    ["2026-10-17", "Biscuits", "Kadri", 9],
    ["2026-10-15", "Yogurt", "Kadri", 6],
    ["2026-10-16", "Yogurt", "Kadri", 7],
    ["2026-10-17", "Yogurt", "Kadri", 5],
    ["2026-10-15", "Juice", "Bejai", 8],
    ["2026-10-16", "Juice", "Bejai", 9],
    ["2026-10-17", "Juice", "Bejai", 7],
], columns=["Date", "Product", "Branch", "Units Sold"])


def _reload_db_state():
    """Reload inventory, batch metadata, sales, and transfer requests from SQLite."""
    db_inventory = get_all_inventory()
    if db_inventory:
        inventory_df = pd.DataFrame(db_inventory)
        batch_meta = {}
        for row in db_inventory:
            bid = str(row.get("batch_id", "")).strip()
            batch_meta[bid] = {
                "branch_id": row.get("branch_id", "") or "",
                "manufacture_date": row.get("manufacture_date", "") or "",
                "expiry_date": row.get("expiry_date", "") or "",
                "shelf_life_days": int(row.get("shelf_life_days") or 0),
                "supplier_name": row.get("supplier_name", "") or "",
                "return_accepted": bool(int(row["return_accepted"])) if row.get("return_accepted") is not None else True,
                "return_recovery_rate": float(row["return_recovery_rate"]) if row.get("return_recovery_rate") is not None else 0.50,
                "transfer_eligible": bool(int(row["transfer_eligible"])) if row.get("transfer_eligible") is not None else True,
                "condition_status": str(row.get("condition_status") or "Good"),
                "is_demo": bool(int(row["is_demo"])) if row.get("is_demo") is not None else False,
            }
        st.session_state.batch_meta = batch_meta

        inventory_df = inventory_df.rename(columns={
            "batch_id": "Batch ID",
            "product_code": "Product Code",
            "product_name": "Product",
            "branch": "Branch",
            "quantity": "Quantity",
            "days_left": "Days Left",
            "unit_cost": "Unit Cost (₹)",
            "selling_price": "Selling Price (₹)"
        })

        if "Product Code" not in inventory_df.columns:
            inventory_df["Product Code"] = ""

        inventory_df["Product Code"] = inventory_df["Product Code"].fillna("")

        st.session_state.inventory = inventory_df[
            [
                "Batch ID",
                "Product Code",
                "Product",
                "Branch",
                "Quantity",
                "Days Left",
                "Unit Cost (₹)",
                "Selling Price (₹)"
            ]
        ]
    else:
        st.session_state.batch_meta = {}
        st.session_state.inventory = SAMPLE_INVENTORY.copy()

    db_sales = get_all_sales()
    if db_sales:
        sales_df = pd.DataFrame(db_sales)
        sales_df = sales_df.rename(columns={
            "sale_date": "Date",
            "product_name": "Product",
            "branch": "Branch",
            "units_sold": "Units Sold"
        })
        name_to_code = {
            str(r["Product"]).strip().casefold(): str(r["Product Code"]).strip()
            for _, r in st.session_state.inventory.iterrows()
            if str(r.get("Product Code", "")).strip()
        }
        if "product_code" in sales_df.columns:
            sales_df["Product Code"] = sales_df["product_code"].fillna("").astype(str).str.strip()
        else:
            sales_df["Product Code"] = ""
        missing_code_mask = sales_df["Product Code"] == ""
        if missing_code_mask.any():
            sales_df.loc[missing_code_mask, "Product Code"] = (
                sales_df.loc[missing_code_mask, "Product"]
                .astype(str)
                .str.strip()
                .str.casefold()
                .map(name_to_code)
                .fillna("")
            )
        st.session_state.sales = sales_df[
            ["Date", "Product", "Product Code", "Branch", "Units Sold"]
        ]
    else:
        st.session_state.sales = SAMPLE_SALES.copy()

    st.session_state.transfer_requests = get_all_transfer_requests()


def initialise_data():
    initialize_database()

    if not st.session_state.get("inventory_migration_done", False):
        with get_connection() as connection:
            connection.execute("""
                DELETE FROM inventory
                WHERE batch_id = 'B1011'
                   OR LOWER(product_name) = 'milk'
            """)

        existing_items = get_all_inventory()

        existing_ids = {
            str(item["batch_id"]).strip().casefold()
            for item in existing_items
        }

        for _, item in SAMPLE_INVENTORY.iterrows():
            batch_id = str(item["Batch ID"])

            if batch_id.casefold() not in existing_ids:
                add_inventory_item(
                    batch_id=batch_id,
                    product_code=item["Product Code"],
                    product_name=item["Product"],
                    branch=item["Branch"],
                    quantity=int(item["Quantity"]),
                    days_left=int(item["Days Left"]),
                    unit_cost=float(item["Unit Cost (₹)"]),
                    selling_price=float(item["Selling Price (₹)"])
                )

        with get_connection() as connection:
            has_demo = connection.execute(
                "SELECT 1 FROM inventory WHERE is_demo = 1 LIMIT 1"
            ).fetchone()

        if not has_demo:
            from generate_demo_data import build_demo_dataset, sync_to_database

            demo_inv_rows, demo_sales_rows = build_demo_dataset()
            sync_to_database(demo_inv_rows, demo_sales_rows)

        st.session_state.inventory_migration_done = True

    if "inventory" not in st.session_state or "sales" not in st.session_state or "batch_meta" not in st.session_state:
        _reload_db_state()
    elif "transfer_requests" not in st.session_state:
        st.session_state.transfer_requests = get_all_transfer_requests()


def estimate_daily_sales(product, branch, sales):
    """Estimate daily sales using history or a clearly labelled fallback."""

    history = sales[
        (sales["Product"].astype(str).str.casefold() == str(product).casefold())
        & (sales["Branch"] == branch)
    ].copy()

    if not history.empty:
        history["Date"] = pd.to_datetime(history["Date"], errors="coerce")
        history["Units Sold"] = pd.to_numeric(
            history["Units Sold"], errors="coerce"
        ).fillna(0)

        latest_date = history["Date"].max()

        if pd.notna(latest_date):
            recent = history[
                (history["Date"] <= latest_date)
                & (history["Date"] > latest_date - pd.Timedelta(days=7))
            ]

            if not recent.empty:
                daily = recent.groupby("Date")["Units Sold"].sum().mean()
                return max(0.0, float(daily)), "Branch sales history"

    # Use the same product's history from other branches if available.
    other_branches = sales[
        sales["Product"].astype(str).str.casefold() == str(product).casefold()
    ].copy()

    if not other_branches.empty:
        other_branches["Date"] = pd.to_datetime(
            other_branches["Date"], errors="coerce"
        )
        other_branches["Units Sold"] = pd.to_numeric(
            other_branches["Units Sold"], errors="coerce"
        ).fillna(0)

        latest_date = other_branches["Date"].max()

        if pd.notna(latest_date):
            recent = other_branches[
                (other_branches["Date"] <= latest_date)
                & (other_branches["Date"] > latest_date - pd.Timedelta(days=7))
            ]

            if not recent.empty:
                per_branch = (
                    recent.groupby(["Branch", "Date"])["Units Sold"]
                    .sum()
                    .groupby("Branch")
                    .mean()
                )
                return max(0.0, float(per_branch.mean())), "Other-branch sales history"

    # Illustrative fallback rates, not actual measured demand.
    product_name = str(product).casefold()
    fallback_rates = {
        "bread": 5.0,
        "biscuit": 4.0,
        "snack": 4.0,
        "juice": 3.0,
        "yogurt": 3.0,
        "curd": 3.0,
        "cake": 2.0,
        "butter": 2.0,
        "cheese": 2.0,
    }

    for keyword, rate in fallback_rates.items():
        if keyword in product_name:
            return rate, "Illustrative product-category estimate"

    return 1.0, "Generic fallback estimate (1 unit/day)"


def select_best_destination(product, source, days_left, selling_price, sales, quantity=1):
    """Evaluate all candidate destination branches using sales demand and route transport economics."""
    best_feasible_dest = None
    best_feasible_demand = 0.0
    best_feasible_source = "No destination history"
    best_feasible_route = get_branch_route(source, source)
    best_net_value = float("-inf")

    fallback_dest = None
    fallback_demand = 0.0
    fallback_source = "No destination history"
    fallback_route = get_branch_route(source, source)

    for branch in BRANCHES:
        if branch == source:
            continue

        branch_demand, branch_demand_source = estimate_daily_sales(
            product, branch, sales
        )
        route = get_branch_route(source, branch)

        if branch_demand > fallback_demand:
            fallback_dest = branch
            fallback_demand = branch_demand
            fallback_source = branch_demand_source
            fallback_route = route

        sell_days = max(0, int(days_left) - int(route["transport_days"]))
        if sell_days > 0 and branch_demand > 0:
            est_sold = min(int(quantity), int(branch_demand * sell_days))
            trip_cost = route["distance_km"] * route["cost_per_km"] + route["handling_cost"]
            net_val = est_sold * float(selling_price) - trip_cost
            if net_val > best_net_value or (net_val == best_net_value and branch_demand > best_feasible_demand):
                best_net_value = net_val
                best_feasible_dest = branch
                best_feasible_demand = branch_demand
                best_feasible_source = branch_demand_source
                best_feasible_route = route

    if best_feasible_dest is not None:
        return best_feasible_dest, best_feasible_demand, best_feasible_source, best_feasible_route
    return fallback_dest, fallback_demand, fallback_source, fallback_route


def get_recommendations(inventory, sales, batch_meta=None):
    results = []
    if batch_meta is None:
        try:
            batch_meta = st.session_state.get("batch_meta", {})
        except Exception:
            batch_meta = {}

    if inventory.empty:
        return pd.DataFrame(results)

    is_damaged_mask = inventory["Batch ID"].astype(str).map(
        lambda bid: str((batch_meta or {}).get(bid, {}).get("condition_status", "Good")).strip().casefold() == "damaged"
    )
    at_risk = inventory[
        (inventory["Quantity"] > 0)
        & (inventory["Days Left"].between(-365, 30) | is_damaged_mask)
    ].copy()

    for _, batch in at_risk.iterrows():
        batch_id = str(batch["Batch ID"])
        product = str(batch["Product"])
        source = str(batch["Branch"])
        quantity = max(0, int(batch["Quantity"]))
        days_left = int(batch["Days Left"])
        unit_cost = max(0.0, float(batch["Unit Cost (₹)"]))
        selling_price = max(0.0, float(batch["Selling Price (₹)"]))

        meta = (batch_meta or {}).get(batch_id, {})
        return_accepted = bool(meta.get("return_accepted", True))
        return_recovery_rate = float(meta.get("return_recovery_rate", 0.50))
        transfer_eligible = bool(meta.get("transfer_eligible", True))
        condition_status = str(meta.get("condition_status", "Good") or "Good")

        source_demand, demand_source = estimate_daily_sales(
            product, source, sales
        )

        destination, destination_demand, destination_demand_source, route = select_best_destination(
            product=product,
            source=source,
            days_left=days_left,
            selling_price=selling_price,
            sales=sales,
            quantity=quantity,
        )

        report = run_monte_carlo(
            quantity=quantity,
            selling_price=selling_price,
            unit_cost=unit_cost,
            days_left=days_left,
            source_daily_demand=source_demand,
            destination_daily_demand=destination_demand if transfer_eligible else 0.0,
            distance_km=route["distance_km"] if route["distance_km"] > 0 else 5.0,
            cost_per_km=route["cost_per_km"] if route["cost_per_km"] > 0 else 12.0,
            handling_cost=route["handling_cost"] if route["handling_cost"] > 0 else 30.0,
            return_accepted=return_accepted,
            return_recovery_rate=return_recovery_rate,
            simulations=1000,
            seed=42,
            base_transport_days=route["transport_days"] if route["transport_days"] > 0 else None,
            transfer_eligible=transfer_eligible,
            condition_status=condition_status,
        )

        action_results = []

        for action, values in report["results"].items():
            if action == "Transportation" and (
                not transfer_eligible
                or destination is None
                or days_left <= max(1, int(route["transport_days"]))
            ):
                continue

            if values["feasibility_rate_percent"] <= 0:
                continue

            action_results.append({
                "Action": action,
                "Destination": (
                    destination if action == "Transportation" else
                    "Distributor" if action == "Distributor Return" else ""
                ),
                "Expected Recovery (₹)": values["average_recovery"],
                "CVaR 10% (₹)": values["cvar_10"],
                "Risk-Aware Score (₹)": values["risk_score"],
                "Expected Expired Units": values["expected_expired_units"],
                "Worst-Case Recovery (₹)": values["worst_case_recovery"],
                "Expected Units Sold": max(
                    0, quantity - values["expected_expired_units"]
                )
            })

        partial = report.get("partial_allocation") or {}
        alloc_map = partial.get("allocated_quantities", {})
        is_split = bool(partial.get("is_split")) and bool(partial.get("has_feasible_recovery"))

        best_single = (
            max(action_results, key=lambda action: action["Risk-Aware Score (₹)"])
            if action_results
            else None
        )

        active_alloc_counts = [
            int(alloc_map.get(act, 0))
            for act in ("Keep", "Transportation", "Markdown", "Distributor Return")
            if int(alloc_map.get(act, 0)) > 0
        ]
        meaningful_split = (
            len(active_alloc_counts) >= 3
            or (
                len(active_alloc_counts) == 2
                and min(active_alloc_counts) >= max(3, int(quantity * 0.25))
            )
        )

        use_split = (
            is_split
            and meaningful_split
            and (
                best_single is None
                or partial.get("risk_score", 0.0) > best_single["Risk-Aware Score (₹)"] * 1.05
            )
        )

        if use_split:
            split_dest = destination if alloc_map.get("Transportation", 0) > 0 and destination else ""
            split_row = {
                "Action": "Partial Allocation",
                "Destination": split_dest,
                "Expected Recovery (₹)": partial["average_recovery"],
                "CVaR 10% (₹)": partial["cvar_10"],
                "Risk-Aware Score (₹)": partial["risk_score"],
                "Expected Expired Units": partial["expected_expired_units"],
                "Worst-Case Recovery (₹)": partial["worst_case_recovery"],
                "Expected Units Sold": round(partial["expected_recovered_units"], 2),
            }
            action_results.append(split_row)
            best = split_row
            active_parts = [
                f"{act}: {int(alloc_map[act])}"
                for act in ("Keep", "Transportation", "Markdown", "Distributor Return")
                if int(alloc_map.get(act, 0)) > 0
            ]
            alloc_summary = " | ".join(active_parts)
            reason_text = partial.get("reason", f"Split allocation across {quantity} units.")
        elif best_single is not None:
            best = best_single
            alloc_map = {
                "Keep": quantity if best["Action"] == "Keep" else 0,
                "Transportation": quantity if best["Action"] == "Transportation" else 0,
                "Markdown": quantity if best["Action"] == "Markdown" else 0,
                "Distributor Return": quantity if best["Action"] == "Distributor Return" else 0,
                "Unallocated": 0,
            }
            alloc_summary = f"{best['Action']}: {quantity}"
            reason_text = (
                f"Selected {best['Action']} using Monte Carlo "
                f"risk-aware scoring. {demand_source}."
            )
        else:
            no_rec_row = {
                "Action": "No Feasible Recovery",
                "Destination": "Disposition / Write-Off",
                "Expected Recovery (₹)": 0.0,
                "CVaR 10% (₹)": 0.0,
                "Risk-Aware Score (₹)": 0.0,
                "Expected Expired Units": float(quantity),
                "Worst-Case Recovery (₹)": 0.0,
                "Expected Units Sold": 0.0,
            }
            action_results.append(no_rec_row)
            best = no_rec_row
            alloc_map = {
                "Keep": 0,
                "Transportation": 0,
                "Markdown": 0,
                "Distributor Return": 0,
                "Unallocated": quantity,
            }
            alloc_summary = f"Unallocated (Disposal): {quantity}"
            reason_text = partial.get("reason") or "No feasible recovery action under current constraints."

        for action in action_results:
            action["Estimated Units Sold"] = round(
                action["Expected Units Sold"]
            )
            action["Estimated Unsold Units"] = round(
                action["Expected Expired Units"]
            )
            action["Estimated Revenue (₹)"] = action["Expected Recovery (₹)"]
            action["Estimated Recovery Value (₹)"] = action["Expected Recovery (₹)"]

        warnings = list(partial.get("feasibility_warnings") or [])
        net_benefit = round(best["Expected Recovery (₹)"] - (quantity * unit_cost), 2)

        results.append({
            "Batch ID": batch_id,
            "Product": product,
            "Source Branch": source,
            "Days Left": days_left,
            "Quantity": quantity,
            "Condition": condition_status,
            "Return Eligible": "Yes" if return_accepted else "No",
            "Route Distance (km)": route["distance_km"],
            "Transit Days": route["transport_days"],
            "Predicted Daily Sales": round(source_demand, 2),
            "Prediction Source": demand_source,
            "Recommended Destination Daily Sales": round(destination_demand, 2),
            "Destination Demand Source": destination_demand_source,
            "Recommended Action": best["Action"],
            "Allocation Summary": alloc_summary,
            "Allocation Breakdown": alloc_map,
            "Action Contributions": partial.get("action_contributions", {}),
            "Destination": best["Destination"],
            "Estimated Units Sold": best["Estimated Units Sold"],
            "Estimated Revenue (₹)": best["Estimated Revenue (₹)"],
            "Estimated Unsold Units": best["Estimated Unsold Units"],
            "Estimated Recovery Value (₹)": best["Estimated Recovery Value (₹)"],
            "Expected Recovery (₹)": best["Expected Recovery (₹)"],
            "Net vs Cost (₹)": net_benefit,
            "CVaR 10% (₹)": best["CVaR 10% (₹)"],
            "Risk-Aware Score (₹)": best["Risk-Aware Score (₹)"],
            "Expected Expired Units": best["Expected Expired Units"],
            "Worst-Case Recovery (₹)": best["Worst-Case Recovery (₹)"],
            "Action Simulation Results": action_results,
            "Feasibility Warnings": warnings,
            "Reason": reason_text,
        })

    return pd.DataFrame(results)


def login_screen():
    _, center_col, _ = st.columns([1.2, 2.2, 1.2])
    with center_col:
        st.markdown(
            """
            <div class="login-hero">
                <span class="login-tag">AI-Powered Decision Support</span>
                <h1>Near-Expiry Inventory Recovery System</h1>
            </div>
            """,
            unsafe_allow_html=True,
        )

        with st.form("login_form"):
            st.markdown("### Sign In to Your Workspace")
            username = st.text_input("Username", placeholder="e.g., admin or manager1")
            password = st.text_input("Password", type="password", placeholder="Enter your password")
            submitted = st.form_submit_button("Login", width="stretch", type="primary")

        if submitted:
            user = USERS.get(username.strip())

            if user and user["password"] == password:
                st.session_state.logged_in = True
                st.session_state.username = username.strip()
                st.session_state.role = user["role"]
                st.session_state.branch = user["branch"]
                st.session_state.current_page = "Dashboard"
                st.rerun()
            else:
                st.error("Incorrect username or password.")


def render_dashboard_page(inventory, all_inventory, sales, role, assigned_branch):
    scope_badge = "Network View • All 5 Branches" if role == "admin" else f"Branch View • {assigned_branch}"
    render_page_header(
        "Operations Dashboard",
        "",
        badge_text=scope_badge,
    )

    at_risk = inventory[(inventory["Quantity"] > 0) & (inventory["Days Left"].between(0, 30))]
    out_of_stock = inventory[inventory["Quantity"] == 0]
    critical_count = int(((inventory["Quantity"] > 0) & inventory["Days Left"].between(0, 3)).sum())
    total_units = int(inventory["Quantity"].sum()) if not inventory.empty else 0
    at_risk_units = int(at_risk["Quantity"].sum()) if not at_risk.empty else 0
    at_risk_batch_pct = (len(at_risk) / len(inventory) * 100.0) if len(inventory) > 0 else 0.0
    at_risk_unit_pct = (at_risk_units / total_units * 100.0) if total_units > 0 else 0.0

    render_kpi_cards(
        [
            {
                "label": "Total Batches",
                "value": len(inventory),
                "sub": f"{total_units:,} total units stocked",
                "tone": "navy",
                "progress": 100.0 if len(inventory) > 0 else 0.0,
            },
            {
                "label": "At-Risk Batches",
                "value": len(at_risk),
                "sub": f"{at_risk_batch_pct:.1f}% within 0–30 days of expiry",
                "tone": "amber" if len(at_risk) > 0 else "teal",
                "progress": at_risk_batch_pct,
            },
            {
                "label": "At-Risk Units",
                "value": f"{at_risk_units:,}",
                "sub": f"{critical_count} batch(es) critical (≤3 days) • {at_risk_unit_pct:.1f}% of stock",
                "tone": "red" if critical_count > 0 else "slate",
                "progress": at_risk_unit_pct,
            },
            {
                "label": "Out-of-Stock SKUs",
                "value": len(out_of_stock),
                "sub": f"{out_of_stock['Product'].nunique() if not out_of_stock.empty else 0} product(s) at 0 units in scope",
                "tone": "red" if len(out_of_stock) > 0 else "teal",
                "progress": (len(out_of_stock) / len(inventory) * 100.0) if len(inventory) > 0 else 0.0,
            },
        ]
    )

    trend_col, donut_col = st.columns([1.4, 1])
    with trend_col:
        st.plotly_chart(
            build_sales_wave_chart(sales, assigned_branch if role == "manager" else None),
            width="stretch",
        )
    with donut_col:
        st.plotly_chart(build_urgency_donut_chart(inventory), width="stretch")

    if role == "admin":
        summary = all_inventory.groupby("Branch").agg(
            Total_Batches=("Batch ID", "count"),
            Total_Units=("Quantity", "sum"),
            At_Risk_Batches=(
                "Days Left",
                lambda values: int(values.between(0, 30).sum())
            )
        ).reset_index()

        render_section_header(
            "Branch Summary",
            "Cross-branch batch volume and near-expiry concentration.",
        )
        b_chart_col, b_tbl_col = st.columns([1.15, 1])
        with b_chart_col:
            st.plotly_chart(build_branch_summary_chart(summary), width="stretch")
        with b_tbl_col:
            st.dataframe(
                summary,
                width="stretch",
                hide_index=True,
                column_config={
                    "Branch": st.column_config.TextColumn("Branch"),
                    "Total_Batches": st.column_config.NumberColumn("Total Batches", format="%d"),
                    "Total_Units": st.column_config.NumberColumn("Total Units", format="%d"),
                    "At_Risk_Batches": st.column_config.NumberColumn("At-Risk Batches (≤30d)", format="%d"),
                },
            )
    else:
        render_section_header(
            "Branch Shelf-Life Exposure",
            f"Product-level expiry timeline and stock volume for {assigned_branch}.",
        )
        if not at_risk.empty:
            st.plotly_chart(build_branch_expiry_bubble_chart(at_risk), width="stretch")
        else:
            st.info("All batches in your branch have more than 30 days remaining.")

        render_section_header(
            "Product Sales History",
            f"Select a product to view its daily sales history and demand trend in {assigned_branch}.",
        )
        branch_sales = (
            sales[sales["Branch"] == assigned_branch].copy()
            if sales is not None and not sales.empty
            else pd.DataFrame(columns=["Date", "Product", "Branch", "Units Sold"])
        )
        inv_products = (
            inventory["Product"].dropna().astype(str).str.strip().tolist()
            if not inventory.empty
            else []
        )
        sales_products = (
            branch_sales["Product"].dropna().astype(str).str.strip().tolist()
            if not branch_sales.empty
            else []
        )
        seen_products = {}
        for prod_name in inv_products + sales_products:
            if prod_name and prod_name.casefold() not in seen_products:
                seen_products[prod_name.casefold()] = prod_name
        product_options = sorted(seen_products.values(), key=str.casefold)

        if not product_options:
            st.info(f"No products or sales records available for {assigned_branch}.")
        else:
            sales_product_keys = {p.casefold() for p in sales_products if p}
            default_idx = next(
                (idx for idx, p in enumerate(product_options) if p.casefold() in sales_product_keys),
                0,
            )
            selected_product = st.selectbox(
                "Select Product",
                product_options,
                index=default_idx,
                key=f"manager_dashboard_product_sales_{assigned_branch}",
            )

            product_sales = branch_sales[
                branch_sales["Product"].astype(str).str.strip().str.casefold()
                == selected_product.strip().casefold()
            ].copy()

            if product_sales.empty:
                st.info(f"No sales history recorded for {selected_product} in {assigned_branch}.")
            else:
                product_sales["Date_dt"] = pd.to_datetime(product_sales["Date"], errors="coerce")
                product_sales["Units Sold"] = pd.to_numeric(product_sales["Units Sold"], errors="coerce").fillna(0)
                product_sales = product_sales.dropna(subset=["Date_dt"]).sort_values("Date_dt", ascending=False)

                if product_sales.empty:
                    st.info(f"No valid dated sales records found for {selected_product} in {assigned_branch}.")
                else:
                    total_sold = int(product_sales["Units Sold"].sum())
                    avg_daily = float(product_sales.groupby("Date_dt")["Units Sold"].sum().mean())
                    recorded_days = int(product_sales["Date_dt"].nunique())

                    p_chart_col, p_hist_col = st.columns([1.45, 1])
                    with p_chart_col:
                        st.plotly_chart(
                            build_product_sales_history_chart(sales, selected_product, assigned_branch),
                            width="stretch",
                        )
                    with p_hist_col:
                        m1, m2, m3 = st.columns(3)
                        m1.metric("Total Units Sold", f"{total_sold:,}")
                        m2.metric("Avg Daily Sales", f"{avg_daily:.1f}")
                        m3.metric("Recorded Days", recorded_days)
                        history_display = product_sales[["Date", "Units Sold"]].copy()
                        history_display["Units Sold"] = history_display["Units Sold"].astype(int)
                        st.dataframe(
                            history_display,
                            width="stretch",
                            hide_index=True,
                            height=250,
                        )

    if not out_of_stock.empty:
        render_section_header(
            "Branch Out-of-Stock Alerts",
            "Products at 0 units in branch inventory with stock availability at sibling branches.",
        )
        oos_rows = []
        for _, oos_row in out_of_stock.iterrows():
            p_name = str(oos_row["Product"])
            p_code = str(oos_row.get("Product Code", "") or "")
            br = str(oos_row["Branch"])
            other_avail = all_inventory[
                (all_inventory["Branch"] != br)
                & (all_inventory["Quantity"] > 0)
                & (
                    (all_inventory["Product"].astype(str).str.casefold() == p_name.casefold())
                    | ((p_code != "") & (all_inventory["Product Code"].astype(str).str.casefold() == p_code.casefold()))
                )
            ]
            if not other_avail.empty:
                by_br = other_avail.groupby("Branch")["Quantity"].sum().to_dict()
                avail_str = ", ".join(f"{b}: {int(q)}" for b, q in by_br.items())
            else:
                avail_str = "None across network"
            oos_rows.append({
                "Batch ID": oos_row["Batch ID"],
                "Product Code": p_code,
                "Product": p_name,
                "Out-of-Stock Branch": br,
                "Branch Quantity": 0,
                "Available in Other Branches": avail_str,
            })
        st.dataframe(pd.DataFrame(oos_rows), width="stretch", hide_index=True)

    render_section_header(
        "Near-Expiry Stock",
        "Batches sorted by shortest remaining shelf life (0–30 days).",
    )

    if at_risk.empty:
        st.success("No near-expiry batches found within the 30-day window.")
    else:
        filter_col1, filter_col2 = st.columns([2, 1])
        with filter_col1:
            search_term = st.text_input(
                "Filter near-expiry stock",
                placeholder="Search by Batch ID, Product, or Branch...",
                key="dashboard_stock_search",
            )
        with filter_col2:
            urgency_filter = st.selectbox(
                "Urgency Tier",
                ["All At-Risk (0–30d)", "Critical (0–3d)", "Warning (4–7d)", "Watch (8–30d)"],
                key="dashboard_urgency_filter",
            )

        display_stock = at_risk.sort_values("Days Left").copy()
        display_stock.insert(0, "Urgency", display_stock["Days Left"].apply(lambda d: urgency_label(int(d))))

        if search_term.strip():
            q = search_term.strip().casefold()
            mask = (
                display_stock["Batch ID"].astype(str).str.casefold().str.contains(q)
                | display_stock["Product"].astype(str).str.casefold().str.contains(q)
                | display_stock["Branch"].astype(str).str.casefold().str.contains(q)
            )
            display_stock = display_stock[mask]

        if urgency_filter == "Critical (0–3d)":
            display_stock = display_stock[display_stock["Days Left"].between(0, 3)]
        elif urgency_filter == "Warning (4–7d)":
            display_stock = display_stock[display_stock["Days Left"].between(4, 7)]
        elif urgency_filter == "Watch (8–30d)":
            display_stock = display_stock[display_stock["Days Left"].between(8, 30)]

        st.dataframe(
            display_stock,
            width="stretch",
            hide_index=True,
            column_config={
                "Unit Cost (₹)": st.column_config.NumberColumn("Unit Cost (₹)", format="₹%.2f"),
                "Selling Price (₹)": st.column_config.NumberColumn("Selling Price (₹)", format="₹%.2f"),
                "Days Left": st.column_config.NumberColumn("Days Left", format="%d d"),
                "Quantity": st.column_config.NumberColumn("Quantity", format="%d"),
            },
        )


def render_inventory_page(inventory, all_inventory, username, role, assigned_branch):
    render_page_header(
        "Inventory Management",
        "",
        badge_text="Full Access" if role == "admin" else f"Branch Scope • {assigned_branch}",
    )

    render_kpi_cards(
        [
            {
                "label": "Visible Batches",
                "value": len(inventory),
                "sub": "Active rows in editor",
                "tone": "navy",
            },
            {
                "label": "Total Stock Units",
                "value": f"{int(inventory['Quantity'].sum()) if not inventory.empty else 0:,}",
                "sub": "Across displayed batches",
                "tone": "teal",
            },
            {
                "label": "Recorded Sales Rows",
                "value": len(st.session_state.sales),
                "sub": "Used for demand estimation",
                "tone": "slate",
            },
        ]
    )

    tab_stock, tab_sales = st.tabs(["Stock Batches & Add New Batch", "Sales History & Daily Entry"])

    with tab_stock:
        st.info("Managers can edit inventory only for their assigned branch.")

        render_section_header("Batch Inventory Editor", "Modify quantities, shelf life, or prices directly in the table below.")
        edited = st.data_editor(
            inventory,
            width="stretch",
            hide_index=True,
            disabled=["Batch ID", "Branch"],
            key=f"inventory_editor_{username}",
            column_config={
                "Quantity": st.column_config.NumberColumn("Quantity", min_value=0, step=1),
                "Days Left": st.column_config.NumberColumn("Days Left", min_value=0, max_value=365, step=1),
                "Unit Cost (₹)": st.column_config.NumberColumn("Unit Cost (₹)", min_value=0.0, format="₹%.2f"),
                "Selling Price (₹)": st.column_config.NumberColumn("Selling Price (₹)", min_value=0.0, format="₹%.2f"),
            },
        )

        if st.button("Save Inventory Changes", type="primary"):
            if role == "admin":
                st.session_state.inventory = edited.copy()
            else:
                other_branches = all_inventory[
                    all_inventory["Branch"] != assigned_branch
                ]
                edited = edited.copy()
                edited["Branch"] = assigned_branch
                st.session_state.inventory = pd.concat(
                    [other_branches, edited], ignore_index=True
                )
            st.success("Inventory updated for this session.")

        render_section_header("Add New Batch", "Register a new perishable batch into the SQLite inventory database.")

        with st.form("add_batch_form"):
            col_a, col_b = st.columns(2)
            with col_a:
                product_code = st.text_input("Product Code", placeholder="e.g., PROD001")
                batch_id = st.text_input("Batch ID", placeholder="e.g., B1021")
                product = st.text_input("Product Name", placeholder="e.g., Cookies")
                if role == "admin":
                    branch = st.selectbox("Branch", BRANCHES)
                else:
                    branch = assigned_branch
                    st.text_input("Branch", value=assigned_branch, disabled=True)
            with col_b:
                quantity = st.number_input("Quantity", min_value=1, value=10, step=1)
                days_left = st.number_input("Days Left", min_value=0, max_value=365, value=10, step=1)
                unit_cost = st.number_input("Unit Cost (₹)", min_value=0.0, value=10.0)
                selling_price = st.number_input("Selling Price (₹)", min_value=0.0, value=15.0)

            add_batch = st.form_submit_button("Add Batch", type="primary")

        if add_batch:
            product_code = product_code.strip().upper()
            batch_id = batch_id.strip()
            product = product.strip()

            if not product_code or not batch_id or not product:
                st.error("Product Code, Batch ID, and Product Name are required.")
            elif selling_price < 0 or unit_cost < 0:
                st.error("Prices cannot be negative.")
            else:
                try:
                    db_inventory = get_all_inventory()
                    db_ids = {str(item["batch_id"]).strip().casefold() for item in db_inventory}
                    session_ids = {str(value).strip().casefold() for value in st.session_state.inventory["Batch ID"]}
                    if batch_id.casefold() in db_ids or batch_id.casefold() in session_ids:
                        st.error("This Batch ID already exists. Every stock batch needs a unique Batch ID.")
                    else:
                        new_batch = pd.DataFrame([{
                            "Batch ID": batch_id,
                            "Product Code": product_code,
                            "Product": product,
                            "Branch": branch,
                            "Quantity": int(quantity),
                            "Days Left": int(days_left),
                            "Unit Cost (₹)": float(unit_cost),
                            "Selling Price (₹)": float(selling_price),
                        }])
                        add_inventory_item(
                            batch_id=batch_id,
                            product_code=product_code,
                            product_name=product,
                            branch=branch,
                            quantity=int(quantity),
                            days_left=int(days_left),
                            unit_cost=float(unit_cost),
                            selling_price=float(selling_price),
                        )
                        st.session_state.inventory = pd.concat(
                            [st.session_state.inventory, new_batch], ignore_index=True
                        )
                        st.success("Batch added and saved successfully.")
                        st.rerun()
                except Exception as e:
                    st.error(f"Could not save the batch. Check database.py supports product_code. Details: {e}")

        with st.expander("Import Inventory Batches from CSV"):
            st.caption(
                "Upload a CSV containing columns: Batch ID, Product Code, Product, "
                "Branch (optional for managers), Quantity, Days Left, Unit Cost (₹), Selling Price (₹)."
            )
            inv_csv = st.file_uploader(
                "Upload Inventory CSV",
                type=["csv"],
                key=f"inv_csv_uploader_{username}",
            )
            if inv_csv is not None:
                try:
                    inv_upload_df = pd.read_csv(inv_csv)
                    st.dataframe(inv_upload_df.head(10), width="stretch", hide_index=True)
                    if st.button("Import Inventory CSV", key=f"import_inv_csv_{username}", type="primary"):
                        col_map = {c.strip().casefold(): c for c in inv_upload_df.columns}
                        def _pick(df_row, *names):
                            for n in names:
                                if n.casefold() in col_map:
                                    return df_row[col_map[n.casefold()]]
                            return None

                        required_inv = ["batch id", "product code", "product", "quantity", "days left"]
                        missing_cols = [c for c in required_inv if c not in col_map]
                        if missing_cols:
                            st.error(f"Missing required CSV columns: {', '.join(missing_cols)}")
                        else:
                            db_ids = {str(item["batch_id"]).strip().casefold() for item in get_all_inventory()}
                            session_ids = {str(v).strip().casefold() for v in st.session_state.inventory["Batch ID"]}
                            imported_rows = []
                            skipped = 0
                            for _, urow in inv_upload_df.iterrows():
                                b_id = str(_pick(urow, "Batch ID") or "").strip()
                                p_code = str(_pick(urow, "Product Code") or "").strip().upper()
                                p_name = str(_pick(urow, "Product", "Product Name") or "").strip()
                                row_branch = (
                                    assigned_branch
                                    if role == "manager"
                                    else str(_pick(urow, "Branch") or BRANCHES[0]).strip()
                                )
                                if row_branch not in BRANCHES:
                                    skipped += 1
                                    continue
                                if not b_id or not p_code or not p_name:
                                    skipped += 1
                                    continue
                                if b_id.casefold() in db_ids or b_id.casefold() in session_ids:
                                    skipped += 1
                                    continue
                                qty_val = int(float(_pick(urow, "Quantity") or 0))
                                days_val = int(float(_pick(urow, "Days Left") or 0))
                                cost_val = float(_pick(urow, "Unit Cost (₹)", "Unit Cost") or 0.0)
                                price_val = float(_pick(urow, "Selling Price (₹)", "Selling Price") or 0.0)
                                if qty_val < 0 or cost_val < 0 or price_val < 0:
                                    skipped += 1
                                    continue
                                add_inventory_item(
                                    batch_id=b_id,
                                    product_code=p_code,
                                    product_name=p_name,
                                    branch=row_branch,
                                    quantity=qty_val,
                                    days_left=days_val,
                                    unit_cost=cost_val,
                                    selling_price=price_val,
                                )
                                db_ids.add(b_id.casefold())
                                session_ids.add(b_id.casefold())
                                imported_rows.append({
                                    "Batch ID": b_id,
                                    "Product Code": p_code,
                                    "Product": p_name,
                                    "Branch": row_branch,
                                    "Quantity": qty_val,
                                    "Days Left": days_val,
                                    "Unit Cost (₹)": cost_val,
                                    "Selling Price (₹)": price_val,
                                })
                            if imported_rows:
                                st.session_state.inventory = pd.concat(
                                    [st.session_state.inventory, pd.DataFrame(imported_rows)],
                                    ignore_index=True,
                                )
                                st.success(
                                    f"Imported {len(imported_rows)} inventory batch(es) into SQLite"
                                    + (f" ({skipped} skipped as duplicates/invalid)." if skipped else ".")
                                )
                                st.rerun()
                            else:
                                st.warning("No new valid batches were imported (all rows were duplicates or invalid).")
                except Exception as exc:
                    st.error(f"Could not read inventory CSV: {exc}")

    with tab_sales:
        render_section_header(
            "Sales History",
            "Choose a Product Code so sales records consistently refer to the same product across branches and batches.",
        )

        products = st.session_state.inventory[["Product Code", "Product"]].drop_duplicates().copy()
        products["Product Code"] = products["Product Code"].fillna("").astype(str)
        products = products[products["Product Code"].str.strip() != ""]
        product_options = {
            f"{row['Product Code']} — {row['Product']}": (row["Product Code"], row["Product"])
            for _, row in products.iterrows()
        }

        with st.form("sales_form"):
            col_s1, col_s2 = st.columns(2)
            with col_s1:
                sale_date = st.date_input("Sales Date", value=pd.Timestamp.today().date())
                if product_options:
                    selected_product_label = st.selectbox("Product Code / Product", list(product_options.keys()))
                else:
                    selected_product_label = None
                    st.warning("Add Product Codes to inventory before recording sales.")
            with col_s2:
                sale_branch_options = [assigned_branch] if role == "manager" else BRANCHES
                sale_branch = st.selectbox("Sales Branch", sale_branch_options)
                units_sold = st.number_input("Units Sold", min_value=0, value=1, step=1)
            add_sale = st.form_submit_button("Add Sales Record", disabled=not bool(product_options), type="primary")

        if add_sale and selected_product_label:
            product_code, sale_product = product_options[selected_product_label]
            try:
                add_sales_record(
                    product_name=sale_product,
                    branch=sale_branch,
                    sale_date=str(sale_date),
                    units_sold=int(units_sold),
                )
                new_sale = pd.DataFrame([{
                    "Date": str(sale_date),
                    "Product Code": product_code,
                    "Product": sale_product,
                    "Branch": sale_branch,
                    "Units Sold": int(units_sold),
                }])
                if "Product Code" not in st.session_state.sales.columns:
                    st.session_state.sales["Product Code"] = ""
                st.session_state.sales = pd.concat([st.session_state.sales, new_sale], ignore_index=True)
                st.success("Sales record saved to the database.")
                st.rerun()
            except Exception as e:
                st.error(f"Could not save sales record: {e}")

        with st.expander("Import Sales History from CSV (Date, Product Code, Units Sold)"):
            st.caption(
                "Upload daily sales records with columns: Date, Product Code, Units Sold"
                + (" (plus optional Branch column for Admin)." if role == "admin" else f" (assigned automatically to {assigned_branch}).")
            )
            sales_csv = st.file_uploader(
                "Upload Sales History CSV",
                type=["csv"],
                key=f"sales_csv_uploader_{username}",
            )
            if sales_csv is not None:
                try:
                    sales_upload_df = pd.read_csv(sales_csv)
                    st.dataframe(sales_upload_df.head(10), width="stretch", hide_index=True)
                    if st.button("Import Sales CSV", key=f"import_sales_csv_{username}", type="primary"):
                        col_map = {c.strip().casefold(): c for c in sales_upload_df.columns}
                        required_sales = ["date", "product code", "units sold"]
                        missing_s = [c for c in required_sales if c not in col_map]
                        if missing_s:
                            st.error(f"Missing required CSV columns: {', '.join(missing_s)}")
                        else:
                            code_to_product = {
                                str(r["Product Code"]).strip().upper(): str(r["Product"]).strip()
                                for _, r in st.session_state.inventory[["Product Code", "Product"]].drop_duplicates().iterrows()
                                if str(r["Product Code"]).strip()
                            }
                            new_sales_rows = []
                            skipped_s = 0
                            for _, srow in sales_upload_df.iterrows():
                                s_date = str(srow[col_map["date"]]).strip()
                                p_code = str(srow[col_map["product code"]]).strip().upper()
                                units_val = int(float(srow[col_map["units sold"]]))
                                s_product = code_to_product.get(p_code)
                                if not s_product and "product" in col_map:
                                    s_product = str(srow[col_map["product"]]).strip()
                                if role == "manager":
                                    s_branch = assigned_branch
                                else:
                                    s_branch = (
                                        str(srow[col_map["branch"]]).strip()
                                        if "branch" in col_map
                                        else BRANCHES[0]
                                    )
                                if not s_date or not s_product or s_branch not in BRANCHES or units_val < 0:
                                    skipped_s += 1
                                    continue
                                add_sales_record(
                                    product_name=s_product,
                                    branch=s_branch,
                                    sale_date=s_date,
                                    units_sold=units_val,
                                )
                                new_sales_rows.append({
                                    "Date": s_date,
                                    "Product Code": p_code,
                                    "Product": s_product,
                                    "Branch": s_branch,
                                    "Units Sold": units_val,
                                })
                            if new_sales_rows:
                                if "Product Code" not in st.session_state.sales.columns:
                                    st.session_state.sales["Product Code"] = ""
                                st.session_state.sales = pd.concat(
                                    [st.session_state.sales, pd.DataFrame(new_sales_rows)],
                                    ignore_index=True,
                                )
                                st.success(
                                    f"Imported {len(new_sales_rows)} sales record(s) into SQLite"
                                    + (f" ({skipped_s} skipped due to unknown Product Code or invalid values)." if skipped_s else ".")
                                )
                                st.rerun()
                            else:
                                st.warning("No valid sales rows imported. Ensure Product Codes match active inventory.")
                except Exception as exc:
                    st.error(f"Could not read sales CSV: {exc}")

        st.plotly_chart(
            build_sales_wave_chart(
                st.session_state.sales,
                assigned_branch if role == "manager" else None,
            ),
            width="stretch",
        )

        render_section_header("Recorded Sales", "Historical daily unit sales persisted in SQLite.")
        sales_search = st.text_input(
            "Filter sales history",
            placeholder="Search by product, branch, or date...",
            key="sales_table_search",
        )
        sales_view = st.session_state.sales.copy()
        if role == "manager":
            sales_view = sales_view[sales_view["Branch"] == assigned_branch].copy()
        if sales_search.strip():
            sq = sales_search.strip().casefold()
            sales_view = sales_view[
                sales_view["Product"].astype(str).str.casefold().str.contains(sq)
                | sales_view["Branch"].astype(str).str.casefold().str.contains(sq)
                | sales_view["Date"].astype(str).str.casefold().str.contains(sq)
            ]
        st.dataframe(sales_view, width="stretch", hide_index=True)


def render_recovery_analysis_page(inventory, sales):
    render_page_header(
        "Recovery Analysis",
        "",
    )

    branch_filter_col, _ = st.columns([1.4, 2.6])
    with branch_filter_col:
        selected_branch = st.selectbox(
            "Select Branch for Recovery Analysis",
            ["All Branches"] + BRANCHES,
            key="recovery_branch_filter",
        )

    analysis_inventory = (
        inventory.copy()
        if selected_branch == "All Branches"
        else inventory[inventory["Branch"] == selected_branch].copy()
    )

    if selected_branch == "All Branches":
        st.markdown("### Network-wide Sales History")
        if sales.empty:
            st.warning("No sales history is recorded yet. Upload sales CSV files for all branches to improve destination recommendations.")
        else:
            sales_view = sales.copy()
            sales_view["Units Sold"] = pd.to_numeric(sales_view["Units Sold"], errors="coerce").fillna(0)
            sales_view["Date"] = pd.to_datetime(sales_view["Date"], errors="coerce")
            branch_sales_summary = (
                sales_view.groupby("Branch", as_index=False)["Units Sold"]
                .sum().rename(columns={"Units Sold": "Total Units Sold"})
            )
            st.dataframe(branch_sales_summary, width="stretch", hide_index=True)
            with st.expander("View complete sales history for every branch"):
                st.dataframe(sales_view.sort_values("Date", ascending=False), width="stretch", hide_index=True)

    with st.spinner("Running 1,000 Monte Carlo risk scenarios across near-expiry batches..."):
        recommendations = get_recommendations(analysis_inventory, sales)

    if recommendations.empty:
        st.info("No batches are within the 30-day analysis window.")
        st.success("No near-expiry inventory found.")
        return

    total_batches = len(recommendations)
    total_quantity = int(recommendations["Quantity"].sum())
    total_recovery = float(recommendations["Expected Recovery (₹)"].sum())
    total_expired = float(recommendations["Expected Expired Units"].sum())
    est_recovery_val = float(recommendations["Estimated Recovery Value (₹)"].sum())
    est_unsold = int(recommendations["Estimated Unsold Units"].sum())
    sell_through_pct = max(0.0, min(100.0, ((total_quantity - total_expired) / max(1, total_quantity)) * 100.0))

    render_kpi_cards(
        [
            {
                "label": "Batches Analysed",
                "value": total_batches,
                "sub": f"{total_quantity:,} at-risk units evaluated",
                "tone": "navy",
                "progress": 100.0,
            },
            {
                "label": "Estimated Recovery Value",
                "value": f"₹{est_recovery_val:,.2f}",
                "sub": f"Expected recovery: ₹{total_recovery:,.2f}",
                "tone": "teal",
                "progress": sell_through_pct,
            },
            {
                "label": "Estimated Unsold Units",
                "value": est_unsold,
                "sub": f"Expected expired: {total_expired:.2f} units",
                "tone": "amber",
                "progress": max(0.0, 100.0 - sell_through_pct),
            },
            {
                "label": "Risk-Adjusted Potential",
                "value": f"₹{recommendations['Risk-Aware Score (₹)'].sum():,.2f}",
                "sub": f"{sell_through_pct:.1f}% expected unit utilization",
                "tone": "slate",
                "progress": sell_through_pct,
            },
        ]
    )

    render_section_header(
        "Recovery Strategy Portfolio",
        "Recommended distribution across Keep, Markdown, Transportation, and Distributor Return.",
    )
    render_strategy_cards(recommendations)

    wave_col, mix_col = st.columns([1.45, 1])
    with wave_col:
        st.plotly_chart(build_recovery_risk_wave_chart(recommendations), width="stretch")
    with mix_col:
        st.plotly_chart(build_strategy_mix_donut(recommendations), width="stretch")

    display_columns = [
        "Batch ID",
        "Product",
        "Source Branch",
        "Days Left",
        "Quantity",
        "Recommended Action",
        "Allocation Summary",
        "Destination",
        "Predicted Daily Sales",
        "Recommended Destination Daily Sales",
        "Expected Recovery (₹)",
        "Risk-Aware Score (₹)",
        "Expected Expired Units",
    ]

    hdr_col1, hdr_col2 = st.columns([4, 1.4])
    with hdr_col1:
        render_section_header(
            "Exact Batch Recommendations",
            "Optimal action selected by maximizing Monte Carlo Risk-Aware Score.",
        )
    with hdr_col2:
        st.markdown('<div style="height: 0.7rem;"></div>', unsafe_allow_html=True)
        st.download_button(
            "Download Recovery Report",
            data=recommendations[display_columns].to_csv(index=False).encode("utf-8"),
            file_name="recovery_report.csv",
            mime="text/csv",
            width="stretch",
        )

    st.dataframe(
        recommendations[display_columns],
        width="stretch",
        hide_index=True,
        column_config={
            "Expected Recovery (₹)": st.column_config.NumberColumn("Expected Recovery (₹)", format="₹%.2f"),
            "Risk-Aware Score (₹)": st.column_config.NumberColumn("Risk-Aware Score (₹)", format="₹%.2f"),
            "Expected Expired Units": st.column_config.NumberColumn("Expected Expired Units", format="%.2f"),
            "Days Left": st.column_config.NumberColumn("Days Left", format="%d d"),
        },
    )

    render_section_header(
        "Batch-Wise Estimated Sold vs. Unsold Units",
        "Projected unit sell-through versus residual expiry exposure under the recommended action.",
    )
    st.plotly_chart(build_sold_unsold_chart(recommendations), width="stretch")

    st.divider()
    render_section_header(
        "Monte Carlo Recovery Comparison & What-If Scenario Analysis",
        "Filter by branch and recommended action to inspect simulations and stress-test What-If scenarios.",
    )

    mc_available_branches = set(recommendations["Source Branch"].astype(str).tolist())
    if selected_branch == "All Branches":
        mc_branch_options = BRANCHES + ["All Branches"]
        mc_default_branch_idx = next(
            (i for i, b in enumerate(BRANCHES) if b in mc_available_branches),
            0,
        )
    else:
        mc_branch_options = [selected_branch]
        mc_default_branch_idx = 0

    mc_col1, mc_col2 = st.columns(2)
    with mc_col1:
        mc_selected_branch = st.selectbox(
            "Select Branch",
            mc_branch_options,
            index=mc_default_branch_idx,
            key="recovery_mc_branch_filter",
        )
    with mc_col2:
        mc_action_map = {
            "All Actions": None,
            "Partial Allocation": "Partial Allocation",
            "Keep": "Keep",
            "Markdown": "Markdown",
            "Transfer": "Transportation",
            "Distributor Return": "Distributor Return",
            "No Feasible Recovery": "No Feasible Recovery",
        }
        mc_selected_action = st.selectbox(
            "Select Recovery Action",
            list(mc_action_map.keys()),
            index=0,
            key="recovery_mc_action_filter",
        )

    mc_branch_scoped = (
        recommendations.copy()
        if mc_selected_branch == "All Branches"
        else recommendations[recommendations["Source Branch"] == mc_selected_branch].copy()
    )
    mc_action_counts = mc_branch_scoped["Recommended Action"].value_counts().to_dict()
    st.caption(
        f"{mc_selected_branch} batches — "
        f"Partial Allocation: {mc_action_counts.get('Partial Allocation', 0)} • "
        f"Keep: {mc_action_counts.get('Keep', 0)} • "
        f"Markdown: {mc_action_counts.get('Markdown', 0)} • "
        f"Transfer: {mc_action_counts.get('Transportation', 0)} • "
        f"Distributor Return: {mc_action_counts.get('Distributor Return', 0)} • "
        f"No Feasible Recovery: {mc_action_counts.get('No Feasible Recovery', 0)}"
    )

    mc_mapped_action = mc_action_map[mc_selected_action]
    if mc_mapped_action is not None:
        mc_filtered_recommendations = mc_branch_scoped[
            mc_branch_scoped["Recommended Action"] == mc_mapped_action
        ].copy()
    else:
        mc_filtered_recommendations = mc_branch_scoped

    if mc_filtered_recommendations.empty:
        st.info(
            f"No batches found for {mc_selected_branch} with action '{mc_selected_action}'."
        )

    for _, row in mc_filtered_recommendations.iterrows():
        dest_label = f" → {row['Destination']}" if row["Destination"] else ""
        heading = (
            f"{row['Batch ID']} — {row['Product']} ({row['Source Branch']}, "
            f"{row['Days Left']}d left)  |  {row['Recommended Action']}{dest_label}"
        )

        with st.expander(heading):
            badge = action_badge_html(row["Recommended Action"])
            dest_text = html.escape(str(row["Destination"])) if row["Destination"] else "Current Branch"
            st.markdown(
                f"""
                <div style="display:flex;flex-wrap:wrap;gap:0.8rem;align-items:center;margin-bottom:0.8rem;padding-bottom:0.7rem;border-bottom:1px solid #263746;">
                    {badge}
                    <span class="header-badge">Source: {html.escape(str(row['Source Branch']))}</span>
                    <span class="header-badge">Destination: {dest_text}</span>
                    <span class="header-badge">Days Left: {int(row['Days Left'])}d</span>
                    <span class="header-badge">Predicted Sales: {row['Predicted Daily Sales']:.2f} units/day</span>
                    <span class="header-badge">Basis: {html.escape(str(row['Prediction Source']))}</span>
                    <span class="header-badge">Est. Sold / Unsold: {int(row['Estimated Units Sold'])} / {int(row['Estimated Unsold Units'])}</span>
                </div>
                """,
                unsafe_allow_html=True,
            )

            m1, m2, m3, m4, m5 = st.columns(5)
            m1.metric("Expected Recovery", f"₹{row['Expected Recovery (₹)']:,.2f}")
            m2.metric("Risk-Aware Score", f"₹{row['Risk-Aware Score (₹)']:,.2f}")
            m3.metric("CVaR 10%", f"₹{row['CVaR 10% (₹)']:,.2f}")
            m4.metric("Worst-Case Recovery", f"₹{row['Worst-Case Recovery (₹)']:,.2f}")
            m5.metric("Expected Expired Units", f"{row['Expected Expired Units']:.2f}")

            action_df = pd.DataFrame(row["Action Simulation Results"])
            comparison_columns = [
                "Action",
                "Destination",
                "Expected Recovery (₹)",
                "CVaR 10% (₹)",
                "Risk-Aware Score (₹)",
                "Expected Expired Units",
                "Worst-Case Recovery (₹)",
            ]

            st.dataframe(
                action_df[comparison_columns],
                width="stretch",
                hide_index=True,
                column_config={
                    "Expected Recovery (₹)": st.column_config.NumberColumn(format="₹%.2f"),
                    "CVaR 10% (₹)": st.column_config.NumberColumn(format="₹%.2f"),
                    "Risk-Aware Score (₹)": st.column_config.NumberColumn(format="₹%.2f"),
                    "Worst-Case Recovery (₹)": st.column_config.NumberColumn(format="₹%.2f"),
                    "Expected Expired Units": st.column_config.NumberColumn(format="%.2f"),
                },
            )

            chart_col, gauge_col = st.columns([1.65, 0.85])
            with chart_col:
                st.plotly_chart(
                    build_action_scores_chart(action_df),
                    width="stretch",
                    key=f"mc_chart_{row['Batch ID']}",
                )
            with gauge_col:
                st.plotly_chart(
                    build_sell_through_gauge(row["Expected Expired Units"], row["Quantity"]),
                    width="stretch",
                    key=f"mc_gauge_{row['Batch ID']}",
                )

            st.info(row["Reason"])

            alloc_map = row.get("Allocation Breakdown") or {}
            contribs = row.get("Action Contributions") or {}
            if row["Recommended Action"] == "Partial Allocation" or any(
                int(alloc_map.get(k, 0)) > 0 for k in ("Keep", "Transportation", "Markdown", "Distributor Return")
            ):
                alloc_rows = []
                for act_k in ("Keep", "Transportation", "Markdown", "Distributor Return", "Unallocated"):
                    u_cnt = int(alloc_map.get(act_k, 0))
                    if u_cnt > 0:
                        c_info = contribs.get(act_k, {})
                        dest_note = row["Destination"] if act_k == "Transportation" and row["Destination"] else (
                            "Distributor" if act_k == "Distributor Return" else (
                                "Disposal" if act_k == "Unallocated" else row["Source Branch"]
                            )
                        )
                        alloc_rows.append({
                            "Action": act_k,
                            "Allocated Units": u_cnt,
                            "Target / Location": dest_note,
                            "Est. Sold / Recovered": float(c_info.get("expected_sold", u_cnt if act_k != "Unallocated" else 0)),
                            "Expected Recovery Contribution (₹)": float(c_info.get("expected_recovery", 0.0)),
                        })
                if alloc_rows:
                    st.markdown("##### Batch Unit Allocation Breakdown")
                    st.dataframe(
                        pd.DataFrame(alloc_rows),
                        width="stretch",
                        hide_index=True,
                        column_config={
                            "Expected Recovery Contribution (₹)": st.column_config.NumberColumn(format="₹%.2f"),
                        },
                    )

            for warn_msg in row.get("Feasibility Warnings") or []:
                st.warning(f"Constraint Notice: {warn_msg}")

            st.divider()

            render_section_header(
                "What-If Scenario Analysis",
                "Change business conditions and compare the new simulation with the original prediction.",
            )

            batch_data = inventory[
                inventory["Batch ID"].astype(str) == str(row["Batch ID"])
            ].iloc[0]
            b_meta = (st.session_state.get("batch_meta") or {}).get(str(row["Batch ID"]), {})
            b_return_accepted = bool(b_meta.get("return_accepted", True))
            b_return_rate = float(b_meta.get("return_recovery_rate", 0.50))
            b_transfer_eligible = bool(b_meta.get("transfer_eligible", True))
            b_condition = str(b_meta.get("condition_status", "Good") or "Good")

            w_col1, w_col2 = st.columns(2)
            with w_col1:
                demand_change = st.slider(
                    "Daily Demand Change (%)",
                    min_value=-50,
                    max_value=100,
                    value=0,
                    step=5,
                    key=f"demand_change_{row['Batch ID']}",
                )
                scenario_days = st.number_input(
                    "Remaining Expiry Days",
                    min_value=0,
                    max_value=365,
                    value=max(0, int(row["Days Left"])),
                    step=1,
                    key=f"scenario_days_{row['Batch ID']}",
                )
            with w_col2:
                transport_change = st.slider(
                    "Transportation Cost Change (%)",
                    min_value=-50,
                    max_value=100,
                    value=0,
                    step=5,
                    key=f"transport_change_{row['Batch ID']}",
                )
                st.metric("Original Daily Demand", f"{row['Predicted Daily Sales']:.2f} units")

            scenario_source_demand = max(
                0.0,
                float(row["Predicted Daily Sales"]) * (1 + demand_change / 100),
            )
            best_dest_branch, best_dest_demand, _, orig_route = select_best_destination(
                product=row["Product"],
                source=row["Source Branch"],
                days_left=int(row["Days Left"]),
                selling_price=float(batch_data["Selling Price (₹)"]),
                sales=sales,
                quantity=int(row["Quantity"]),
            )
            scen_dest_branch, scen_dest_demand, _, scen_route = select_best_destination(
                product=row["Product"],
                source=row["Source Branch"],
                days_left=int(scenario_days),
                selling_price=float(batch_data["Selling Price (₹)"]),
                sales=sales,
                quantity=int(row["Quantity"]),
            )

            orig_dest_demand = best_dest_demand if (b_transfer_eligible and int(row["Days Left"]) > max(1, int(orig_route["transport_days"])) and best_dest_branch) else 0.0
            scenario_destination_demand = scen_dest_demand if (b_transfer_eligible and int(scenario_days) > max(1, int(scen_route["transport_days"])) and scen_dest_branch) else 0.0

            base_cpk = scen_route["cost_per_km"] if scen_route["cost_per_km"] > 0 else 12.0
            scenario_cost_per_km = max(0.0, base_cpk * (1 + transport_change / 100))

            p1, p2, p3, p4 = st.columns(4)
            p1.metric("Scenario Daily Demand", f"{scenario_source_demand:.2f} units")
            p2.metric("Scenario Transport Cost", f"₹{scenario_cost_per_km:.2f} / km")
            p3.metric("Baseline Action", row["Recommended Action"])
            p4.metric("Best Transfer Target", f"{scen_dest_branch} ({scen_dest_demand:.1f}/d)" if scen_dest_branch else "None")

            if st.button(
                "Run What-If Simulation",
                key=f"run_what_if_{row['Batch ID']}",
                type="primary",
            ):
                with st.spinner("Running 1,000 What-If Monte Carlo scenarios..."):
                    original_report = run_monte_carlo(
                        quantity=int(row["Quantity"]),
                        selling_price=float(batch_data["Selling Price (₹)"]),
                        unit_cost=float(batch_data["Unit Cost (₹)"]),
                        days_left=int(row["Days Left"]),
                        source_daily_demand=float(row["Predicted Daily Sales"]),
                        destination_daily_demand=float(orig_dest_demand),
                        distance_km=orig_route["distance_km"] if orig_route["distance_km"] > 0 else 5.0,
                        cost_per_km=orig_route["cost_per_km"] if orig_route["cost_per_km"] > 0 else 12.0,
                        handling_cost=orig_route["handling_cost"] if orig_route["handling_cost"] > 0 else 30.0,
                        return_accepted=b_return_accepted,
                        return_recovery_rate=b_return_rate,
                        simulations=1000,
                        seed=42,
                        base_transport_days=orig_route["transport_days"] if orig_route["transport_days"] > 0 else None,
                        transfer_eligible=b_transfer_eligible,
                        condition_status=b_condition,
                    )

                    scenario_report = run_monte_carlo(
                        quantity=int(row["Quantity"]),
                        selling_price=float(batch_data["Selling Price (₹)"]),
                        unit_cost=float(batch_data["Unit Cost (₹)"]),
                        days_left=int(scenario_days),
                        source_daily_demand=float(scenario_source_demand),
                        destination_daily_demand=float(scenario_destination_demand),
                        distance_km=scen_route["distance_km"] if scen_route["distance_km"] > 0 else 5.0,
                        cost_per_km=float(scenario_cost_per_km),
                        handling_cost=scen_route["handling_cost"] if scen_route["handling_cost"] > 0 else 30.0,
                        return_accepted=b_return_accepted,
                        return_recovery_rate=b_return_rate,
                        simulations=1000,
                        seed=42,
                        base_transport_days=scen_route["transport_days"] if scen_route["transport_days"] > 0 else None,
                        transfer_eligible=b_transfer_eligible,
                        condition_status=b_condition,
                    )

                def _select_mc_action(mc_rep, has_dest, days_val, transit_d):
                    feasible = [
                        act for act, vals in mc_rep["results"].items()
                        if vals["feasibility_rate_percent"] > 0
                        and not (act == "Transportation" and (not has_dest or not b_transfer_eligible or days_val <= max(1, int(transit_d))))
                    ]
                    if not feasible:
                        best_s = None
                    else:
                        best_s = max(feasible, key=lambda act: mc_rep["results"][act]["risk_score"])
                    pa = mc_rep.get("partial_allocation") or {}
                    if pa.get("is_split") and pa.get("has_feasible_recovery"):
                        if best_s is None or pa["risk_score"] > mc_rep["results"][best_s]["risk_score"]:
                            return "Partial Allocation"
                    return best_s

                st.markdown("#### Original vs What-If Results")
                original_action = _select_mc_action(
                    original_report,
                    bool(best_dest_branch),
                    int(row["Days Left"]),
                    orig_route["transport_days"],
                )
                scenario_action = _select_mc_action(
                    scenario_report,
                    bool(scen_dest_branch),
                    int(scenario_days),
                    scen_route["transport_days"],
                )

                result_columns = []
                for action in original_report["results"]:
                    original_values = original_report["results"][action]
                    scenario_values = scenario_report["results"][action]
                    result_columns.append({
                        "Action": action,
                        "Original Recovery (₹)": original_values["average_recovery"],
                        "What-If Recovery (₹)": scenario_values["average_recovery"],
                        "Original Risk Score (₹)": original_values["risk_score"],
                        "What-If Risk Score (₹)": scenario_values["risk_score"],
                        "Original Expired Units": original_values["expected_expired_units"],
                        "What-If Expired Units": scenario_values["expected_expired_units"],
                    })

                comparison_df = pd.DataFrame(result_columns)
                st.dataframe(
                    comparison_df,
                    width="stretch",
                    hide_index=True,
                    column_config={
                        "Original Recovery (₹)": st.column_config.NumberColumn(format="₹%.2f"),
                        "What-If Recovery (₹)": st.column_config.NumberColumn(format="₹%.2f"),
                        "Original Risk Score (₹)": st.column_config.NumberColumn(format="₹%.2f"),
                        "What-If Risk Score (₹)": st.column_config.NumberColumn(format="₹%.2f"),
                        "Original Expired Units": st.column_config.NumberColumn(format="%.2f"),
                        "What-If Expired Units": st.column_config.NumberColumn(format="%.2f"),
                    },
                )

                orig_pa = (original_report.get("partial_allocation") or {}).get("allocated_quantities", {})
                scen_pa = (scenario_report.get("partial_allocation") or {}).get("allocated_quantities", {})
                if original_action == "Partial Allocation" or scenario_action == "Partial Allocation":
                    split_cmp = []
                    for act_k in ("Keep", "Transportation", "Markdown", "Distributor Return", "Unallocated"):
                        split_cmp.append({
                            "Action": act_k,
                            "Original Allocated Units": int(orig_pa.get(act_k, 0)),
                            "What-If Allocated Units": int(scen_pa.get(act_k, 0)),
                        })
                    st.markdown("##### Partial Batch Allocation Comparison")
                    st.dataframe(pd.DataFrame(split_cmp), width="stretch", hide_index=True)

                orig_label = (
                    f"{original_action} → {best_dest_branch}"
                    if original_action == "Transportation" and best_dest_branch
                    else (original_action or "No Feasible Recovery")
                )
                scen_label = (
                    f"{scenario_action} → {scen_dest_branch}"
                    if scenario_action == "Transportation" and scen_dest_branch
                    else (scenario_action or "No Feasible Recovery")
                )

                r1, r2 = st.columns(2)
                with r1:
                    st.metric("Original Recommendation", orig_label)
                with r2:
                    st.metric("What-If Recommendation", scen_label)

                if original_action == scenario_action:
                    st.success("The recommended action remains the same under the changed conditions.")
                else:
                    st.warning(f"The recommendation changed from {orig_label} to {scen_label}.")

                st.plotly_chart(
                    build_whatif_comparison_chart(comparison_df),
                    width="stretch",
                    key=f"whatif_chart_{row['Batch ID']}",
                )
                st.caption(
                    "Both results use 1,000 simulations and the same random seed. "
                    "Scenario changes are temporary and do not modify inventory or sales records."
                )


def render_admin_decision_center(all_inventory, sales, username, role):
    render_page_header(
        "Admin Decision Center",
        "",
        badge_text="Admin Governance",
    )

    if role != "admin":
        st.error("Only the admin can approve recovery decisions.")
        st.stop()

    with st.spinner("Evaluating batches for admin decision review..."):
        recommendations = get_recommendations(all_inventory, sales)
    decisions = get_recovery_decisions()

    # A batch with an approved decision is no longer awaiting admin review.
    approved_batch_ids = {
        str(decision.get("batch_id", "")).strip()
        for decision in decisions
        if str(decision.get("status", "Approved")).strip().casefold() == "approved"
    }
    if not recommendations.empty:
        recommendations = recommendations[
            ~recommendations["Batch ID"].astype(str).str.strip().isin(approved_batch_ids)
        ].copy()

    notifications = get_all_notifications()
    pending_notifs = sum(1 for n in notifications if n.get("status") == "Pending")

    render_kpi_cards(
        [
            {
                "label": "Batches Awaiting Review",
                "value": len(recommendations),
                "sub": "Near-expiry batches evaluated",
                "tone": "navy",
            },
            {
                "label": "Approved Decisions",
                "value": len(decisions),
                "sub": "Persisted in SQLite",
                "tone": "teal",
            },
            {
                "label": "Notifications Sent",
                "value": len(notifications),
                "sub": "Dispatched to branch managers",
                "tone": "slate",
            },
            {
                "label": "Pending Responses",
                "value": pending_notifs,
                "sub": "Awaiting branch acknowledgement",
                "tone": "amber" if pending_notifs > 0 else "teal",
            },
        ]
    )

    if recommendations.empty:
        st.success("No near-expiry inventory requires a decision.")
    else:
        render_section_header(
            "Batches Awaiting Admin Decision",
            "Filter by branch and recommended recovery action to review and approve matching products.",
        )

        available_branches = set(recommendations["Source Branch"].astype(str).tolist())
        branch_filter_options = BRANCHES + ["All Branches"]
        default_branch_idx = next(
            (i for i, b in enumerate(BRANCHES) if b in available_branches),
            0,
        )

        filter_col1, filter_col2 = st.columns(2)
        with filter_col1:
            selected_branch_filter = st.selectbox(
                "Select Branch",
                branch_filter_options,
                index=default_branch_idx,
                key="admin_decision_branch_filter",
            )
        with filter_col2:
            action_filter_map = {
                "All Actions": None,
                "Partial Allocation": "Partial Allocation",
                "Keep": "Keep",
                "Markdown": "Markdown",
                "Transfer": "Transportation",
                "Distributor Return": "Distributor Return",
                "No Feasible Recovery": "No Feasible Recovery",
            }
            selected_action_filter = st.selectbox(
                "Select Recovery Action",
                list(action_filter_map.keys()),
                index=0,
                key="admin_decision_action_filter",
            )

        branch_scoped = (
            recommendations.copy()
            if selected_branch_filter == "All Branches"
            else recommendations[recommendations["Source Branch"] == selected_branch_filter].copy()
        )
        action_counts = branch_scoped["Recommended Action"].value_counts().to_dict()
        st.caption(
            f"{selected_branch_filter} queue — "
            f"Partial Allocation: {action_counts.get('Partial Allocation', 0)} • "
            f"Keep: {action_counts.get('Keep', 0)} • "
            f"Markdown: {action_counts.get('Markdown', 0)} • "
            f"Transfer: {action_counts.get('Transportation', 0)} • "
            f"Distributor Return: {action_counts.get('Distributor Return', 0)} • "
            f"No Feasible Recovery: {action_counts.get('No Feasible Recovery', 0)}"
        )

        mapped_action = action_filter_map[selected_action_filter]
        if mapped_action is not None:
            filtered_recommendations = branch_scoped[
                branch_scoped["Recommended Action"] == mapped_action
            ].copy()
        else:
            filtered_recommendations = branch_scoped

        if filtered_recommendations.empty:
            st.info(
                f"No batches awaiting admin decision for {selected_branch_filter} "
                f"with action '{selected_action_filter}'."
            )

        for _, row in filtered_recommendations.iterrows():
            batch_id = str(row["Batch ID"])
            product = str(row["Product"])
            source_branch = str(row["Source Branch"])
            action_df = pd.DataFrame(row["Action Simulation Results"])

            with st.expander(
                f"{product}  |  Batch {batch_id}  |  {source_branch}  ({int(row['Days Left'])}d left)"
            ):
                badge = action_badge_html(row["Recommended Action"])
                st.markdown(
                    f"""
                    <div style="display:flex;flex-wrap:wrap;gap:0.75rem;align-items:center;margin-bottom:0.8rem;">
                        {badge}
                        <span class="header-badge">Product: {html.escape(product)}</span>
                        <span class="header-badge">Batch: {html.escape(batch_id)}</span>
                        <span class="header-badge">Source: {html.escape(source_branch)}</span>
                        <span class="header-badge">Available Qty: {int(row['Quantity'])}</span>
                        <span class="header-badge">Days Until Expiry: {int(row['Days Left'])}</span>
                    </div>
                    """,
                    unsafe_allow_html=True,
                )

                comparison_columns = [
                    "Action",
                    "Destination",
                    "Expected Recovery (₹)",
                    "CVaR 10% (₹)",
                    "Risk-Aware Score (₹)",
                    "Expected Expired Units",
                    "Worst-Case Recovery (₹)",
                ]

                c1, c2 = st.columns([1.35, 1])
                with c1:
                    st.dataframe(
                        action_df[comparison_columns],
                        width="stretch",
                        hide_index=True,
                        column_config={
                            "Expected Recovery (₹)": st.column_config.NumberColumn(format="₹%.2f"),
                            "CVaR 10% (₹)": st.column_config.NumberColumn(format="₹%.2f"),
                            "Risk-Aware Score (₹)": st.column_config.NumberColumn(format="₹%.2f"),
                            "Worst-Case Recovery (₹)": st.column_config.NumberColumn(format="₹%.2f"),
                            "Expected Expired Units": st.column_config.NumberColumn(format="%.2f"),
                        },
                    )
                with c2:
                    st.plotly_chart(
                        build_action_scores_chart(action_df),
                        width="stretch",
                        key=f"admin_mc_chart_{batch_id}",
                    )

                recommended_action = row["Recommended Action"]
                st.success(f"Monte Carlo recommends: {recommended_action} ({row.get('Allocation Summary', '')})")
                for warn_msg in row.get("Feasibility Warnings") or []:
                    st.warning(f"Constraint Notice: {warn_msg}")

                alloc_map = row.get("Allocation Breakdown") or {}
                if recommended_action == "Partial Allocation":
                    split_disp = [
                        {"Action": act_k, "Allocated Units": int(alloc_map.get(act_k, 0))}
                        for act_k in ("Keep", "Transportation", "Markdown", "Distributor Return", "Unallocated")
                        if int(alloc_map.get(act_k, 0)) > 0
                    ]
                    if split_disp:
                        st.dataframe(pd.DataFrame(split_disp), width="stretch", hide_index=True)

                action_options = action_df["Action"].tolist()
                sel_col1, sel_col2 = st.columns(2)
                with sel_col1:
                    selected_action = st.selectbox(
                        "Admin: Select Final Recovery Action",
                        action_options,
                        index=action_options.index(recommended_action),
                        key=f"admin_action_{batch_id}",
                    )
                    st.caption(f"Suggested Destination: {row['Destination'] or 'Current Branch'}")

                selected_result = action_df[action_df["Action"] == selected_action].iloc[0]
                destination_branch = None
                needs_destination = (
                    selected_action == "Transportation"
                    or (selected_action == "Partial Allocation" and int(alloc_map.get("Transportation", 0)) > 0)
                )

                with sel_col2:
                    if needs_destination:
                        destination_options = [
                            branch for branch in BRANCHES if branch != source_branch
                        ]
                        suggested_destination = str(selected_result["Destination"])
                        if suggested_destination not in destination_options:
                            suggested_destination = destination_options[0]

                        destination_branch = st.selectbox(
                            "Select Destination Branch",
                            destination_options,
                            index=destination_options.index(suggested_destination),
                            key=f"admin_destination_{batch_id}",
                        )
                    else:
                        st.markdown(
                            f'<div style="padding-top:1.75rem;">Selected Action: {action_badge_html(selected_action)}</div>',
                            unsafe_allow_html=True,
                        )

                batch_inventory = all_inventory[
                    all_inventory["Batch ID"].astype(str) == batch_id
                ]
                if batch_inventory.empty:
                    st.error("Batch not found in inventory.")
                    continue

                batch_data = batch_inventory.iloc[0]
                original_price = float(batch_data["Selling Price (₹)"])

                if selected_action == "Markdown":
                    final_selling_price = round(original_price * 0.75, 2)
                elif selected_action == "Keep":
                    final_selling_price = original_price
                else:
                    final_selling_price = None

                k_cols = st.columns(4 if final_selling_price is not None else 3)
                idx = 0
                if final_selling_price is not None:
                    k_cols[idx].metric("Selling Price", f"₹{final_selling_price:.2f}")
                    idx += 1
                k_cols[idx].metric("Expected Recovery", f"₹{selected_result['Expected Recovery (₹)']:,.2f}")
                k_cols[idx + 1].metric("Risk-Aware Score", f"₹{selected_result['Risk-Aware Score (₹)']:,.2f}")
                k_cols[idx + 2].metric("Expected Expired Units", f"{selected_result['Expected Expired Units']:.2f}")

                st.warning(
                    "Approving this decision will permanently save it "
                    "and send notifications to the relevant branch managers."
                )

                if st.button(
                    "Approve Final Decision",
                    key=f"approve_decision_{batch_id}",
                    type="primary",
                ):
                    try:
                        decision_id = approve_recovery_decision(
                            batch_id=batch_id,
                            product_name=product,
                            source_branch=source_branch,
                            destination_branch=destination_branch,
                            quantity=int(row["Quantity"]),
                            action=selected_action,
                            selling_price=final_selling_price,
                            expected_recovery=float(selected_result["Expected Recovery (₹)"]),
                            risk_score=float(selected_result["Risk-Aware Score (₹)"]),
                            cvar_10=float(selected_result["CVaR 10% (₹)"]),
                            expected_expired_units=float(selected_result["Expected Expired Units"]),
                            admin_username=username,
                            allocation_breakdown=alloc_map if selected_action == "Partial Allocation" else None,
                        )
                        _reload_db_state()
                        st.success(
                            f"Decision #{decision_id} approved successfully. "
                            "Branch notifications have been created."
                        )
                        st.rerun()
                    except Exception as error:
                        st.error(f"Could not approve decision: {error}")

        st.divider()

    render_section_header("Approved Decision History", "Audit trail of all finalized admin recovery decisions.")
    if decisions:
        st.dataframe(pd.DataFrame(decisions), width="stretch", hide_index=True)
    else:
        st.info("No approved recovery decisions yet.")

    st.divider()

    render_section_header("Branch Notification Tracking", "Live manager acknowledgement and fulfillment status across branches.")
    if notifications:
        notification_df = pd.DataFrame(notifications)
        display_columns = [
            "decision_id",
            "batch_id",
            "target_branch",
            "notification_type",
            "message",
            "status",
            "created_at",
            "updated_at",
        ]
        notification_df = notification_df[display_columns].rename(columns={
            "decision_id": "Decision ID",
            "batch_id": "Batch ID",
            "target_branch": "Branch",
            "notification_type": "Notification Type",
            "message": "Instruction",
            "status": "Manager Status",
            "created_at": "Sent At",
            "updated_at": "Last Updated",
        })

        n_tbl_col, n_chart_col = st.columns([1.45, 1])
        with n_tbl_col:
            st.dataframe(notification_df, width="stretch", hide_index=True)
        with n_chart_col:
            status_counts = notification_df["Manager Status"].value_counts()
            st.plotly_chart(build_notification_status_chart(status_counts), width="stretch")
    else:
        st.info("No branch notifications available.")


def render_notifications_page(assigned_branch):
    render_page_header(
        "My Notifications",
        "",
        badge_text=f"Branch • {assigned_branch}",
    )

    notifications = get_notifications_for_branch(assigned_branch)
    decisions_by_id = {d["id"]: d for d in get_recovery_decisions()}

    pending_cnt = sum(1 for n in notifications if n["status"] == "Pending")
    active_cnt = sum(1 for n in notifications if n["status"] in ("Accepted", "In Progress"))
    done_cnt = sum(1 for n in notifications if n["status"] == "Completed")

    render_kpi_cards(
        [
            {"label": "Total Notifications", "value": len(notifications), "sub": f"{assigned_branch} inbox", "tone": "navy"},
            {"label": "Pending", "value": pending_cnt, "sub": "Requires acknowledgement", "tone": "amber"},
            {"label": "Accepted / In Progress", "value": active_cnt, "sub": "Currently executing", "tone": "slate"},
            {"label": "Completed", "value": done_cnt, "sub": "Closed recovery tasks", "tone": "teal"},
        ]
    )

    if not notifications:
        st.info("No notifications received yet.")
        return

    statuses = ["Pending", "Accepted", "In Progress", "Completed", "Rejected"]

    for notification in notifications:
        decision = decisions_by_id.get(notification.get("decision_id"), {})
        action_name = decision.get("action")
        product_name = decision.get("product_name", "")
        quantity = decision.get("quantity")

        with st.container(border=True):
            top_left, top_right = st.columns([3, 1])
            with top_left:
                action_pill = action_badge_html(action_name) if action_name else ""
                status_pill = status_badge_html(notification["status"])
                product_info = f" • {html.escape(str(product_name))}" if product_name else ""
                qty_info = f" ({int(quantity)} units)" if quantity is not None else ""
                st.markdown(
                    f"""
                    <div style="display:flex;flex-wrap:wrap;gap:0.55rem;align-items:center;margin-bottom:0.45rem;">
                        <strong style="font-size:1.02rem;color:#F1F5F9;">Notification #{notification['id']}</strong>
                        {status_pill}
                        {action_pill}
                        <span class="header-badge">Batch {html.escape(str(notification['batch_id']))}{product_info}{qty_info}</span>
                        <span class="header-badge">{html.escape(str(notification['notification_type']))}</span>
                    </div>
                    """,
                    unsafe_allow_html=True,
                )
            with top_right:
                st.caption(f"Updated: {notification.get('updated_at', '')}")

            render_notification_stepper(notification["status"])
            st.info(notification["message"])

            if notification.get("transfer_request_id"):
                d_cols = st.columns(4)
                d_cols[0].metric("Transfer Request", f"TR-{int(notification['transfer_request_id']):03d}")
                d_cols[1].metric("Action", "Transportation")
                d_cols[2].metric(
                    "Route",
                    f"{decision.get('source_branch', '—')} → {decision.get('destination_branch', '—')}",
                )
                d_cols[3].metric("Quantity", f"{int(quantity)} units" if quantity is not None else "N/A")
            elif decision:
                d_cols = st.columns(4)
                d_cols[0].metric("Decision ID", f"#{decision.get('id')}")
                d_cols[1].metric("Action", decision.get("action", "—"))
                d_cols[2].metric("Expected Recovery", f"₹{float(decision.get('expected_recovery') or 0):,.2f}")
                price_val = decision.get("selling_price")
                d_cols[3].metric("Selling Price", f"₹{float(price_val):,.2f}" if price_val is not None else "N/A")

            upd_col1, upd_col2 = st.columns([2.5, 1])
            with upd_col1:
                selected_status = st.selectbox(
                    "Update Status",
                    statuses,
                    index=statuses.index(notification["status"]),
                    key=f"notification_status_{notification['id']}",
                )
            with upd_col2:
                st.markdown('<div style="height: 1.72rem;"></div>', unsafe_allow_html=True)
                if st.button(
                    "Update Status",
                    key=f"update_notification_{notification['id']}",
                    type="primary",
                    width="stretch",
                ):
                    update_notification_status(notification["id"], selected_status)
                    _reload_db_state()
                    st.success("Notification status updated.")
                    st.rerun()


def suggest_transfer_destination(product_code, product_name, source_branch, all_inventory, sales):
    """Suggest the destination branch with the lowest stock of the given product."""
    p_code = str(product_code or "").strip().casefold()
    p_name = str(product_name or "").strip().casefold()

    inv_df = all_inventory.copy() if all_inventory is not None else pd.DataFrame()
    if not inv_df.empty:
        inv_df["Quantity"] = pd.to_numeric(inv_df["Quantity"], errors="coerce").fillna(0).astype(int)
        inv_df["_code_cf"] = inv_df["Product Code"].fillna("").astype(str).str.strip().str.casefold()
        inv_df["_name_cf"] = inv_df["Product"].fillna("").astype(str).str.strip().str.casefold()

    sales_df = sales.copy() if sales is not None else pd.DataFrame()
    if not sales_df.empty:
        sales_df["Units Sold"] = pd.to_numeric(sales_df["Units Sold"], errors="coerce").fillna(0)

    branch_stats = []
    source_stock = 0

    for branch in BRANCHES:
        if inv_df.empty:
            branch_rows = pd.DataFrame()
            product_rows = pd.DataFrame()
        else:
            branch_rows = inv_df[inv_df["Branch"] == branch]
            if p_code and (branch_rows["_code_cf"] != "").any():
                product_rows = branch_rows[
                    (branch_rows["_code_cf"] == p_code)
                    | ((branch_rows["_code_cf"] == "") & (branch_rows["_name_cf"] == p_name))
                ]
            else:
                product_rows = branch_rows[branch_rows["_name_cf"] == p_name]

        product_stock = int(product_rows["Quantity"].sum()) if not product_rows.empty else 0
        total_branch_stock = int(branch_rows["Quantity"].sum()) if not branch_rows.empty else 0
        est_demand, demand_source = estimate_daily_sales(product_name or product_code, branch, sales)

        if not sales_df.empty:
            branch_sales_total = int(sales_df[sales_df["Branch"] == branch]["Units Sold"].sum())
        else:
            branch_sales_total = 0

        if branch == source_branch:
            source_stock = product_stock

        branch_stats.append({
            "Branch": branch,
            "Product Stock": product_stock,
            "Total Branch Stock": total_branch_stock,
            "Est. Daily Demand": round(float(est_demand), 2),
            "Demand Source": demand_source,
            "Branch Total Sales": branch_sales_total,
        })

    candidates = [b for b in branch_stats if b["Branch"] != source_branch]
    if not candidates:
        candidates = branch_stats

    candidates_sorted = sorted(
        candidates,
        key=lambda b: (
            b["Product Stock"],
            -b["Est. Daily Demand"],
            -b["Branch Total Sales"],
            b["Total Branch Stock"],
            b["Branch"],
        ),
    )
    best = candidates_sorted[0]

    min_stock = best["Product Stock"]
    tied_branches = [
        b["Branch"] for b in candidates_sorted
        if b["Product Stock"] == min_stock and b["Branch"] != best["Branch"]
    ]
    product_label = f"{product_name} ({product_code})" if product_code else str(product_name)

    if tied_branches:
        tied_text = ", ".join(tied_branches)
        reason = (
            f"{best['Branch']} is recommended because it has the lowest stock of {product_label} "
            f"({min_stock} unit(s), tied with {tied_text}) and ranks #1 among tied branches based on "
            f"estimated demand ({best['Est. Daily Demand']:.2f} units/day) and branch sales activity ({best['Branch Total Sales']} units sold)."
        )
    else:
        reason = (
            f"{best['Branch']} is recommended because it has the lowest stock of {product_label} among all other branches "
            f"({min_stock} unit(s) currently in {best['Branch']} vs {source_stock} unit(s) in {source_branch}), "
            f"with estimated daily demand of {best['Est. Daily Demand']:.2f} units/day ({best['Demand Source']})."
        )

    stats_by_branch = {b["Branch"]: b for b in branch_stats}

    return {
        "suggested_branch": best["Branch"],
        "suggested_branch_product_stock": best["Product Stock"],
        "source_branch_product_stock": source_stock,
        "suggested_branch_demand": best["Est. Daily Demand"],
        "tied_branches": tied_branches,
        "product_label": product_label,
        "reason": reason,
        "stats_by_branch": stats_by_branch,
        "branch_breakdown": [
            {
                "Branch": b["Branch"] + (" (Source)" if b["Branch"] == source_branch else ""),
                "Product Units in Branch": b["Product Stock"],
                "Est. Daily Demand (Units/Day)": b["Est. Daily Demand"],
                "Demand Basis": b["Demand Source"],
            }
            for b in sorted(
                branch_stats,
                key=lambda x: (x["Product Stock"], -x["Est. Daily Demand"], -x["Branch Total Sales"]),
            )
        ],
    }


def render_transfer_requests_page(inventory, all_inventory, sales, role, assigned_branch):
    render_page_header(
        "Inter-Branch Transfer Requests",
        "",
        badge_text="Approval Queue • AI Destination Assist" if role == "admin" else f"Origin • {assigned_branch}",
    )

    if role == "manager":
        form_col, list_col = st.columns([1.05, 1.35])
        with form_col:
            render_section_header("New Transfer Request", f"Submit a batch transfer request from {assigned_branch} to Admin.")
            available_inv = inventory[inventory["Quantity"] > 0].copy() if not inventory.empty else pd.DataFrame()
            if available_inv.empty:
                st.info("No available inventory batches with stock > 0 in your branch.")
            else:
                available_inv["_prod_code"] = available_inv["Product Code"].fillna("").astype(str).str.strip()
                available_inv["_prod_name"] = available_inv["Product"].fillna("").astype(str).str.strip()

                product_choices = {}
                for _, inv_row in available_inv.iterrows():
                    p_code = inv_row["_prod_code"]
                    p_name = inv_row["_prod_name"]
                    label = f"{p_code} — {p_name}" if p_code else p_name
                    if label not in product_choices:
                        product_choices[label] = (p_code, p_name)

                selected_product_label = st.selectbox(
                    "Product ID",
                    list(product_choices.keys()),
                    key=f"tr_product_{assigned_branch}",
                )
                sel_code, sel_name = product_choices[selected_product_label]

                if sel_code:
                    matching_batches = available_inv[
                        (available_inv["_prod_code"] == sel_code)
                        & (available_inv["_prod_name"] == sel_name)
                    ]
                else:
                    matching_batches = available_inv[available_inv["_prod_name"] == sel_name]

                batch_options = {
                    f"{b_row['Batch ID']} (Available: {int(b_row['Quantity'])} units, {int(b_row['Days Left'])}d left)": str(b_row["Batch ID"])
                    for _, b_row in matching_batches.iterrows()
                }
                selected_batch_label = st.selectbox(
                    "Batch ID",
                    list(batch_options.keys()),
                    key=f"tr_batch_{assigned_branch}",
                )
                selected_batch_id = batch_options[selected_batch_label]
                selected_batch_row = matching_batches[
                    matching_batches["Batch ID"].astype(str) == selected_batch_id
                ].iloc[0]
                available_qty = int(selected_batch_row["Quantity"])

                with st.form("transfer_request_form"):
                    transfer_quantity = st.number_input(
                        "Quantity to Transfer",
                        min_value=1,
                        max_value=max(1, available_qty),
                        value=min(1, available_qty),
                        step=1,
                    )
                    reason = st.text_area(
                        "Reason for Transfer",
                        placeholder="Describe urgency, overstock, or near-expiry reason...",
                    )
                    submit_request = st.form_submit_button("Submit Transfer Request", type="primary")

                if submit_request:
                    if transfer_quantity > available_qty:
                        st.error("Transfer quantity exceeds available stock.")
                    else:
                        create_transfer_request(
                            batch_id=selected_batch_id,
                            source_branch=assigned_branch,
                            destination_branch="",
                            quantity=int(transfer_quantity),
                            transport_cost=0.0,
                            product_code=sel_code,
                            product_name=sel_name,
                            reason=reason.strip(),
                        )
                        st.session_state.transfer_requests = get_all_transfer_requests()
                        st.success("Transfer request submitted to Admin. Admin will assign the destination branch.")
                        st.rerun()

        with list_col:
            render_section_header("Branch Transfer History", f"Requests involving {assigned_branch}.")
            requests = get_all_transfer_requests()
            st.session_state.transfer_requests = requests
            branch_requests = [
                request for request in requests
                if request.get("source_branch") == assigned_branch
                or request.get("destination_branch") == assigned_branch
            ]
            if branch_requests:
                history_rows = []
                for r in branch_requests:
                    history_rows.append({
                        "Request ID": f"TR-{r['id']:03d}",
                        "Product ID": r.get("product_code") or "—",
                        "Product": r.get("product_name") or "—",
                        "Batch ID": r.get("batch_id"),
                        "Source Branch": r.get("source_branch"),
                        "Destination Branch": r.get("destination_branch") or "Pending Admin Assignment",
                        "Quantity": r.get("quantity"),
                        "Status": r.get("status"),
                        "Reason": r.get("reason") or "",
                    })
                st.dataframe(pd.DataFrame(history_rows), width="stretch", hide_index=True)
            else:
                st.info("No transfer requests for your branch.")
    else:
        requests = get_all_transfer_requests()
        st.session_state.transfer_requests = requests
        pending_req = sum(1 for r in requests if r.get("status") == "Pending")
        approved_req = sum(1 for r in requests if r.get("status") == "Approved")
        rejected_req = sum(1 for r in requests if r.get("status") == "Rejected")

        render_kpi_cards(
            [
                {"label": "Total Requests", "value": len(requests), "sub": "All branches", "tone": "navy"},
                {"label": "Pending Approval", "value": pending_req, "sub": "Awaiting admin review", "tone": "amber"},
                {"label": "Approved", "value": approved_req, "sub": "Cleared requests", "tone": "teal"},
                {"label": "Rejected", "value": rejected_req, "sub": "Declined requests", "tone": "red"},
            ]
        )

        render_section_header("All Branch Requests", "Review manager transfer requests with AI-suggested destination branches.")

        if not requests:
            st.info("No transfer requests yet.")

        for index, request in enumerate(requests):
            req_db_id = request["id"]
            req_id = f"TR-{req_db_id:03d}"
            batch_id = str(request.get("batch_id", ""))
            product_code = str(request.get("product_code") or "").strip()
            product_name = str(request.get("product_name") or "").strip()

            if (not product_name or not product_code) and not all_inventory.empty:
                inv_match = all_inventory[all_inventory["Batch ID"].astype(str) == batch_id]
                if not inv_match.empty:
                    if not product_code:
                        product_code = str(inv_match.iloc[0].get("Product Code", "") or "").strip()
                    if not product_name:
                        product_name = str(inv_match.iloc[0].get("Product", "") or "").strip()

            product_display = f"{product_code} — {product_name}" if product_code else (product_name or batch_id)
            src = str(request.get("source_branch", ""))
            dst = str(request.get("destination_branch") or "").strip()
            qty = int(request.get("quantity", 0))
            status = str(request.get("status", "Pending"))
            reason_txt = str(request.get("reason") or "").strip()

            suggestion = suggest_transfer_destination(
                product_code=product_code,
                product_name=product_name or batch_id,
                source_branch=src,
                all_inventory=all_inventory,
                sales=sales,
            )
            ai_branch = suggestion["suggested_branch"]
            dst_badge = dst if dst else f"AI Suggested: {ai_branch}"
            dest_options = [b for b in BRANCHES if b != src]
            dest_key = f"tr_dest_select_{req_db_id}"

            if status == "Pending":
                selected_dest = st.session_state.get(dest_key, ai_branch)
                if selected_dest not in dest_options:
                    selected_dest = ai_branch
            else:
                selected_dest = dst if dst in dest_options else ai_branch

            sel_stats = suggestion["stats_by_branch"][selected_dest]
            ai_stats = suggestion["stats_by_branch"][ai_branch]
            prod_lbl = suggestion["product_label"]

            with st.container(border=True):
                c_info, c_act = st.columns([3, 1.35])
                with c_info:
                    st.markdown(
                        f"""
                        <div style="display:flex;flex-wrap:wrap;gap:0.6rem;align-items:center;margin-bottom:0.35rem;">
                            <strong style="color:#F1F5F9;">{html.escape(req_id)}</strong>
                            {status_badge_html(status)}
                            <span class="header-badge">{html.escape(product_display)}</span>
                            <span class="header-badge">Batch: {html.escape(batch_id)}</span>
                            <span class="header-badge">{html.escape(src)} → {html.escape(dst_badge)}</span>
                            <span class="header-badge">Qty: {qty}</span>
                        </div>
                        """,
                        unsafe_allow_html=True,
                    )
                    if reason_txt:
                        st.caption(f"Manager Reason: {reason_txt}")

                    s1, s2, s3 = st.columns(3)
                    s1.metric("AI Suggested Destination", ai_branch)
                    s2.metric(
                        f"Stock in {selected_dest} ({product_name or product_code})",
                        f"{sel_stats['Product Stock']} units",
                    )
                    s3.metric(
                        f"Est. Daily Demand in {selected_dest}",
                        f"{sel_stats['Est. Daily Demand']:.2f} / day",
                    )

                    if selected_dest == ai_branch:
                        st.info(f"AI Reason ({ai_branch}): {suggestion['reason']}")
                    elif sel_stats["Product Stock"] > ai_stats["Product Stock"]:
                        st.warning(
                            f"Why {selected_dest} is NOT AI-suggested: {selected_dest} already has "
                            f"{sel_stats['Product Stock']} unit(s) of {prod_lbl} in stock "
                            f"(est. demand: {sel_stats['Est. Daily Demand']:.2f} units/day), whereas "
                            f"{ai_branch} has only {ai_stats['Product Stock']} unit(s). "
                            f"AI recommends sending to {ai_branch} because it has the lowest count of {prod_lbl}."
                        )
                    else:
                        st.warning(
                            f"Why {selected_dest} is NOT #1 AI-suggested: {selected_dest} also has "
                            f"{sel_stats['Product Stock']} unit(s) of {prod_lbl} (same as {ai_branch}), "
                            f"but {ai_branch} is ranked ahead of {selected_dest} due to higher product demand / branch sales activity "
                            f"({ai_stats['Est. Daily Demand']:.2f} units/day, {ai_stats['Branch Total Sales']} store sales in {ai_branch} "
                            f"vs {sel_stats['Est. Daily Demand']:.2f} units/day, {sel_stats['Branch Total Sales']} store sales in {selected_dest})."
                        )

                    with st.expander(f"View {product_name or product_display} Stock Across All Branches"):
                        st.dataframe(
                            pd.DataFrame(suggestion["branch_breakdown"]),
                            width="stretch",
                            hide_index=True,
                        )

                with c_act:
                    if status == "Pending":
                        default_idx = dest_options.index(ai_branch) if ai_branch in dest_options else 0
                        chosen_dest = st.selectbox(
                            "Destination Branch",
                            dest_options,
                            index=default_idx,
                            key=dest_key,
                        )
                        left, right = st.columns(2)
                        if left.button("Approve", key=f"approve_{req_db_id}_{index}", type="primary", width="stretch"):
                            update_transfer_request_status(
                                req_db_id,
                                "Approved",
                                destination_branch=chosen_dest,
                                admin_username=st.session_state.get("username", "admin"),
                            )
                            st.session_state.transfer_requests = get_all_transfer_requests()
                            st.success(
                                f"Transfer {req_id} approved. Notifications sent to {src} and {chosen_dest}."
                            )
                            st.rerun()
                        if right.button("Reject", key=f"reject_{req_db_id}_{index}", width="stretch"):
                            update_transfer_request_status(
                                req_db_id,
                                "Rejected",
                                destination_branch="",
                                admin_username=st.session_state.get("username", "admin"),
                            )
                            st.session_state.transfer_requests = get_all_transfer_requests()
                            st.rerun()

    st.caption(
        "Transfer requests are saved in SQLite; approving assigns the destination and notifies both source and destination branches."
    )


def main():
    inject_custom_css()
    initialise_data()

    if not st.session_state.get("logged_in", False):
        login_screen()
        return

    username = st.session_state.username
    role = st.session_state.role
    assigned_branch = st.session_state.branch

    if role == "admin":
        pages = [
            "Dashboard",
            "Inventory",
            "Recovery Analysis",
            "Admin Decision Center",
            "Transfer Requests",
        ]
    else:
        pages = [
            "Dashboard",
            "Inventory",
            "My Notifications",
            "Transfer Requests",
        ]

    if st.session_state.get("current_page") not in pages:
        st.session_state.current_page = pages[0]

    page = render_top_navbar(
        username=username,
        role=role,
        assigned_branch=assigned_branch,
        pages=pages,
        current_page=st.session_state.current_page,
    )

    all_inventory = st.session_state.inventory.copy()
    inventory = all_inventory.copy()
    sales = st.session_state.sales.copy()

    if role == "manager":
        inventory = inventory[
            inventory["Branch"] == assigned_branch
        ].copy()

    if page == "Dashboard":
        render_dashboard_page(inventory, all_inventory, sales, role, assigned_branch)
    elif page == "Inventory":
        render_inventory_page(inventory, all_inventory, username, role, assigned_branch)
    elif page == "Recovery Analysis":
        render_recovery_analysis_page(inventory, sales)
    elif page == "Admin Decision Center":
        render_admin_decision_center(all_inventory, sales, username, role)
    elif page == "My Notifications":
        render_notifications_page(assigned_branch)
    elif page == "Transfer Requests":
        render_transfer_requests_page(inventory, all_inventory, sales, role, assigned_branch)


if __name__ == "__main__":
    main()
