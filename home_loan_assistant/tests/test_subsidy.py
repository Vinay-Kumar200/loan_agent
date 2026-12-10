"""Tests for mock state housing subsidy lookup and PIN validation."""

from services.subsidy_engine import evaluate_subsidies, infer_state_from_location
from utils.validators import validate_pin_code


def test_all_india_pin_state_inference():
    assert infer_state_from_location("Tirupati", "517501", []) == "Andhra Pradesh"
    assert infer_state_from_location("Chandigarh", "160017", []) == "Chandigarh"
    assert infer_state_from_location("Panaji", "403001", []) == "Goa"
    assert infer_state_from_location("Ranchi", "834001", []) == "Jharkhand"
    assert infer_state_from_location("Guwahati", "781005", []) == "Assam"


def test_valid_and_invalid_pin_codes():
    assert validate_pin_code("302017")
    assert validate_pin_code("411038")
    assert not validate_pin_code("000000")
    assert not validate_pin_code("912345")
    assert not validate_pin_code("30201")
    assert not validate_pin_code("30201A")


def test_subsidy_matching_for_jaipur_lig():
    applicant = {
        "full_name": "Aarav Sharma",
        "monthly_income": 55000,
        "coapplicant_income": 0,
        "city": "Jaipur",
        "state": "Rajasthan",
        "pin_code": "302017",
        "applicant_category": "LIG",
        "is_first_time_buyer": True,
        "is_woman_applicant": False,
        "property_value": 2800000,
        "carpet_area_sqm": 75,
    }
    res = evaluate_subsidies(applicant)
    assert res["location_error"] is None
    assert res["effective_state"] == "Rajasthan"
    scheme_ids = {s["scheme_id"] for s in res["applicable_schemes"]}
    assert "MOCK-RJ-01" in scheme_ids
    assert "MOCK-NAT-01" in scheme_ids
    assert res["highest_estimated_subsidy"] >= 220000
    assert len(res["all_required_documents"]) > 0


def test_subsidy_reports_missing_property_info_without_guessing():
    applicant = {
        "full_name": "Priya Deshmukh",
        "monthly_income": 45000,
        "coapplicant_income": 0,
        "city": "Pune",
        "pin_code": "411038",
        "applicant_category": "Woman Applicant",
        "is_first_time_buyer": None,
        "is_woman_applicant": True,
    }
    res = evaluate_subsidies(applicant)
    mh = next(s for s in res["applicable_schemes"] if s["scheme_id"] == "MOCK-MH-01")
    assert len(mh["missing_information"]) >= 2


def test_subsidy_invalid_pin_returns_location_error():
    applicant = {
        "full_name": "Test Buyer",
        "monthly_income": 40000,
        "city": "Jaipur",
        "pin_code": "99999",
        "applicant_category": "EWS",
    }
    res = evaluate_subsidies(applicant)
    assert res["location_error"] is not None
    assert res["applicable_schemes"] == []
