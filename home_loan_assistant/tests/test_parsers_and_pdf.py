"""Tests for payslip text/PDF parsing and ReportLab PDF readiness report generation."""

from pypdf import PdfReader
import io

from services.coapplicant_engine import analyze_coapplicant_impact
from services.document_parser import extract_text_from_pdf_bytes, parse_payslip_text
from services.eligibility_engine import evaluate_all_lenders
from services.pdf_generator import REQUIRED_DISCLAIMER, generate_readiness_pdf
from services.subsidy_engine import evaluate_subsidies


def test_parse_payslip_text_extracts_clean_values():
    sample = (
        "Employee Name: Rohan Verma\n"
        "Location: Indore, Madhya Pradesh\n"
        "PIN Code: 452001\n"
        "Net Salary Payable: INR 72,000\n"
        "Existing Monthly EMI: Rs. 15,000\n"
        "Requested Home Loan Amount: INR 30,00,000\n"
        "Preferred Tenure: 20 Years\n"
    )
    parsed = parse_payslip_text(sample)
    assert parsed["monthly_net_salary"] == 72000.0
    assert parsed["existing_emi"] == 15000.0
    assert parsed["requested_loan_amount"] == 3000000.0
    assert parsed["preferred_tenure_years"] == 20
    assert parsed["applicant_name"] == "Rohan Verma"
    assert parsed["city"] == "Indore"
    assert parsed["pin_code"] == "452001"
    assert not parsed["needs_user_confirmation"]


def test_parse_payslip_detects_missing_and_ambiguous_fields():
    ambiguous_sample = (
        "Net Salary: INR 50,000\n"
        "Take Home Salary: INR 52,000\n"
    )
    parsed = parse_payslip_text(ambiguous_sample)
    assert parsed["needs_user_confirmation"] is True
    assert len(parsed["ambiguities"]) >= 1
    assert any("Existing monthly EMI" in m for m in parsed["missing_fields"])
    assert any("Requested loan amount" in m for m in parsed["missing_fields"])


def test_pdf_report_generation_produces_valid_multipage_pdf():
    applicant = {
        "full_name": "Aarav Sharma",
        "monthly_income": 55000.0,
        "existing_emi": 6000.0,
        "city": "Jaipur",
        "state": "Rajasthan",
        "pin_code": "302017",
        "requested_loan_amount": 2200000.0,
        "employment_type": "Salaried",
        "applicant_category": "LIG",
        "is_first_time_buyer": True,
        "is_woman_applicant": False,
        "preferred_tenure_years": 20,
        "coapplicant_income": 0.0,
        "coapplicant_emi": 0.0,
        "property_value": 2800000.0,
        "carpet_area_sqm": 75.0,
    }
    eligibility = evaluate_all_lenders(applicant)
    subsidies = evaluate_subsidies(applicant)
    coapplicant = analyze_coapplicant_impact(applicant)

    pdf_bytes = generate_readiness_pdf(
        applicant=applicant,
        eligibility_summary=eligibility,
        subsidy_summary=subsidies,
        coapplicant_summary=coapplicant,
        reference_number="HLA-AS-TEST01",
    )

    assert pdf_bytes.startswith(b"%PDF")
    reader = PdfReader(io.BytesIO(pdf_bytes))
    assert len(reader.pages) >= 1
    extracted = "\n".join(page.extract_text() or "" for page in reader.pages)
    assert "Home Loan Eligibility & Readiness Report" in extracted
    assert "HLA-AS-TEST01" in extracted
    assert "Aarav Sharma" in extracted
    assert "Eligible Loan Range" in extracted
    assert "Monthly EMI Breakdown" in extracted
    assert "configured lender policy rules" in extracted
    assert REQUIRED_DISCLAIMER[:40] in extracted

    # Verify in-memory PDF text extraction works via document_parser
    roundtrip_text = extract_text_from_pdf_bytes(pdf_bytes)
    assert "Home Loan Eligibility & Readiness Report" in roundtrip_text

