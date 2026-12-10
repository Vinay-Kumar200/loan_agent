"""Co-applicant impact analysis and shortfall-bridging recommendation engine."""

from __future__ import annotations

import math
from typing import Any, Dict, List, Optional

from services.eligibility_engine import evaluate_all_lenders, load_lender_rules
from services.emi_calculator import calculate_emi


def _estimate_required_coapplicant_income(
    applicant: Dict[str, Any],
    lender: Dict[str, Any],
    coapplicant_emi: float = 0.0,
) -> Optional[float]:
    """Estimate minimum co-applicant monthly net income needed to qualify for requested loan."""
    if not lender.get("allows_coapplicant", False):
        return None

    employment_type = str(applicant.get("employment_type") or "")
    if employment_type not in lender.get("employment_types", []):
        return None

    requested_loan = float(applicant.get("requested_loan_amount") or 0.0)
    max_cap = float(lender["max_loan_amount"])
    if requested_loan <= 0 or requested_loan > max_cap:
        return None

    preferred_tenure = float(applicant.get("preferred_tenure_years") or 20)
    tenure = max(float(lender["min_tenure_years"]), min(preferred_tenure, float(lender["max_tenure_years"])))
    required_loan_emi = calculate_emi(requested_loan, float(lender["interest_rate"]), tenure)

    primary_income = float(applicant.get("monthly_income") or 0.0)
    primary_emi = float(applicant.get("existing_emi") or 0.0)
    max_foir_ratio = float(lender["max_foir"]) / 100.0
    if max_foir_ratio <= 0:
        return None

    total_required_emi = required_loan_emi + primary_emi + float(coapplicant_emi)
    required_combined_income_for_foir = total_required_emi / max_foir_ratio
    required_combined_income = max(required_combined_income_for_foir, float(lender["min_income"]))

    needed_co_income = max(0.0, required_combined_income - primary_income)
    return float(math.ceil(needed_co_income / 500.0) * 500)


def analyze_coapplicant_impact(
    applicant: Dict[str, Any],
    lenders: Optional[List[Dict[str, Any]]] = None,
) -> Dict[str, Any]:
    """Compare single-applicant vs co-applicant eligibility across all configured lenders."""
    rules = lenders if lenders is not None else load_lender_rules()

    baseline = evaluate_all_lenders(applicant, lenders=rules, use_coapplicant=False)
    co_income = float(applicant.get("coapplicant_income") or 0.0)
    co_emi = float(applicant.get("coapplicant_emi") or 0.0)

    with_coapplicant = evaluate_all_lenders(applicant, lenders=rules, use_coapplicant=True)

    baseline_by_id = {r["lender_id"]: r for r in baseline["results"]}
    co_by_id = {r["lender_id"]: r for r in with_coapplicant["results"]}

    comparisons: List[Dict[str, Any]] = []
    for lender in rules:
        lid = lender.get("id", lender["name"])
        before = baseline_by_id[lid]
        after = co_by_id[lid]

        additional_capacity = round(after["max_eligible_loan"] - before["max_eligible_loan"], 2)
        min_needed_income = None
        if not before["within_requested_eligibility"]:
            min_needed_income = _estimate_required_coapplicant_income(applicant, lender, coapplicant_emi=co_emi)

        comparisons.append({
            "lender_id": lid,
            "lender_name": lender["name"],
            "allows_coapplicant": bool(lender.get("allows_coapplicant", False)),
            "before_max_loan": before["max_eligible_loan"],
            "after_max_loan": after["max_eligible_loan"],
            "additional_capacity": additional_capacity,
            "before_foir_pct": before["current_foir_pct"],
            "after_foir_pct": after["current_foir_pct"],
            "before_status": before["status"],
            "after_status": after["status"],
            "within_requested_before": before["within_requested_eligibility"],
            "within_requested_after": after["within_requested_eligibility"],
            "recommended_min_coapplicant_income": min_needed_income,
        })

    best_before = baseline["highest_eligible_loan"]
    best_after = with_coapplicant["highest_eligible_loan"]
    max_additional_capacity = round(best_after - best_before, 2)

    needs_coapplicant = baseline["fully_eligible_count"] == 0

    # Generate illustrative co-applicant income & EMI combinations if primary falls short
    suggested_combinations: List[Dict[str, Any]] = []
    if needs_coapplicant:
        coapp_lenders = [l for l in rules if l.get("allows_coapplicant", False)]
        for assumed_emi in (0.0, 5000.0, 10000.0):
            # Find the lowest co-applicant income needed across co-applicant-supporting lenders
            per_lender_needed = []
            for lender in coapp_lenders:
                req_inc = _estimate_required_coapplicant_income(applicant, lender, coapplicant_emi=assumed_emi)
                if req_inc is not None:
                    per_lender_needed.append((lender, req_inc))
            if per_lender_needed:
                best_pair_lender, min_req_inc = min(per_lender_needed, key=lambda x: x[1])
                combo_app = dict(applicant)
                combo_app["coapplicant_income"] = min_req_inc
                combo_app["coapplicant_emi"] = assumed_emi
                combo_eval = evaluate_all_lenders(combo_app, lenders=rules, use_coapplicant=True)
                suggested_combinations.append({
                    "coapplicant_existing_emi": assumed_emi,
                    "suggested_coapplicant_income": min_req_inc,
                    "qualifying_lender_example": best_pair_lender["name"],
                    "qualifying_lender_count": combo_eval["fully_eligible_count"],
                    "resulting_max_loan": combo_eval["highest_eligible_loan"],
                })

    return {
        "has_coapplicant_details": co_income > 0,
        "coapplicant_income": co_income,
        "coapplicant_emi": co_emi,
        "needs_coapplicant_recommendation": needs_coapplicant,
        "suggested_combinations": suggested_combinations,
        "baseline_summary": baseline,
        "combined_summary": with_coapplicant,
        "comparisons": comparisons,
        "best_before_loan": best_before,
        "best_after_loan": best_after,
        "max_additional_capacity": max_additional_capacity,
        "coapplicant_requirement_notice": (
            "Adding a co-applicant is only permitted by lenders whose policy supports combined income. "
            "Any co-applicant must independently satisfy lender requirements including KYC, acceptable credit score, "
            "age limits, relationship norms, and verifiable income stability."
        ),
    }
