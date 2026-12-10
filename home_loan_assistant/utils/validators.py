"""Input validation and ambiguity checks for home loan applicant data."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional


VALID_EMPLOYMENT_TYPES = {"Salaried", "Self-employed"}
VALID_CATEGORIES = {
    "General",
    "EWS",
    "LIG",
    "MIG-I",
    "MIG-II",
    "Woman Applicant",
    "SC/ST",
    "OBC",
}

PIN_CODE_PATTERN = re.compile(r"^[1-8][0-9]{5}$")


@dataclass
class ValidationResult:
    """Structured result of validating an applicant profile."""

    is_valid: bool
    errors: List[str] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)
    missing_confirmations: List[str] = field(default_factory=list)


def validate_pin_code(pin_code: str) -> bool:
    """Return True if pin_code is a valid 6-digit Indian postal PIN code (100000-899999)."""
    if not isinstance(pin_code, str):
        return False
    return bool(PIN_CODE_PATTERN.match(pin_code.strip()))


def validate_applicant_data(
    applicant: Dict[str, Any],
    city_directory: Optional[List[Dict[str, Any]]] = None,
) -> ValidationResult:
    """Validate all applicant input fields and detect missing or ambiguous entries."""
    errors: List[str] = []
    warnings: List[str] = []
    missing_confirmations: List[str] = []

    full_name = str(applicant.get("full_name", "") or "").strip()
    if len(full_name) < 2:
        errors.append("Applicant full name must be at least 2 characters.")

    monthly_income = applicant.get("monthly_income")
    if monthly_income is None:
        errors.append("Monthly net income is required.")
    else:
        try:
            income_val = float(monthly_income)
            if income_val <= 0:
                errors.append("Monthly net income must be greater than ₹0.")
            elif income_val > 100_000_000:
                warnings.append("Monthly net income exceeds ₹10 Crore; please verify the entered figure.")
        except (TypeError, ValueError):
            errors.append("Monthly net income must be a valid number.")

    existing_emi = applicant.get("existing_emi")
    if existing_emi is None:
        missing_confirmations.append("Existing monthly EMI obligations were not provided; please confirm ₹0 if none.")
    else:
        try:
            emi_val = float(existing_emi)
            if emi_val < 0:
                errors.append("Existing monthly EMI obligations cannot be negative.")
        except (TypeError, ValueError):
            errors.append("Existing monthly EMI obligations must be a valid number.")

    city = str(applicant.get("city", "") or "").strip()
    if not city:
        errors.append("Target property city is required.")

    pin_code = str(applicant.get("pin_code", "") or "").strip()
    if not pin_code:
        errors.append("Property pin code is required.")
    elif not validate_pin_code(pin_code):
        errors.append("Property pin code must be a valid 6-digit Indian PIN code starting with digits 1–8.")

    requested_loan = applicant.get("requested_loan_amount")
    if requested_loan is None:
        errors.append("Requested loan amount is required.")
    else:
        try:
            loan_val = float(requested_loan)
            if loan_val <= 0:
                errors.append("Requested loan amount must be greater than ₹0.")
            elif loan_val < 100_000:
                warnings.append("Requested loan amount is below ₹1,00,000; most housing lenders have higher minimums.")
        except (TypeError, ValueError):
            errors.append("Requested loan amount must be a valid number.")

    employment_type = str(applicant.get("employment_type", "") or "").strip()
    if employment_type not in VALID_EMPLOYMENT_TYPES:
        errors.append("Employment type must be either 'Salaried' or 'Self-employed'.")

    tenure_years = applicant.get("preferred_tenure_years")
    if tenure_years is None:
        errors.append("Preferred loan tenure (in years) is required.")
    else:
        try:
            tenure_val = float(tenure_years)
            if tenure_val < 1 or tenure_val > 35:
                errors.append("Preferred loan tenure must be between 1 and 35 years.")
        except (TypeError, ValueError):
            errors.append("Preferred loan tenure must be a valid number.")

    co_income = applicant.get("coapplicant_income", 0) or 0
    co_emi = applicant.get("coapplicant_emi", 0) or 0
    try:
        co_income_val = float(co_income)
        co_emi_val = float(co_emi)
        if co_income_val < 0:
            errors.append("Co-applicant monthly income cannot be negative.")
        if co_emi_val < 0:
            errors.append("Co-applicant existing EMI obligations cannot be negative.")
        if co_emi_val > 0 and co_income_val == 0:
            warnings.append(
                "Co-applicant existing EMI is greater than ₹0 while co-applicant income is ₹0. "
                "Please confirm co-applicant income details."
            )
    except (TypeError, ValueError):
        errors.append("Co-applicant income and EMI obligations must be valid numbers.")

    # Cross-field financial checks
    if not errors:
        income_val = float(applicant["monthly_income"])
        emi_val = float(applicant.get("existing_emi") or 0)
        if emi_val >= income_val:
            warnings.append(
                "Existing monthly EMI obligations meet or exceed monthly net income (FOIR >= 100%)."
            )

    # Cross-check city and pin code prefix if directory is available
    if city_directory and city and validate_pin_code(pin_code):
        matched_city = next(
            (entry for entry in city_directory if entry.get("city", "").lower() == city.lower()),
            None,
        )
        if matched_city:
            prefixes = matched_city.get("pin_prefixes", [])
            if prefixes and not any(pin_code.startswith(p) for p in prefixes):
                warnings.append(
                    f"PIN code {pin_code} does not match the typical prefix ({', '.join(prefixes)}xxx) "
                    f"for {matched_city['city']}. Please verify the property PIN code."
                )

    # Check optional subsidy-relevant details
    if applicant.get("is_first_time_buyer") is None:
        missing_confirmations.append("First-time home buyer status is not confirmed.")
    if not applicant.get("property_value"):
        missing_confirmations.append("Estimated property value was not entered (needed for some subsidy caps).")
    if not applicant.get("carpet_area_sqm"):
        missing_confirmations.append("Estimated carpet area (sq. m.) was not entered (needed for some subsidy caps).")

    return ValidationResult(
        is_valid=len(errors) == 0,
        errors=errors,
        warnings=warnings,
        missing_confirmations=missing_confirmations,
    )
