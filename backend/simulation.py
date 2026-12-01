import numpy as np

from backend.recovery_engine import compare_recovery_actions


def run_monte_carlo(
    quantity,
    selling_price,
    unit_cost,
    days_left,
    source_daily_demand,
    destination_daily_demand,
    distance_km,
    cost_per_km,
    handling_cost=0,
    return_accepted=True,
    return_recovery_rate=0.50,
    markdown_discount_rate=0.25,
    markdown_demand_uplift=0.25,
    simulations=1000,
    seed=42,
    lambda_risk=0.75,
    keep_demand_coverage=0.80,
    transfer_demand_coverage=0.80,
):
    """
    Compare recovery actions and create a practical unit allocation.

    Allocation policy:
    - Keep 80% of forecast source-branch demand until expiry.
    - Transfer 80% of forecast destination-branch demand after average transit time.
    - Return the remaining surplus when distributor returns are permitted.
    - If returns are not permitted, classify the remainder as markdown / at-risk.

    Monte Carlo trials sample daily demand from Poisson distributions.
    The 80% coverage is a conservative planning assumption, not a guarantee.
    """

    quantity = int(quantity)

    if quantity <= 0:
        raise ValueError(
            "Monte Carlo simulation requires a positive stock quantity."
        )

    days_left = max(0, int(days_left))
    source_daily_demand = max(0.0, float(source_daily_demand))
    destination_daily_demand = max(0.0, float(destination_daily_demand))
    simulations = max(1, int(simulations))

    if not 0 <= keep_demand_coverage <= 1:
        raise ValueError("keep_demand_coverage must be between 0 and 1.")
    if not 0 <= transfer_demand_coverage <= 1:
        raise ValueError("transfer_demand_coverage must be between 0 and 1.")

    rng = np.random.default_rng(seed)

    actions = ["Keep", "Markdown", "Transportation", "Distributor Return"]
    recovery_values = {action: [] for action in actions}
    expired_values = {action: [] for action in actions}
    feasible_counts = {action: 0 for action in actions}
    recommendation_counts = {action: 0 for action in actions}

    # A typical transfer takes 1.4 days under the 1/2/3-day transit model.
    average_transport_days = 1.4
    source_horizon_demand = source_daily_demand * days_left
    destination_selling_days = max(0.0, days_left - average_transport_days)
    destination_horizon_demand = destination_daily_demand * destination_selling_days

    keep_units = min(
        quantity,
        int(np.ceil(source_horizon_demand * keep_demand_coverage))
    )

    surplus_after_keep = max(0, quantity - keep_units)

    transfer_units = min(
        surplus_after_keep,
        int(np.ceil(destination_horizon_demand * transfer_demand_coverage))
    )

    remaining_after_transfer = max(0, surplus_after_keep - transfer_units)
    return_units = remaining_after_transfer if return_accepted else 0
    markdown_or_at_risk_units = remaining_after_transfer if not return_accepted else 0

    source_sales_samples = []
    destination_sales_samples = []
    kept_stock_sold_samples = []
    transfer_stock_sold_samples = []

    for _ in range(simulations):
        source_total_demand = int(
            rng.poisson(source_daily_demand * days_left)
        )
        destination_total_demand = int(
            rng.poisson(destination_daily_demand * destination_selling_days)
        )

        source_sales_samples.append(source_total_demand)
        destination_sales_samples.append(destination_total_demand)
        kept_stock_sold_samples.append(min(keep_units, source_total_demand))
        transfer_stock_sold_samples.append(min(transfer_units, destination_total_demand))

        sampled_source_daily = max(
            0, int(rng.poisson(source_daily_demand))
        )
        sampled_destination_daily = max(
            0, int(rng.poisson(destination_daily_demand))
        )

        transport_days = int(rng.choice([1, 2, 3], p=[0.70, 0.20, 0.10]))
        random_cost_per_km = max(
            0, rng.normal(cost_per_km, abs(cost_per_km) * 0.10)
        )
        random_handling_cost = max(
            0, rng.normal(handling_cost, abs(handling_cost) * 0.10)
        )

        keep_sold = min(
            quantity,
            sampled_source_daily * days_left
        )
        keep_recovery = keep_sold * selling_price

        recovery_values["Keep"].append(keep_recovery)
        expired_values["Keep"].append(quantity - keep_sold)
        if keep_sold > 0:
            feasible_counts["Keep"] += 1

        report = compare_recovery_actions(
            quantity=quantity,
            selling_price=selling_price,
            unit_cost=unit_cost,
            days_left=days_left,
            source_daily_demand=sampled_source_daily,
            destination_daily_demand=sampled_destination_daily,
            distance_km=distance_km,
            cost_per_km=random_cost_per_km,
            handling_cost=random_handling_cost,
            return_accepted=return_accepted,
            return_recovery_rate=return_recovery_rate,
            markdown_discount_rate=markdown_discount_rate,
            markdown_demand_uplift=markdown_demand_uplift,
            transport_days=transport_days
        )

        scenario_recoveries = {"Keep": keep_recovery}

        for option in report["options"]:
            action = option["action"]
            recovery = (
                option["estimated_recovery"] if option["feasible"] else 0.0
            )
            recovery_values[action].append(recovery)

            if action == "Distributor Return":
                expired = 0 if option["feasible"] else quantity
            else:
                sold_units = option.get("estimated_units_sold", 0)
                expired = quantity - sold_units

            expired_values[action].append(max(0, expired))

            if option["feasible"]:
                feasible_counts[action] += 1
            scenario_recoveries[action] = recovery

        positive_actions = {
            action: value
            for action, value in scenario_recoveries.items()
            if value > 0
        }
        if positive_actions:
            best_action = max(positive_actions, key=positive_actions.get)
            recommendation_counts[best_action] += 1

    results = {}
    for action in actions:
        recoveries = np.asarray(recovery_values[action], dtype=float)
        expired = np.asarray(expired_values[action], dtype=float)

        average_recovery = float(np.mean(recoveries))
        downside_std = float(np.std(recoveries))
        risk_score = average_recovery - lambda_risk * downside_std

        sorted_recoveries = np.sort(recoveries)
        lower_count = max(1, int(np.ceil(simulations * 0.10)))
        cvar_10 = float(np.mean(sorted_recoveries[:lower_count]))

        results[action] = {
            "average_recovery": round(average_recovery, 2),
            "risk_score": round(risk_score, 2),
            "downside_risk": round(downside_std, 2),
            "cvar_10": round(cvar_10, 2),
            "worst_case_recovery": round(float(np.min(recoveries)), 2),
            "expected_expired_units": round(float(np.mean(expired)), 2),
            "feasibility_rate_percent": round(feasible_counts[action] / simulations * 100, 2),
            "recommendation_count": recommendation_counts[action],
            "recommendation_rate_percent": round(recommendation_counts[action] / simulations * 100, 2),
        }

    feasible_actions = [
        action for action in actions
        if results[action]["feasibility_rate_percent"] > 0
    ]
    best_action = (
        max(feasible_actions, key=lambda action: results[action]["risk_score"])
        if feasible_actions else None
    )

    source_sales_samples = np.asarray(source_sales_samples, dtype=float)
    destination_sales_samples = np.asarray(destination_sales_samples, dtype=float)
    kept_stock_sold_samples = np.asarray(kept_stock_sold_samples, dtype=float)
    transfer_stock_sold_samples = np.asarray(transfer_stock_sold_samples, dtype=float)

    allocation = {
        "keep_units": int(keep_units),
        "transfer_units": int(transfer_units),
        "return_units": int(return_units),
        "markdown_or_at_risk_units": int(markdown_or_at_risk_units),
        "source_expected_demand": round(float(np.mean(source_sales_samples)), 2),
        "source_demand_p10": round(float(np.percentile(source_sales_samples, 10)), 2),
        "source_demand_p90": round(float(np.percentile(source_sales_samples, 90)), 2),
        "destination_expected_demand": round(float(np.mean(destination_sales_samples)), 2),
        "expected_kept_units_sold": round(float(np.mean(kept_stock_sold_samples)), 2),
        "probability_keep_stock_sells_out_percent": round(
            float(np.mean(source_sales_samples >= keep_units) * 100), 2
        ) if keep_units else 0.0,
        "expected_transferred_units_sold": round(float(np.mean(transfer_stock_sold_samples)), 2),
        "probability_transfer_stock_sells_out_percent": round(
            float(np.mean(destination_sales_samples >= transfer_units) * 100), 2
        ) if transfer_units else 0.0,
        "keep_demand_coverage_percent": round(keep_demand_coverage * 100, 1),
        "transfer_demand_coverage_percent": round(transfer_demand_coverage * 100, 1),
        "return_accepted": bool(return_accepted),
    }

    return {
        "simulation_count": simulations,
        "results": results,
        "allocation": allocation,
        "recommended_action": best_action,
        "recommendation_count": recommendation_counts.get(best_action, 0) if best_action else 0,
        "no_feasible_actions": simulations if not feasible_actions else 0,
    }
