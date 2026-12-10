"""Pure Python reducing-balance EMI, inverse principal, and FOIR calculations."""

from __future__ import annotations

from typing import Dict


def calculate_foir(total_monthly_emi: float, monthly_net_income: float) -> float:
    """Compute Fixed Obligation to Income Ratio (FOIR) as a percentage.

    Formula:
        FOIR = (Total Monthly EMI Obligations / Monthly Net Income) * 100
    """
    if total_monthly_emi < 0:
        raise ValueError("Total monthly EMI obligations cannot be negative.")
    if monthly_net_income <= 0:
        raise ValueError("Monthly net income must be greater than zero to compute FOIR.")
    return (float(total_monthly_emi) / float(monthly_net_income)) * 100.0


def calculate_max_allowable_emi(
    eligible_monthly_income: float,
    max_foir_pct: float,
    existing_monthly_emi: float,
) -> float:
    """Compute maximum available monthly EMI under a lender's FOIR cap.

    Formula:
        Maximum EMI = (Eligible Monthly Income * (Maximum FOIR / 100)) - Existing Monthly EMI
    """
    if eligible_monthly_income < 0:
        raise ValueError("Eligible monthly income cannot be negative.")
    if max_foir_pct < 0 or max_foir_pct > 100:
        raise ValueError("Maximum FOIR percentage must be between 0 and 100.")
    if existing_monthly_emi < 0:
        raise ValueError("Existing monthly EMI obligations cannot be negative.")

    gross_allowable = float(eligible_monthly_income) * (float(max_foir_pct) / 100.0)
    return gross_allowable - float(existing_monthly_emi)


def calculate_emi(principal: float, annual_rate_pct: float, tenure_years: float) -> float:
    """Compute monthly EMI using the standard reducing-balance formula.

    EMI = P * r * (1 + r)^n / ((1 + r)^n - 1)
    """
    if principal < 0:
        raise ValueError("Loan principal cannot be negative.")
    if annual_rate_pct < 0:
        raise ValueError("Interest rate cannot be negative.")
    if tenure_years <= 0:
        raise ValueError("Loan tenure must be greater than zero.")

    if principal == 0:
        return 0.0

    n = int(round(float(tenure_years) * 12))
    if n <= 0:
        raise ValueError("Total number of monthly installments must be at least 1.")

    r = (float(annual_rate_pct) / 100.0) / 12.0
    if r == 0:
        return float(principal) / n

    growth_factor = (1.0 + r) ** n
    return float(principal) * r * growth_factor / (growth_factor - 1.0)


def calculate_max_principal(
    available_monthly_emi: float,
    annual_rate_pct: float,
    tenure_years: float,
) -> float:
    """Inverse EMI formula: compute maximum loan principal supported by available EMI."""
    if annual_rate_pct < 0:
        raise ValueError("Interest rate cannot be negative.")
    if tenure_years <= 0:
        raise ValueError("Loan tenure must be greater than zero.")

    if available_monthly_emi <= 0:
        return 0.0

    n = int(round(float(tenure_years) * 12))
    if n <= 0:
        raise ValueError("Total number of monthly installments must be at least 1.")

    r = (float(annual_rate_pct) / 100.0) / 12.0
    if r == 0:
        return float(available_monthly_emi) * n

    growth_factor = (1.0 + r) ** n
    return float(available_monthly_emi) * (growth_factor - 1.0) / (r * growth_factor)


def calculate_loan_cost_breakdown(
    principal: float,
    annual_rate_pct: float,
    tenure_years: float,
) -> Dict[str, float]:
    """Return monthly EMI, first-month principal/interest split, total payment, and total interest."""
    emi = calculate_emi(principal, annual_rate_pct, tenure_years)
    n = int(round(float(tenure_years) * 12))
    r = (float(annual_rate_pct) / 100.0) / 12.0
    first_month_interest = float(principal) * r if principal > 0 else 0.0
    first_month_principal = max(0.0, emi - first_month_interest)
    total_payment = emi * n
    total_interest = max(0.0, total_payment - float(principal))
    return {
        "monthly_emi": emi,
        "first_month_interest": first_month_interest,
        "first_month_principal": first_month_principal,
        "total_payment": total_payment,
        "total_interest": total_interest,
        "installments": n,
    }
