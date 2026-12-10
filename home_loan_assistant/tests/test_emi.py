"""Tests for reducing-balance EMI, inverse principal, and FOIR calculations."""

import math
import pytest

from services.emi_calculator import (
    calculate_emi,
    calculate_foir,
    calculate_loan_cost_breakdown,
    calculate_max_allowable_emi,
    calculate_max_principal,
)


def test_standard_reducing_balance_emi():
    # ₹20,00,000 at 8.5% p.a. for 20 years -> ~₹17,356.47
    emi = calculate_emi(2_000_000, 8.5, 20)
    assert math.isclose(emi, 17356.47, rel_tol=1e-4)


def test_inverse_emi_round_trip():
    principal = 3_500_000
    rate = 9.0
    tenure = 25
    emi = calculate_emi(principal, rate, tenure)
    recovered_principal = calculate_max_principal(emi, rate, tenure)
    assert math.isclose(recovered_principal, principal, rel_tol=1e-6)


def test_zero_interest_and_zero_principal():
    assert calculate_emi(1_200_000, 0.0, 10) == pytest.approx(10_000.0)
    assert calculate_max_principal(10_000.0, 0.0, 10) == pytest.approx(1_200_000.0)
    assert calculate_emi(0.0, 8.5, 20) == 0.0
    assert calculate_max_principal(0.0, 8.5, 20) == 0.0
    assert calculate_max_principal(-5000.0, 8.5, 20) == 0.0


def test_foir_calculation_and_max_allowable_emi():
    foir = calculate_foir(12_000, 60_000)
    assert foir == pytest.approx(20.0)

    max_emi = calculate_max_allowable_emi(60_000, 50.0, 12_000)
    assert max_emi == pytest.approx(18_000.0)

    # High existing EMI exceeding FOIR cap yields negative available EMI
    negative_emi = calculate_max_allowable_emi(40_000, 50.0, 25_000)
    assert negative_emi == pytest.approx(-5_000.0)


def test_loan_cost_breakdown():
    breakdown = calculate_loan_cost_breakdown(1_000_000, 8.5, 10)
    assert breakdown["installments"] == 120
    assert breakdown["total_payment"] > 1_000_000
    assert breakdown["total_interest"] == pytest.approx(breakdown["total_payment"] - 1_000_000)
    assert breakdown["first_month_interest"] == pytest.approx(1_000_000 * (0.085 / 12.0))
    assert breakdown["first_month_principal"] + breakdown["first_month_interest"] == pytest.approx(
        breakdown["monthly_emi"]
    )


def test_invalid_extreme_inputs_raise_value_error():
    with pytest.raises(ValueError):
        calculate_foir(1000, 0)
    with pytest.raises(ValueError):
        calculate_foir(-100, 50_000)
    with pytest.raises(ValueError):
        calculate_emi(-100_000, 8.5, 20)
    with pytest.raises(ValueError):
        calculate_emi(100_000, -1.0, 20)
    with pytest.raises(ValueError):
        calculate_emi(100_000, 8.5, 0)
    with pytest.raises(ValueError):
        calculate_max_allowable_emi(50_000, 120.0, 0)
