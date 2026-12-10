"""Tests for lender eligibility engine, co-applicant analysis, and input validation."""

from services.coapplicant_engine import analyze_coapplicant_impact
from services.eligibility_engine import evaluate_all_lenders, evaluate_lender, load_lender_rules
from utils.validators import validate_applicant_data


def _base_applicant(**overrides):
    data = {
        "full_name": "Aarav Sharma",
        "monthly_income": 60000.0,
        "existing_emi": 0.0,
        "city": "Jaipur",
        "state": "Rajasthan",
        "pin_code": "302017",
        "requested_loan_amount": 2500000.0,
        "employment_type": "Salaried",
        "applicant_category": "LIG",
        "is_first_time_buyer": True,
        "is_woman_applicant": False,
        "preferred_tenure_years": 20,
        "coapplicant_income": 0.0,
        "coapplicant_emi": 0.0,
    }
    data.update(overrides)
    return data


def test_zero_existing_emi_applicant():
    applicant = _base_applicant(monthly_income=60000.0, existing_emi=0.0, requested_loan_amount=2500000.0)
    summary = evaluate_all_lenders(applicant)
    assert summary["fully_eligible_count"] >= 1
    assert summary["highest_eligible_loan"] > 2500000.0
    assert summary["eligible_loan_range"]["min"] > 0
    assert summary["eligible_loan_range"]["max"] == summary["highest_eligible_loan"]
    assert summary["eligible_loan_range"]["min"] <= summary["eligible_loan_range"]["max"]
    assert summary["emi_breakdown"] is not None
    assert summary["emi_breakdown"]["monthly_emi"] > 0
    for res in summary["results"]:
        assert res["current_foir_pct"] == 0.0


def test_high_existing_emi_ineligible():
    # Existing EMI is 40,000 on 50,000 income (80% FOIR) -> exceeds every lender's FOIR cap (45%-65%)
    applicant = _base_applicant(monthly_income=50000.0, existing_emi=40000.0, requested_loan_amount=1500000.0)
    summary = evaluate_all_lenders(applicant)
    assert summary["fully_eligible_count"] == 0
    assert summary["highest_eligible_loan"] == 0.0
    for res in summary["results"]:
        assert res["status"] == "Ineligible"
        assert res["max_allowable_emi"] <= 0


def test_below_minimum_income_rejected():
    # 12,000 is below all mock lenders' min_income (lowest is 18,000)
    applicant = _base_applicant(monthly_income=12000.0, existing_emi=0.0, requested_loan_amount=500000.0)
    summary = evaluate_all_lenders(applicant)
    assert summary["fully_eligible_count"] == 0
    assert summary["highest_eligible_loan"] == 0.0
    assert all(not r["eligible_for_lender"] for r in summary["results"])


def test_self_employed_filtered_by_salaried_only_lender():
    rules = load_lender_rules()
    lender_b = next(l for l in rules if l["id"] == "LENDER_B")
    applicant = _base_applicant(employment_type="Self-employed", monthly_income=80000.0)
    res = evaluate_lender(applicant, lender_b)
    assert not res["eligible_for_lender"]
    assert res["max_eligible_loan"] == 0.0
    assert any("Employment type" in reason for reason in res["reasons"])


def test_coapplicant_respects_lender_allowance():
    applicant = _base_applicant(
        monthly_income=40000.0,
        existing_emi=10000.0,
        requested_loan_amount=3500000.0,
        coapplicant_income=45000.0,
        coapplicant_emi=2000.0,
    )
    analysis = analyze_coapplicant_impact(applicant)
    assert analysis["best_after_loan"] > analysis["best_before_loan"]
    assert analysis["max_additional_capacity"] > 0
    assert analysis["needs_coapplicant_recommendation"] is True
    assert len(analysis["suggested_combinations"]) == 3
    for combo in analysis["suggested_combinations"]:
        assert combo["qualifying_lender_count"] >= 1
        assert combo["resulting_max_loan"] >= 3500000.0

    # Lender C and Lender F do NOT allow co-applicant clubbing -> additional capacity must be 0
    for comp in analysis["comparisons"]:
        if not comp["allows_coapplicant"]:
            assert comp["additional_capacity"] == 0.0
            assert comp["before_max_loan"] == comp["after_max_loan"]
        else:
            assert comp["additional_capacity"] > 0.0


def test_missing_input_values_and_invalid_pin_validation():
    invalid_applicant = {
        "full_name": "A",
        "monthly_income": None,
        "existing_emi": -500,
        "city": "",
        "pin_code": "01234",
        "requested_loan_amount": 0,
        "employment_type": "Freelancer",
        "preferred_tenure_years": 50,
    }
    res = validate_applicant_data(invalid_applicant)
    assert not res.is_valid
    assert len(res.errors) >= 6
