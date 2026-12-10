"""Mock State Housing Subsidy lookup engine (strictly separate from lender rules)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List, Optional

from utils.formatting import format_inr
from utils.validators import validate_pin_code

DEFAULT_SUBSIDY_DB_PATH = Path(__file__).resolve().parent.parent / "data" / "subsidy_database.json"

# 3-digit PIN prefix overrides where postal sub-circles belong to a different state
_PIN_3_TO_STATE = {
    "160": "Chandigarh",
    "248": "Uttarakhand",
    "249": "Uttarakhand",
    "262": "Uttarakhand",
    "263": "Uttarakhand",
    "403": "Goa",
    "605": "Puducherry",
    "793": "Meghalaya",
    "794": "Meghalaya",
    "795": "Manipur",
    "796": "Mizoram",
    "797": "Nagaland",
    "798": "Nagaland",
    "799": "Tripura",
    "814": "Jharkhand",
    "815": "Jharkhand",
    "816": "Jharkhand",
    "825": "Jharkhand",
    "826": "Jharkhand",
    "827": "Jharkhand",
    "828": "Jharkhand",
    "829": "Jharkhand",
    "831": "Jharkhand",
    "832": "Jharkhand",
    "833": "Jharkhand",
    "834": "Jharkhand",
    "835": "Jharkhand",
}

# Standard 2-digit Indian Postal Circle PIN prefix -> State/UT mapping
_PIN_2_TO_STATE = {
    "11": "Delhi",
    "12": "Haryana",
    "13": "Haryana",
    "14": "Punjab",
    "15": "Punjab",
    "16": "Punjab",
    "17": "Himachal Pradesh",
    "18": "Jammu and Kashmir",
    "19": "Jammu and Kashmir",
    "20": "Uttar Pradesh",
    "21": "Uttar Pradesh",
    "22": "Uttar Pradesh",
    "23": "Uttar Pradesh",
    "24": "Uttar Pradesh",
    "25": "Uttar Pradesh",
    "26": "Uttar Pradesh",
    "27": "Uttar Pradesh",
    "28": "Uttar Pradesh",
    "30": "Rajasthan",
    "31": "Rajasthan",
    "32": "Rajasthan",
    "33": "Rajasthan",
    "34": "Rajasthan",
    "36": "Gujarat",
    "37": "Gujarat",
    "38": "Gujarat",
    "39": "Gujarat",
    "40": "Maharashtra",
    "41": "Maharashtra",
    "42": "Maharashtra",
    "43": "Maharashtra",
    "44": "Maharashtra",
    "45": "Madhya Pradesh",
    "46": "Madhya Pradesh",
    "47": "Madhya Pradesh",
    "48": "Madhya Pradesh",
    "49": "Chhattisgarh",
    "50": "Telangana",
    "51": "Andhra Pradesh",
    "52": "Andhra Pradesh",
    "53": "Andhra Pradesh",
    "56": "Karnataka",
    "57": "Karnataka",
    "58": "Karnataka",
    "59": "Karnataka",
    "60": "Tamil Nadu",
    "61": "Tamil Nadu",
    "62": "Tamil Nadu",
    "63": "Tamil Nadu",
    "64": "Tamil Nadu",
    "67": "Kerala",
    "68": "Kerala",
    "69": "Kerala",
    "70": "West Bengal",
    "71": "West Bengal",
    "72": "West Bengal",
    "73": "West Bengal",
    "74": "West Bengal",
    "75": "Odisha",
    "76": "Odisha",
    "77": "Odisha",
    "78": "Assam",
    "79": "Arunachal Pradesh",
    "80": "Bihar",
    "81": "Bihar",
    "82": "Bihar",
    "83": "Jharkhand",
    "84": "Bihar",
    "85": "Bihar",
}


def load_subsidy_database(db_path: Optional[Path] = None) -> Dict[str, Any]:
    """Load the state housing subsidy database and Tier-2 city directory from JSON."""
    path = Path(db_path) if db_path else DEFAULT_SUBSIDY_DB_PATH
    with path.open("r", encoding="utf-8") as handle:
        payload = json.load(handle)
    if "subsidies" not in payload or not isinstance(payload["subsidies"], list):
        raise ValueError("Invalid subsidy_database.json format: 'subsidies' must be a list.")
    return payload


def save_subsidy_database(payload: Dict[str, Any], db_path: Optional[Path] = None) -> None:
    """Persist updated housing subsidy database to JSON."""
    path = Path(db_path) if db_path else DEFAULT_SUBSIDY_DB_PATH
    with path.open("w", encoding="utf-8") as handle:
        json.dump(payload, handle, indent=2, ensure_ascii=False)


def infer_state_from_location(
    city: str,
    pin_code: str,
    city_directory: List[Dict[str, Any]],
) -> Optional[str]:
    """Infer Indian state from city directory or any valid 6-digit Indian PIN code."""
    clean_city = (city or "").strip().lower()
    clean_pin = (pin_code or "").strip()

    if validate_pin_code(clean_pin):
        if clean_pin[:3] in _PIN_3_TO_STATE:
            return _PIN_3_TO_STATE[clean_pin[:3]]
        for entry in city_directory:
            prefixes = entry.get("pin_prefixes", [])
            if any(clean_pin.startswith(prefix) for prefix in prefixes):
                return entry.get("state")
        if clean_pin[:2] in _PIN_2_TO_STATE:
            return _PIN_2_TO_STATE[clean_pin[:2]]

    for entry in city_directory:
        if entry.get("city", "").lower() == clean_city:
            return entry.get("state")

    return None


def _collect_applicant_categories(applicant: Dict[str, Any]) -> List[str]:
    """Build normalized list of applicant category tags for subsidy matching."""
    categories: List[str] = []
    primary_cat = str(applicant.get("applicant_category") or "").strip()
    if primary_cat:
        categories.append(primary_cat)

    if applicant.get("is_woman_applicant") and "Woman Applicant" not in categories:
        categories.append("Woman Applicant")

    return categories


def evaluate_subsidies(
    applicant: Dict[str, Any],
    db_path: Optional[Path] = None,
) -> Dict[str, Any]:
    """Match applicant profile against mock state housing subsidies.

    Returns potentially applicable schemes, non-matching schemes with reasons,
    missing eligibility information, and required documents.
    """
    db = load_subsidy_database(db_path=db_path)
    schemes = db.get("subsidies", [])
    city_directory = db.get("city_directory", [])

    city = str(applicant.get("city") or "").strip()
    pin_code = str(applicant.get("pin_code") or "").strip()
    explicit_state = str(applicant.get("state") or "").strip()
    inferred_state = infer_state_from_location(city, pin_code, city_directory)
    effective_state = explicit_state or inferred_state or ""

    monthly_income = float(applicant.get("monthly_income") or 0.0)
    co_income = float(applicant.get("coapplicant_income") or 0.0)
    household_monthly_income = monthly_income + co_income

    applicant_categories = _collect_applicant_categories(applicant)
    is_first_time_buyer = applicant.get("is_first_time_buyer")
    property_value = applicant.get("property_value")
    carpet_area = applicant.get("carpet_area_sqm")

    applicable: List[Dict[str, Any]] = []
    not_applicable: List[Dict[str, Any]] = []

    if not validate_pin_code(pin_code):
        return {
            "effective_state": effective_state or "Unknown",
            "applicable_schemes": [],
            "not_applicable_schemes": [],
            "highest_estimated_subsidy": 0.0,
            "all_required_documents": [],
            "all_missing_information": ["Valid 6-digit property PIN code is required to evaluate location-based subsidies."],
            "location_error": "Invalid property PIN code; subsidy matching could not be completed.",
        }

    for scheme in schemes:
        scheme_state = scheme.get("state", "")
        eligible_cities = scheme.get("eligible_cities", [])
        eligible_prefixes = scheme.get("eligible_pin_prefixes", [])
        eligible_pins = scheme.get("eligible_pin_codes", [])
        scheme_categories = scheme.get("applicant_categories", [])
        income_limits = scheme.get("income_limits", {})
        prop_reqs = scheme.get("property_requirements", {})

        rejection_reasons: List[str] = []
        missing_info: List[str] = []
        met_conditions: List[str] = []

        # 1. State check
        is_all_states = scheme_state.lower() == "all states"
        if not is_all_states:
            if not effective_state:
                missing_info.append(f"State could not be determined for city '{city}'; confirm if property is in {scheme_state}.")
            elif effective_state.lower() != scheme_state.lower():
                rejection_reasons.append(f"Scheme applies to {scheme_state}, whereas target location resolves to {effective_state}.")
            else:
                met_conditions.append(f"Target state matches ({scheme_state}).")
        else:
            met_conditions.append("Pan-India Tier-2 pilot coverage.")

        # 2. City / PIN check
        all_cities_allowed = any("all" in c.lower() for c in eligible_cities)
        pin_match = (pin_code in eligible_pins) or any(pin_code.startswith(p) for p in eligible_prefixes)
        if all_cities_allowed:
            if eligible_prefixes and not pin_match:
                rejection_reasons.append(
                    f"PIN code {pin_code} does not match eligible prefixes ({', '.join(eligible_prefixes)}xxx) for this scheme."
                )
            elif not is_all_states:
                met_conditions.append(f"City ({city or effective_state}) and PIN ({pin_code}) match eligible state zone.")
        else:
            city_match = any(c.lower() == city.lower() for c in eligible_cities)
            if not (city_match and (not eligible_prefixes or pin_match)):
                if not city_match:
                    rejection_reasons.append(
                        f"City '{city or 'N/A'}' is outside eligible cities ({', '.join(eligible_cities)})."
                    )
                elif eligible_prefixes and not pin_match:
                    rejection_reasons.append(
                        f"PIN code {pin_code} does not match eligible prefixes ({', '.join(eligible_prefixes)}xxx) for this scheme."
                    )
            else:
                met_conditions.append(f"City ({city}) and PIN ({pin_code}) match eligible zones.")

        # 3. Category check
        if not applicant_categories:
            missing_info.append("Applicant category is not specified.")
        elif not any(cat in scheme_categories for cat in applicant_categories):
            rejection_reasons.append(
                f"Applicant category ({', '.join(applicant_categories)}) is not among eligible categories ({', '.join(scheme_categories)})."
            )
        else:
            matched_cats = [cat for cat in applicant_categories if cat in scheme_categories]
            met_conditions.append(f"Applicant category eligible ({', '.join(matched_cats)}).")

        # 4. Income check
        min_inc = float(income_limits.get("min_monthly_income", 0))
        max_inc = float(income_limits.get("max_monthly_income", float("inf")))
        if household_monthly_income <= 0:
            missing_info.append("Household monthly income is required.")
        elif household_monthly_income < min_inc:
            rejection_reasons.append(
                f"Household monthly income ({format_inr(household_monthly_income)}) is below scheme minimum ({format_inr(min_inc)})."
            )
        elif household_monthly_income > max_inc:
            rejection_reasons.append(
                f"Household monthly income ({format_inr(household_monthly_income)}) exceeds scheme limit ({format_inr(max_inc)})."
            )
        else:
            met_conditions.append(
                f"Household monthly income ({format_inr(household_monthly_income)}) is within limit (up to {format_inr(max_inc)})."
            )

        # 5. Property & first-time buyer checks
        if prop_reqs.get("first_time_buyer_required"):
            if is_first_time_buyer is None:
                missing_info.append("Confirm whether applicant is a first-time home buyer.")
            elif is_first_time_buyer is False:
                rejection_reasons.append("Scheme requires the applicant to be a first-time home buyer.")
            else:
                met_conditions.append("First-time home buyer requirement satisfied.")

        max_prop_val = prop_reqs.get("max_property_value")
        if max_prop_val is not None:
            if not property_value:
                missing_info.append(f"Property value not entered (scheme cap: {format_inr(max_prop_val)}).")
            elif float(property_value) > float(max_prop_val):
                rejection_reasons.append(
                    f"Property value ({format_inr(float(property_value))}) exceeds scheme maximum ({format_inr(max_prop_val)})."
                )
            else:
                met_conditions.append(f"Property value is within {format_inr(max_prop_val)} cap.")

        max_area = prop_reqs.get("max_carpet_area_sqm")
        if max_area is not None:
            if not carpet_area:
                missing_info.append(f"Carpet area not entered (scheme cap: {max_area} sq. m.).")
            elif float(carpet_area) > float(max_area):
                rejection_reasons.append(
                    f"Carpet area ({carpet_area} sq. m.) exceeds scheme limit ({max_area} sq. m.)."
                )
            else:
                met_conditions.append(f"Carpet area is within {max_area} sq. m. limit.")

        record = {
            "scheme_id": scheme.get("scheme_id", ""),
            "scheme_name": scheme["scheme_name"],
            "is_mock": bool(scheme.get("is_mock", True)),
            "state": scheme_state,
            "max_subsidy_amount": float(scheme.get("max_subsidy_amount", 0)),
            "validity": scheme.get("validity", "Demo"),
            "income_description": income_limits.get("description", ""),
            "property_notes": prop_reqs.get("notes", ""),
            "met_conditions": met_conditions,
            "missing_information": missing_info,
            "required_documents": scheme.get("required_documents", []),
            "rejection_reasons": rejection_reasons,
        }

        if rejection_reasons:
            not_applicable.append(record)
        else:
            applicable.append(record)

    highest_subsidy = max((s["max_subsidy_amount"] for s in applicable), default=0.0)

    all_docs: List[str] = []
    all_missing: List[str] = []
    for item in applicable:
        for doc in item["required_documents"]:
            if doc not in all_docs:
                all_docs.append(doc)
        for miss in item["missing_information"]:
            if miss not in all_missing:
                all_missing.append(miss)

    return {
        "effective_state": effective_state or "Unknown",
        "applicable_schemes": applicable,
        "not_applicable_schemes": not_applicable,
        "highest_estimated_subsidy": highest_subsidy,
        "all_required_documents": all_docs,
        "all_missing_information": all_missing,
        "location_error": None,
    }
