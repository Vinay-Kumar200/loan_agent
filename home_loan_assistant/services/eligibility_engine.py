"""Rule-based lender eligibility engine loaded from JSON configuration."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List, Optional

from services.emi_calculator import (
    calculate_emi,
    calculate_foir,
    calculate_loan_cost_breakdown,
    calculate_max_allowable_emi,
    calculate_max_principal,
)
from utils.formatting import format_inr

DEFAULT_LENDER_RULES_PATH = Path(__file__).resolve().parent.parent / "data" / "lender_rules.json"


def load_lender_rules(rules_path: Optional[Path] = None) -> List[Dict[str, Any]]:
    """Load lender eligibility rules from JSON configuration."""
    path = Path(rules_path) if rules_path else DEFAULT_LENDER_RULES_PATH
    with path.open("r", encoding="utf-8") as handle:
        payload = json.load(handle)
    lenders = payload.get("lenders", [])
    if not isinstance(lenders, list):
        raise ValueError("Invalid lender_rules.json format: 'lenders' must be a list.")
    return lenders


def save_lender_rules(lenders: List[Dict[str, Any]], rules_path: Optional[Path] = None) -> None:
    """Persist updated lender rules back to JSON configuration."""
    path = Path(rules_path) if rules_path else DEFAULT_LENDER_RULES_PATH
    existing_note = (
        "Configurable lender eligibility policies stored in JSON. "
        "Retail branch executives can edit these rules in the Policy & Rules Manager without changing application code."
    )
    if path.exists():
        try:
            with path.open("r", encoding="utf-8") as handle:
                current_payload = json.load(handle)
                existing_note = current_payload.get("_policy_note", existing_note)
        except Exception:
            pass
    payload = {"_policy_note": existing_note, "lenders": lenders}
    with path.open("w", encoding="utf-8") as handle:
        json.dump(payload, handle, indent=2, ensure_ascii=False)


def _resolve_recommended_tenure(
    preferred_tenure: float,
    min_tenure: float,
    max_tenure: float,
) -> int:
    """Clamp preferred tenure to lender's allowed [min_tenure, max_tenure] range."""
    clamped = max(float(min_tenure), min(float(preferred_tenure), float(max_tenure)))
    return int(round(clamped))


def evaluate_lender(
    applicant: Dict[str, Any],
    lender: Dict[str, Any],
    use_coapplicant: bool = False,
) -> Dict[str, Any]:
    """Evaluate a single lender's eligibility for an applicant (optionally with co-applicant)."""
    primary_income = float(applicant.get("monthly_income") or 0.0)
    primary_emi = float(applicant.get("existing_emi") or 0.0)
    co_income = float(applicant.get("coapplicant_income") or 0.0)
    co_emi = float(applicant.get("coapplicant_emi") or 0.0)
    requested_loan = float(applicant.get("requested_loan_amount") or 0.0)
    employment_type = str(applicant.get("employment_type") or "")
    preferred_tenure = float(applicant.get("preferred_tenure_years") or 20)

    allows_coapplicant = bool(lender.get("allows_coapplicant", False))
    coapplicant_applied = bool(use_coapplicant and allows_coapplicant and co_income > 0)

    if coapplicant_applied:
        eligible_income = primary_income + co_income
        total_existing_emi = primary_emi + co_emi
    else:
        eligible_income = primary_income
        total_existing_emi = primary_emi

    max_foir = float(lender["max_foir"])
    min_income = float(lender["min_income"])
    interest_rate = float(lender["interest_rate"])
    min_tenure = int(lender["min_tenure_years"])
    max_tenure = int(lender["max_tenure_years"])
    max_lender_cap = float(lender["max_loan_amount"])
    supported_employment = list(lender.get("employment_types", []))

    recommended_tenure = _resolve_recommended_tenure(preferred_tenure, min_tenure, max_tenure)
    tenure_adjusted = recommended_tenure != int(round(preferred_tenure))

    reasons: List[str] = []
    eligible_for_lender = True

    if employment_type not in supported_employment:
        eligible_for_lender = False
        reasons.append(
            f"Employment type '{employment_type}' is not supported (requires {', '.join(supported_employment)})."
        )

    if eligible_income < min_income:
        eligible_for_lender = False
        reasons.append(
            f"Eligible monthly income ({format_inr(eligible_income)}) is below lender minimum ({format_inr(min_income)})."
        )

    current_foir = calculate_foir(total_existing_emi, eligible_income) if eligible_income > 0 else 100.0
    max_allowable_emi = (
        calculate_max_allowable_emi(eligible_income, max_foir, total_existing_emi)
        if eligible_income > 0
        else -total_existing_emi
    )

    if max_allowable_emi <= 0:
        eligible_for_lender = False
        reasons.append(
            f"Available monthly EMI capacity ({format_inr(max_allowable_emi)}) is zero or negative "
            f"because existing EMIs ({format_inr(total_existing_emi)}) exceed the {max_foir:.0f}% FOIR cap "
            f"({format_inr(eligible_income * max_foir / 100.0)})."
        )

    if eligible_for_lender:
        uncapped_principal = calculate_max_principal(max_allowable_emi, interest_rate, recommended_tenure)
        max_eligible_loan = min(uncapped_principal, max_lender_cap)
        capped_by_lender_limit = uncapped_principal > max_lender_cap
    else:
        uncapped_principal = 0.0
        max_eligible_loan = 0.0
        capped_by_lender_limit = False

    requested_loan_emi = calculate_emi(requested_loan, interest_rate, recommended_tenure) if requested_loan > 0 else 0.0
    max_eligible_loan_emi = (
        calculate_emi(max_eligible_loan, interest_rate, recommended_tenure) if max_eligible_loan > 0 else 0.0
    )

    projected_foir_requested = (
        calculate_foir(total_existing_emi + requested_loan_emi, eligible_income)
        if eligible_income > 0
        else 100.0
    )
    projected_foir_eligible = (
        calculate_foir(total_existing_emi + max_eligible_loan_emi, eligible_income)
        if eligible_income > 0
        else 100.0
    )

    within_eligibility = eligible_for_lender and max_eligible_loan >= requested_loan > 0
    shortfall_amount = max(0.0, requested_loan - max_eligible_loan)

    if not eligible_for_lender:
        status = "Ineligible"
    elif within_eligibility:
        status = "Eligible for Requested Amount"
        reasons.append(
            f"Requested loan ({format_inr(requested_loan)}) fits within calculated capacity "
            f"({format_inr(max_eligible_loan)}) at {recommended_tenure} years."
        )
    else:
        status = "Partially Eligible (Shortfall)"
        reasons.append(
            f"Qualifies for up to {format_inr(max_eligible_loan)}, which is {format_inr(shortfall_amount)} "
            f"below requested {format_inr(requested_loan)}."
        )

    if capped_by_lender_limit:
        reasons.append(
            f"Income supports {format_inr(uncapped_principal)}, capped at lender maximum of {format_inr(max_lender_cap)}."
        )

    if tenure_adjusted:
        reasons.append(
            f"Preferred tenure ({int(round(preferred_tenure))} yrs) adjusted to lender range "
            f"({min_tenure}–{max_tenure} yrs) -> {recommended_tenure} yrs."
        )

    if use_coapplicant and co_income > 0 and not allows_coapplicant:
        reasons.append(
            "Co-applicant income was NOT combined because this lender evaluates primary applicant income only."
        )
    elif coapplicant_applied:
        reasons.append(
            f"Combined income ({format_inr(eligible_income)}) and combined EMIs ({format_inr(total_existing_emi)}) "
            "applied using co-applicant details."
        )

    return {
        "lender_id": lender.get("id", lender["name"]),
        "lender_name": lender["name"],
        "interest_rate": interest_rate,
        "max_foir": max_foir,
        "min_income": min_income,
        "min_tenure_years": min_tenure,
        "max_tenure_years": max_tenure,
        "max_lender_cap": max_lender_cap,
        "supported_employment": supported_employment,
        "allows_coapplicant": allows_coapplicant,
        "coapplicant_applied": coapplicant_applied,
        "eligible_income_used": eligible_income,
        "existing_emi_used": total_existing_emi,
        "current_foir_pct": current_foir,
        "projected_foir_requested_pct": projected_foir_requested,
        "projected_foir_eligible_pct": projected_foir_eligible,
        "foir_compliant_for_requested": eligible_for_lender and projected_foir_requested <= max_foir + 1e-6,
        "max_allowable_emi": max_allowable_emi,
        "recommended_tenure_years": recommended_tenure,
        "tenure_adjusted": tenure_adjusted,
        "max_eligible_loan": round(max_eligible_loan, 2),
        "requested_loan_amount": round(requested_loan, 2),
        "within_requested_eligibility": within_eligibility,
        "shortfall_amount": round(shortfall_amount, 2),
        "requested_loan_emi": round(requested_loan_emi, 2),
        "max_eligible_loan_emi": round(max_eligible_loan_emi, 2),
        "status": status,
        "eligible_for_lender": eligible_for_lender,
        "reasons": reasons,
        "other_conditions": lender.get("other_conditions", []),
        "processing_fee_pct": lender.get("processing_fee_pct", 0.0),
    }


def evaluate_all_lenders(
    applicant: Dict[str, Any],
    lenders: Optional[List[Dict[str, Any]]] = None,
    use_coapplicant: bool = False,
) -> Dict[str, Any]:
    """Evaluate applicant across all configured lenders and return comparison + scorecard summary."""
    rules = lenders if lenders is not None else load_lender_rules()
    results = [evaluate_lender(applicant, lender, use_coapplicant=use_coapplicant) for lender in rules]

    # Sort by eligibility status and max eligible loan descending, then lower interest rate
    sorted_results = sorted(
        results,
        key=lambda item: (
            1 if item["within_requested_eligibility"] else 0,
            item["max_eligible_loan"],
            -item["interest_rate"],
        ),
        reverse=True,
    )

    best_lender = max(results, key=lambda item: (item["max_eligible_loan"], -item["interest_rate"])) if results else None
    eligible_lenders = [r for r in results if r["eligible_for_lender"] and r["max_eligible_loan"] > 0]
    fully_eligible_lenders = [r for r in results if r["within_requested_eligibility"]]
    partially_eligible_lenders = [r for r in results if r["eligible_for_lender"] and not r["within_requested_eligibility"]]

    highest_eligible_loan = best_lender["max_eligible_loan"] if best_lender else 0.0
    lowest_eligible_loan = min((r["max_eligible_loan"] for r in eligible_lenders), default=0.0)
    requested_amount = float(applicant.get("requested_loan_amount") or 0.0)

    emi_breakdown_target = None
    if best_lender and best_lender["eligible_for_lender"]:
        target_principal = (
            requested_amount if best_lender["within_requested_eligibility"] else best_lender["max_eligible_loan"]
        )
        emi_breakdown_target = calculate_loan_cost_breakdown(
            target_principal,
            best_lender["interest_rate"],
            best_lender["recommended_tenure_years"],
        )
        emi_breakdown_target["principal"] = target_principal
        emi_breakdown_target["lender_name"] = best_lender["lender_name"]
        emi_breakdown_target["existing_emi"] = best_lender["existing_emi_used"]
        emi_breakdown_target["eligible_income"] = best_lender["eligible_income_used"]
        emi_breakdown_target["total_monthly_obligations"] = (
            best_lender["existing_emi_used"] + emi_breakdown_target["monthly_emi"]
        )
        emi_breakdown_target["remaining_monthly_surplus"] = max(
            0.0,
            best_lender["eligible_income_used"] - emi_breakdown_target["total_monthly_obligations"],
        )

    if fully_eligible_lenders:
        # Among fully eligible lenders, highlight lowest-EMI / lowest-rate option as well
        lowest_rate_match = min(fully_eligible_lenders, key=lambda item: (item["interest_rate"], item["requested_loan_emi"]))
        affordability_summary = (
            f"Requested loan of {format_inr(requested_amount)} is within calculated eligibility across "
            f"{len(fully_eligible_lenders)} of {len(results)} demonstration lenders."
        )
        recommended_next_steps = [
            f"Compare indicative terms with {lowest_rate_match['lender_name']} ({lowest_rate_match['interest_rate']:.2f}% p.a.) "
            f"and {best_lender['lender_name']} (highest limit {format_inr(highest_eligible_loan)}).",
            "Prepare KYC, latest 3–6 months salary slips / 2 years ITR, bank statements, and property title documents.",
            "Confirm state housing subsidy eligibility and property pin code documentation before submitting an application.",
        ]
    elif partially_eligible_lenders:
        lowest_shortfall = min(partially_eligible_lenders, key=lambda item: item["shortfall_amount"])
        lowest_rate_match = None
        affordability_summary = (
            f"Requested loan of {format_inr(requested_amount)} exceeds highest calculated eligibility "
            f"({format_inr(highest_eligible_loan)}) by {format_inr(lowest_shortfall['shortfall_amount'])}."
        )
        recommended_next_steps = [
            f"Consider adding an eligible co-applicant to bridge the {format_inr(lowest_shortfall['shortfall_amount'])} shortfall.",
            "Alternatively, reduce the requested loan amount, increase down payment, or clear high-EMI existing debt.",
            "Check longer tenure options (up to 30 years where supported) to improve borrowing capacity.",
        ]
    else:
        lowest_rate_match = None
        affordability_summary = (
            "Applicant does not currently meet minimum income, employment, or FOIR requirements across the "
            "configured demonstration lenders."
        )
        recommended_next_steps = [
            "Reduce existing monthly EMI obligations to bring FOIR within lender limits (45%–65%).",
            "Consider adding an earning co-applicant with a lender that supports combined income.",
            "Re-evaluate requested loan amount after improving net disposable monthly income.",
        ]

    return {
        "results": sorted_results,
        "best_lender": best_lender,
        "lowest_rate_eligible_lender": lowest_rate_match,
        "lowest_eligible_loan": lowest_eligible_loan,
        "highest_eligible_loan": highest_eligible_loan,
        "eligible_loan_range": {"min": lowest_eligible_loan, "max": highest_eligible_loan},
        "emi_breakdown": emi_breakdown_target,
        "fully_eligible_count": len(fully_eligible_lenders),
        "partially_eligible_count": len(partially_eligible_lenders),
        "ineligible_count": len(results) - len(fully_eligible_lenders) - len(partially_eligible_lenders),
        "affordability_summary": affordability_summary,
        "recommended_next_steps": recommended_next_steps,
    }
