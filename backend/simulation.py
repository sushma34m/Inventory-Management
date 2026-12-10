
import numpy as np

from backend.recovery_engine import compare_recovery_actions
from backend.transport import check_transfer_feasibility


def _evaluate_allocation_vector(
    q_k,
    q_t,
    q_m,
    q_r,
    selling_price,
    unit_cost,
    markdown_discount_rate,
    return_recovery_rate,
    keep_cap,
    md_total_cap,
    dest_cap,
    tr_trip_cost,
    ret_handling_cost,
    lambda_risk,
    simulations,
    quantity,
):
    sold_k = np.minimum(q_k, keep_cap)
    rem_md_cap = np.maximum(0.0, md_total_cap - sold_k)
    sold_m = np.minimum(q_m, rem_md_cap)
    sold_t = np.minimum(q_t, dest_cap)

    rev_k = sold_k * selling_price
    rev_m = sold_m * (selling_price * (1.0 - markdown_discount_rate))
    if q_t > 0:
        rev_t = sold_t * selling_price - tr_trip_cost
    else:
        rev_t = 0.0

    if q_r > 0:
        rev_r = np.maximum(0.0, q_r * unit_cost * return_recovery_rate - ret_handling_cost)
    else:
        rev_r = 0.0

    total_rev = rev_k + rev_m + rev_t + rev_r
    avg_rec = float(np.mean(total_rev))
    std_rec = float(np.std(total_rev))
    risk_score = avg_rec - lambda_risk * std_rec

    recovered_units = sold_k + sold_m + sold_t + float(q_r)
    expired_units = np.maximum(0.0, float(quantity) - recovered_units)

    return {
        "total_rev": total_rev,
        "average_recovery": avg_rec,
        "downside_risk": std_rec,
        "risk_score": risk_score,
        "expected_expired_units": float(np.mean(expired_units)),
        "expected_recovered_units": float(np.mean(recovered_units)),
        "avg_rev_k": float(np.mean(rev_k)),
        "avg_rev_t": float(np.mean(rev_t)) if q_t > 0 else 0.0,
        "avg_rev_m": float(np.mean(rev_m)),
        "avg_rev_r": float(np.mean(rev_r)) if q_r > 0 else 0.0,
        "avg_sold_k": float(np.mean(sold_k)),
        "avg_sold_t": float(np.mean(sold_t)),
        "avg_sold_m": float(np.mean(sold_m)),
    }


def _optimize_partial_allocation(
    quantity,
    selling_price,
    unit_cost,
    days_left,
    source_daily_demand,
    destination_daily_demand,
    distance_km,
    cost_per_km,
    handling_cost,
    return_accepted,
    return_recovery_rate,
    markdown_discount_rate,
    markdown_demand_uplift,
    simulations,
    lambda_risk,
    rng,
    base_transport_days,
    transfer_eligible,
    condition_status,
):
    warnings = []
    cond = str(condition_status or "Good").strip().casefold()

    if quantity <= 0:
        return {
            "allocated_quantities": {
                "Keep": 0, "Transportation": 0, "Markdown": 0, "Distributor Return": 0, "Unallocated": 0
            },
            "is_split": False,
            "has_feasible_recovery": False,
            "average_recovery": 0.0,
            "risk_score": 0.0,
            "downside_risk": 0.0,
            "cvar_10": 0.0,
            "worst_case_recovery": 0.0,
            "expected_expired_units": 0.0,
            "expected_recovered_units": 0.0,
            "action_contributions": {},
            "feasibility_warnings": ["Out of stock (0 units available)."],
            "reason": "No units available to allocate.",
        }

    if days_left < 0:
        warnings.append(f"Batch already expired ({days_left} days left); retail sale, markdown, transfer, and return are blocked.")
        return {
            "allocated_quantities": {
                "Keep": 0, "Transportation": 0, "Markdown": 0, "Distributor Return": 0, "Unallocated": int(quantity)
            },
            "is_split": False,
            "has_feasible_recovery": False,
            "average_recovery": 0.0,
            "risk_score": 0.0,
            "downside_risk": 0.0,
            "cvar_10": 0.0,
            "worst_case_recovery": 0.0,
            "expected_expired_units": float(quantity),
            "expected_recovered_units": 0.0,
            "action_contributions": {},
            "feasibility_warnings": warnings,
            "reason": "No feasible recovery action: product is past expiry and marked for disposal.",
        }

    if cond == "damaged":
        warnings.append("Stock condition is Damaged; retail sale, markdown, transfer, and distributor return are not permitted.")
        return {
            "allocated_quantities": {
                "Keep": 0, "Transportation": 0, "Markdown": 0, "Distributor Return": 0, "Unallocated": int(quantity)
            },
            "is_split": False,
            "has_feasible_recovery": False,
            "average_recovery": 0.0,
            "risk_score": 0.0,
            "downside_risk": 0.0,
            "cvar_10": 0.0,
            "worst_case_recovery": 0.0,
            "expected_expired_units": float(quantity),
            "expected_recovered_units": 0.0,
            "action_contributions": {},
            "feasibility_warnings": warnings,
            "reason": "No feasible recovery action: damaged batch marked for write-off/disposal.",
        }

    # Check action-level feasibility constraints
    allow_keep = source_daily_demand > 0 and selling_price > 0
    allow_md = source_daily_demand > 0 and selling_price * (1.0 - markdown_discount_rate) > 0
    allow_tr = True
    if not transfer_eligible:
        allow_tr = False
        warnings.append("Transfer disabled for this batch.")
    elif destination_daily_demand <= 0:
        allow_tr = False
        warnings.append("No recipient branch with positive demand available for transfer.")
    else:
        check_days = int(base_transport_days) if base_transport_days is not None else 1
        tf_check = check_transfer_feasibility(days_left=days_left, transport_days=check_days)
        if not tf_check["feasible"]:
            allow_tr = False
            warnings.append(f"Transfer blocked: {tf_check['message']} (days left: {days_left}d, transit: {check_days}d).")

    allow_ret = bool(return_accepted) and return_recovery_rate > 0 and (unit_cost * return_recovery_rate > 0)
    if not return_accepted:
        warnings.append("Distributor return is not permitted for this batch.")

    if not any([allow_keep, allow_md, allow_tr, allow_ret]):
        warnings.append("Zero local demand, no feasible transfer route, and distributor return not permitted.")
        return {
            "allocated_quantities": {
                "Keep": 0, "Transportation": 0, "Markdown": 0, "Distributor Return": 0, "Unallocated": int(quantity)
            },
            "is_split": False,
            "has_feasible_recovery": False,
            "average_recovery": 0.0,
            "risk_score": 0.0,
            "downside_risk": 0.0,
            "cvar_10": 0.0,
            "worst_case_recovery": 0.0,
            "expected_expired_units": float(quantity),
            "expected_recovered_units": 0.0,
            "action_contributions": {},
            "feasibility_warnings": warnings,
            "reason": "No feasible recovery action under current demand, transit, and supplier return constraints.",
        }

    # Generate period-level Monte Carlo samples using exact cumulative Poisson horizon
    src_eff_days = max(1, days_left)
    keep_cap = rng.poisson(max(0.0, source_daily_demand * src_eff_days), size=simulations).astype(float)
    md_uplift_extra = rng.poisson(
        max(0.0, source_daily_demand * markdown_demand_uplift * src_eff_days), size=simulations
    ).astype(float)
    md_total_cap = keep_cap + md_uplift_extra

    if base_transport_days is None:
        t_days_arr = rng.choice([1, 2, 3], size=simulations, p=[0.70, 0.20, 0.10])
    else:
        b_td = max(1, int(base_transport_days))
        t_days_arr = rng.choice([b_td, b_td + 1], size=simulations, p=[0.85, 0.15])

    tr_sell_days = np.maximum(0, days_left - t_days_arr)
    dest_cap = np.where(
        tr_sell_days > 0,
        rng.poisson(np.maximum(0.0, destination_daily_demand * tr_sell_days)).astype(float),
        0.0,
    )
    cpk_arr = np.maximum(0.0, rng.normal(cost_per_km, max(0.0, cost_per_km * 0.10), size=simulations))
    hc_arr = np.maximum(0.0, rng.normal(handling_cost, max(0.0, handling_cost * 0.10), size=simulations))
    tr_trip_cost = distance_km * cpk_arr + hc_arr

    def _score(vec):
        qk, qt, qm, qr = vec
        res = _evaluate_allocation_vector(
            qk, qt, qm, qr,
            selling_price, unit_cost, markdown_discount_rate, return_recovery_rate,
            keep_cap, md_total_cap, dest_cap, tr_trip_cost, hc_arr,
            lambda_risk, simulations, quantity,
        )
        # Rank primarily by risk-aware score, breaking ties cleanly via avg recovery and fewer expired units
        return (round(res["risk_score"], 4), round(res["average_recovery"], 4), -res["expected_expired_units"]), res

    # Fast greedy allocation starting from zero, allowing multi-unit jump for fixed-cost actions
    q = [0, 0, 0, 0]  # [Keep, Transportation, Markdown, Distributor Return]
    allowed = [allow_keep, allow_tr, allow_md, allow_ret]

    # Seed candidate check: try both incremental allocation from 0 and single-action starters
    best_overall_vec = [0, 0, 0, 0]
    best_overall_key, best_overall_res = _score(best_overall_vec)

    seed_vectors = [[0, 0, 0, 0]]
    for idx in range(4):
        if allowed[idx]:
            sv = [0, 0, 0, 0]
            sv[idx] = int(quantity)
            seed_vectors.append(sv)

    for start_vec in seed_vectors:
        cur = list(start_vec)
        assigned = sum(cur)
        cur_key, cur_res = _score(cur)

        # Phase 1: Assign remaining units (handling fixed setup cost with batch jumps when currently 0)
        while assigned < quantity:
            rem = quantity - assigned
            best_step_vec = None
            best_step_key = cur_key

            for i in range(4):
                if not allowed[i]:
                    continue
                # Step +1 always tried; if action currently 0 and has fixed cost (Transfer/Return), also try jump sizes
                steps_to_try = [1]
                if cur[i] == 0 and i in (1, 3):
                    for jmp in (3, 5, 8, rem):
                        if 1 < jmp <= rem and jmp not in steps_to_try:
                            steps_to_try.append(jmp)
                for stp in steps_to_try:
                    cand = list(cur)
                    cand[i] += stp
                    ck, cr = _score(cand)
                    if ck > best_step_key:
                        best_step_key = ck
                        best_step_vec = cand

            if best_step_vec is None:
                break
            cur = best_step_vec
            cur_key = best_step_key
            assigned = sum(cur)

        # Phase 2: Local 1-unit swaps across active actions to ensure global optimality of the split
        for _ in range(quantity * 2):
            improved = False
            for i in range(4):
                if cur[i] <= 0:
                    continue
                for j in range(4):
                    if i == j or not allowed[j]:
                        continue
                    cand = list(cur)
                    cand[i] -= 1
                    cand[j] += 1
                    ck, _ = _score(cand)
                    if ck > cur_key:
                        cur = cand
                        cur_key = ck
                        improved = True
                        break
                if improved:
                    break
            if not improved:
                break

        if cur_key > best_overall_key:
            best_overall_key = cur_key
            best_overall_vec = cur
            _, best_overall_res = _score(cur)

    qk, qt, qm, qr = best_overall_vec
    qu = max(0, int(quantity - (qk + qt + qm + qr)))
    total_rev = best_overall_res["total_rev"]
    sorted_rev = np.sort(total_rev)
    lower_count = max(1, int(np.ceil(simulations * 0.10)))
    cvar_10 = float(np.mean(sorted_rev[:lower_count]))

    alloc_map = {
        "Keep": int(qk),
        "Transportation": int(qt),
        "Markdown": int(qm),
        "Distributor Return": int(qr),
        "Unallocated": int(qu),
    }
    active_actions = [k for k in ("Keep", "Transportation", "Markdown", "Distributor Return") if alloc_map[k] > 0]
    is_split = len(active_actions) > 1
    has_feasible = bool(active_actions) and best_overall_res["average_recovery"] > 0

    if not active_actions:
        alloc_map["Unallocated"] = int(quantity)
        warnings.append("No action generated positive expected net recovery.")

    contributions = {
        "Keep": {"units": int(qk), "expected_sold": round(best_overall_res["avg_sold_k"], 2), "expected_recovery": round(best_overall_res["avg_rev_k"], 2)},
        "Transportation": {"units": int(qt), "expected_sold": round(best_overall_res["avg_sold_t"], 2), "expected_recovery": round(best_overall_res["avg_rev_t"], 2)},
        "Markdown": {"units": int(qm), "expected_sold": round(best_overall_res["avg_sold_m"], 2), "expected_recovery": round(best_overall_res["avg_rev_m"], 2)},
        "Distributor Return": {"units": int(qr), "expected_sold": float(qr), "expected_recovery": round(best_overall_res["avg_rev_r"], 2)},
    }

    if is_split:
        parts = [f"{k}: {alloc_map[k]} units" for k in active_actions]
        reason = f"Monte Carlo risk-aware split allocation across {quantity} units — " + ", ".join(parts) + "."
    elif active_actions:
        act0 = active_actions[0]
        reason = f"Monte Carlo risk-aware optimization allocated {alloc_map[act0]} of {quantity} units to {act0}."
    else:
        reason = "No feasible recovery action generated positive expected net recovery."

    return {
        "allocated_quantities": alloc_map,
        "active_actions": active_actions,
        "is_split": is_split,
        "has_feasible_recovery": has_feasible,
        "average_recovery": round(best_overall_res["average_recovery"], 2),
        "risk_score": round(best_overall_res["risk_score"], 2),
        "downside_risk": round(best_overall_res["downside_risk"], 2),
        "cvar_10": round(cvar_10, 2),
        "worst_case_recovery": round(float(np.min(total_rev)), 2),
        "expected_expired_units": round(best_overall_res["expected_expired_units"], 2),
        "expected_recovered_units": round(best_overall_res["expected_recovered_units"], 2),
        "action_contributions": contributions,
        "feasibility_warnings": warnings,
        "reason": reason,
    }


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
    base_transport_days=None,
    transfer_eligible=True,
    condition_status="Good",
    enable_partial_allocation=True,
):
    rng = np.random.default_rng(seed)

    actions = [
        "Keep",
        "Markdown",
        "Transportation",
        "Distributor Return"
    ]

    recovery_values = {
        action: [] for action in actions
    }

    expired_values = {
        action: [] for action in actions
    }

    feasible_counts = {
        action: 0 for action in actions
    }

    recommendation_counts = {
        action: 0 for action in actions
    }

    is_damaged = str(condition_status or "Good").strip().casefold() == "damaged"
    effective_return_accepted = bool(return_accepted) and not is_damaged

    for _ in range(simulations):

        source_demand = max(
            0,
            int(rng.poisson(max(0, source_daily_demand)))
        )

        destination_demand = max(
            0,
            int(rng.poisson(max(0, destination_daily_demand)))
        )

        if base_transport_days is None:
            transport_days = int(
                rng.choice([1, 2, 3], p=[0.70, 0.20, 0.10])
            )
        else:
            b_td = max(1, int(base_transport_days))
            transport_days = int(
                rng.choice([b_td, b_td + 1], p=[0.85, 0.15])
            )

        random_cost_per_km = max(
            0,
            rng.normal(cost_per_km, cost_per_km * 0.10)
        )

        random_handling_cost = max(
            0,
            rng.normal(handling_cost, handling_cost * 0.10)
        )

        if days_left < 0 or is_damaged:
            keep_units = 0
            keep_recovery = 0.0
        else:
            keep_units = min(
                quantity,
                source_demand * days_left
            )
            keep_recovery = keep_units * selling_price

        recovery_values["Keep"].append(keep_recovery)

        expired_values["Keep"].append(
            quantity - keep_units
        )

        if keep_recovery > 0:
            feasible_counts["Keep"] += 1

        report = compare_recovery_actions(
            quantity=quantity,
            selling_price=selling_price,
            unit_cost=unit_cost,
            days_left=days_left,
            source_daily_demand=source_demand,
            destination_daily_demand=destination_demand,
            distance_km=distance_km,
            cost_per_km=random_cost_per_km,
            handling_cost=random_handling_cost,
            return_accepted=effective_return_accepted,
            return_recovery_rate=return_recovery_rate,
            markdown_discount_rate=markdown_discount_rate,
            markdown_demand_uplift=markdown_demand_uplift,
            transport_days=transport_days
        )

        scenario_recoveries = {
            "Keep": keep_recovery
        }

        for option in report["options"]:

            action = option["action"]

            option_feasible = bool(option["feasible"]) and not is_damaged
            if action == "Transportation" and not transfer_eligible:
                option_feasible = False

            recovery = (
                option["estimated_recovery"]
                if option_feasible
                else 0.0
            )

            recovery_values[action].append(recovery)

            if action == "Distributor Return":
                expired = (
                    0 if option_feasible else quantity
                )
            else:
                sold_units = option.get("estimated_units_sold", 0) if option_feasible else 0
                expired = quantity - sold_units

            expired_values[action].append(
                max(0, expired)
            )

            if option_feasible:
                feasible_counts[action] += 1

            scenario_recoveries[action] = recovery

        positive_actions = {
            action: recovery
            for action, recovery in scenario_recoveries.items()
            if recovery > 0
        }

        if positive_actions:
            scenario_best = max(
                positive_actions,
                key=positive_actions.get
            )

            recommendation_counts[scenario_best] += 1

    results = {}

    for action in actions:

        recoveries = np.array(
            recovery_values[action],
            dtype=float
        )

        expired = np.array(
            expired_values[action],
            dtype=float
        )

        average_recovery = float(
            np.mean(recoveries)
        )

        downside_std = float(
            np.std(recoveries)
        )

        risk_score = (
            average_recovery
            - lambda_risk * downside_std
        )

        sorted_recoveries = np.sort(recoveries)

        lower_count = max(
            1,
            int(np.ceil(simulations * 0.10))
        )

        cvar_10 = float(
            np.mean(sorted_recoveries[:lower_count])
        )

        results[action] = {
            "average_recovery": round(
                average_recovery, 2
            ),
            "risk_score": round(
                risk_score, 2
            ),
            "downside_risk": round(
                downside_std, 2
            ),
            "cvar_10": round(
                cvar_10, 2
            ),
            "worst_case_recovery": round(
                float(np.min(recoveries)), 2
            ),
            "expected_expired_units": round(
                float(np.mean(expired)), 2
            ),
            "feasibility_rate_percent": round(
                feasible_counts[action]
                / simulations * 100,
                2
            ),
            "recommendation_count": (
                recommendation_counts[action]
            ),
            "recommendation_rate_percent": round(
                recommendation_counts[action]
                / simulations * 100,
                2
            )
        }

    feasible_actions = [
        action
        for action in actions
        if results[action]["feasibility_rate_percent"] > 0
    ]

    if feasible_actions:

        best_action = max(
            feasible_actions,
            key=lambda action: results[action]["risk_score"]
        )

    else:
        best_action = None

    partial_allocation = None
    if enable_partial_allocation:
        alloc_rng = np.random.default_rng(seed + 1009 if seed is not None else None)
        partial_allocation = _optimize_partial_allocation(
            quantity=quantity,
            selling_price=selling_price,
            unit_cost=unit_cost,
            days_left=days_left,
            source_daily_demand=source_daily_demand,
            destination_daily_demand=destination_daily_demand,
            distance_km=distance_km,
            cost_per_km=cost_per_km,
            handling_cost=handling_cost,
            return_accepted=effective_return_accepted,
            return_recovery_rate=return_recovery_rate,
            markdown_discount_rate=markdown_discount_rate,
            markdown_demand_uplift=markdown_demand_uplift,
            simulations=simulations,
            lambda_risk=lambda_risk,
            rng=alloc_rng,
            base_transport_days=base_transport_days,
            transfer_eligible=transfer_eligible,
            condition_status=condition_status,
        )

    return {
        "simulation_count": simulations,
        "results": results,
        "recommended_action": best_action,
        "recommendation_count": (
            recommendation_counts.get(best_action, 0)
            if best_action else 0
        ),
        "no_feasible_actions": (
            simulations
            if not feasible_actions
            else 0
        ),
        "partial_allocation": partial_allocation,
    }
