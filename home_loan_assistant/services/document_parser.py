"""In-memory PDF and mock payslip text parser with ambiguity detection."""

from __future__ import annotations

import io
import re
from typing import Any, Dict, List, Optional

try:
    import pdfplumber
except ImportError:  # pragma: no cover
    pdfplumber = None

try:
    from pypdf import PdfReader
except ImportError:  # pragma: no cover
    PdfReader = None


_AMOUNT_TOKEN = r"(?:INR|Rs\.?|₹)?\s*([0-9][0-9,]*(?:\.[0-9]{1,2})?)\s*(lakhs?|lacs?|l|crores?|cr)?"


def _parse_indian_number(raw_digits: str, unit: Optional[str] = None) -> float:
    """Convert Indian formatted number strings (e.g., '22,00,000' or '22 Lakhs') to float."""
    cleaned = raw_digits.replace(",", "").strip()
    value = float(cleaned)
    if unit:
        u = unit.lower()
        if u.startswith("lak") or u.startswith("lac") or u == "l":
            value *= 100_000.0
        elif u.startswith("cr"):
            value *= 10_000_000.0
    return value


def extract_text_from_pdf_bytes(pdf_bytes: bytes) -> str:
    """Extract text from an uploaded PDF completely in memory without persisting to disk."""
    if not pdf_bytes:
        raise ValueError("Uploaded PDF file is empty.")

    text_chunks: List[str] = []

    if pdfplumber is not None:
        try:
            with pdfplumber.open(io.BytesIO(pdf_bytes)) as pdf:
                for page in pdf.pages:
                    page_text = page.extract_text() or ""
                    if page_text.strip():
                        text_chunks.append(page_text)
        except Exception:
            text_chunks = []

    if not text_chunks and PdfReader is not None:
        reader = PdfReader(io.BytesIO(pdf_bytes))
        for page in reader.pages:
            page_text = page.extract_text() or ""
            if page_text.strip():
                text_chunks.append(page_text)

    combined = "\n".join(text_chunks).strip()
    if not combined:
        raise ValueError(
            "Could not extract readable text from the PDF. "
            "If this is a scanned image PDF, please enter or paste the payslip text manually."
        )
    return combined


def _find_labeled_amounts(text: str, patterns: List[str]) -> List[float]:
    """Extract all numeric matches for a list of regex label patterns."""
    matches: List[float] = []
    for pattern in patterns:
        regex = re.compile(pattern, re.IGNORECASE)
        for m in regex.finditer(text):
            val = _parse_indian_number(m.group(1), m.group(2) if m.lastindex and m.lastindex >= 2 else None)
            if val not in matches:
                matches.append(val)
    return matches


def parse_payslip_text(text: str) -> Dict[str, Any]:
    """Parse monthly net salary, existing EMI, and requested loan amount from payslip/summary text.

    Detects missing or ambiguous fields instead of silently assuming values.
    """
    if not text or not text.strip():
        return {
            "monthly_net_salary": None,
            "existing_emi": None,
            "requested_loan_amount": None,
            "preferred_tenure_years": None,
            "applicant_name": None,
            "ambiguities": [],
            "missing_fields": ["Monthly net salary", "Existing EMI obligations", "Requested loan amount"],
            "needs_user_confirmation": True,
            "raw_text_preview": "",
        }

    net_salary_patterns = [
        rf"(?:(?:monthly\s*)?net\s*(?:salary|pay|income|amount|take[\s-]*home)(?:\s*(?:payable|amount))?|net\s*payable|total\s*net\s*payable|take[\s-]*home\s*(?:pay|salary))\s*[:\-=]?\s*{_AMOUNT_TOKEN}",
    ]
    gross_salary_patterns = [
        rf"(?:gross\s*(?:salary|earnings|pay)|total\s*earnings)\s*[:\-=]?\s*{_AMOUNT_TOKEN}",
    ]
    emi_patterns = [
        rf"(?:existing\s*(?:monthly\s*)?(?:car\s*|personal\s*|education\s*|bike\s*|loan\s*)?emi(?:\s*obligations?)?|monthly\s*(?:loan\s*)?obligations?|total\s*emi|current\s*emi|loan\s*deduction)\s*[:\-=]?\s*{_AMOUNT_TOKEN}",
    ]
    requested_loan_patterns = [
        rf"(?:requested\s*(?:home\s*)?loan(?:\s*amount)?|loan\s*required|desired\s*loan)\s*[:\-=]?\s*{_AMOUNT_TOKEN}",
    ]

    net_candidates = _find_labeled_amounts(text, net_salary_patterns)
    gross_candidates = _find_labeled_amounts(text, gross_salary_patterns)
    emi_candidates = _find_labeled_amounts(text, emi_patterns)
    loan_candidates = _find_labeled_amounts(text, requested_loan_patterns)

    name_match = re.search(r"(?:employee\s*name|applicant\s*name|name)\s*[:\-]\s*([A-Za-z][A-Za-z \.]{1,50})", text, re.IGNORECASE)
    tenure_match = re.search(r"(?:preferred\s*tenure|tenure)\s*[:\-]?\s*(\d{1,2})\s*(?:years?|yrs?)", text, re.IGNORECASE)
    pin_match = re.search(r"(?:pin\s*code|pincode|pin|postal\s*code)?\s*[:\-]?\s*\b([1-8][0-9]{5})\b", text, re.IGNORECASE)
    location_match = re.search(r"(?:target\s*city|property\s*city|location|city)\s*[:\-]\s*([A-Za-z][A-Za-z ]{1,30})", text, re.IGNORECASE)

    ambiguities: List[str] = []
    missing_fields: List[str] = []

    monthly_net_salary: Optional[float] = None
    if len(net_candidates) == 1:
        monthly_net_salary = net_candidates[0]
    elif len(net_candidates) > 1:
        ambiguities.append(
            f"Multiple net salary figures detected ({', '.join(str(int(x)) for x in net_candidates)}). "
            "Please confirm the exact monthly net salary."
        )
    elif gross_candidates:
        ambiguities.append(
            f"Only gross salary ({int(gross_candidates[0])}) was detected without an explicit Net Salary line. "
            "Please enter/confirm your net take-home monthly income."
        )
    else:
        missing_fields.append("Monthly net salary")

    existing_emi: Optional[float] = None
    if len(emi_candidates) == 1:
        existing_emi = emi_candidates[0]
    elif len(emi_candidates) > 1:
        ambiguities.append(
            f"Multiple EMI lines detected ({', '.join(str(int(x)) for x in emi_candidates)}). "
            "Please confirm the combined existing monthly EMI total."
        )
    else:
        missing_fields.append("Existing monthly EMI obligations (confirm ₹0 if none)")

    requested_loan_amount: Optional[float] = None
    if len(loan_candidates) == 1:
        requested_loan_amount = loan_candidates[0]
    elif len(loan_candidates) > 1:
        ambiguities.append(
            f"Multiple requested loan amounts found ({', '.join(str(int(x)) for x in loan_candidates)}). "
            "Please confirm the target loan amount."
        )
    else:
        missing_fields.append("Requested loan amount")

    extracted_city = location_match.group(1).strip().split(",")[0].strip() if location_match else None
    emp_match = re.search(r"\b(self[\s-]*employed|salaried)\b", text, re.IGNORECASE)
    extracted_emp = None
    if emp_match:
        extracted_emp = "Self-employed" if "self" in emp_match.group(1).lower() else "Salaried"

    return {
        "monthly_net_salary": monthly_net_salary,
        "existing_emi": existing_emi,
        "requested_loan_amount": requested_loan_amount,
        "preferred_tenure_years": int(tenure_match.group(1)) if tenure_match else None,
        "applicant_name": name_match.group(1).strip().splitlines()[0] if name_match else None,
        "employment_type": extracted_emp,
        "city": extracted_city,
        "pin_code": pin_match.group(1) if pin_match else None,
        "net_salary_candidates": net_candidates,
        "emi_candidates": emi_candidates,
        "loan_candidates": loan_candidates,
        "ambiguities": ambiguities,
        "missing_fields": missing_fields,
        "needs_user_confirmation": bool(ambiguities or missing_fields),
        "raw_text_preview": text[:600],
    }
