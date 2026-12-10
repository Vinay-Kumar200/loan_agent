"""Integration tests for the Starlette localhost web application ASGI endpoints."""

import asyncio
import json
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import urlencode

from web_app import app


def _asgi_request(
    method: str,
    path: str,
    query: Optional[Dict[str, str]] = None,
    json_body: Optional[Dict[str, Any]] = None,
) -> Tuple[int, Dict[str, str], bytes]:
    """Invoke the Starlette ASGI app directly without external test client packages."""
    body_bytes = json.dumps(json_body).encode("utf-8") if json_body is not None else b""
    headers: List[Tuple[bytes, bytes]] = []
    if json_body is not None:
        headers.append((b"content-type", b"application/json"))
        headers.append((b"content-length", str(len(body_bytes)).encode("ascii")))

    scope = {
        "type": "http",
        "asgi": {"version": "3.0"},
        "http_version": "1.1",
        "method": method.upper(),
        "scheme": "http",
        "path": path,
        "raw_path": path.encode("ascii"),
        "query_string": urlencode(query or {}).encode("ascii"),
        "headers": headers,
        "client": ("127.0.0.1", 12345),
        "server": ("127.0.0.1", 8000),
    }

    sent_status = 500
    sent_headers: Dict[str, str] = {}
    sent_body = bytearray()
    body_delivered = False

    async def receive():
        nonlocal body_delivered
        if not body_delivered:
            body_delivered = True
            return {"type": "http.request", "body": body_bytes, "more_body": False}
        return {"type": "http.disconnect"}

    async def send(message):
        nonlocal sent_status, sent_headers
        if message["type"] == "http.response.start":
            sent_status = message["status"]
            sent_headers = {k.decode("latin-1").lower(): v.decode("latin-1") for k, v in message.get("headers", [])}
        elif message["type"] == "http.response.body":
            sent_body.extend(message.get("body", b""))

    asyncio.run(app(scope, receive, send))
    return sent_status, sent_headers, bytes(sent_body)


def test_home_page_and_bootstrap():
    status, _, body = _asgi_request("GET", "/")
    assert status == 200
    assert "Home Loan Eligibility" in body.decode("utf-8")

    b_status, _, b_body = _asgi_request("GET", "/api/bootstrap")
    assert b_status == 200
    data = json.loads(b_body)
    assert len(data["lenders"]) >= 6
    assert len(data["subsidies"]) >= 7
    assert len(data["city_directory"]) >= 20


def test_infer_state_endpoint():
    status, _, body = _asgi_request("GET", "/api/infer-state", query={"city": "Tirupati", "pin_code": "517501"})
    assert status == 200
    assert json.loads(body)["state"] == "Andhra Pradesh"


def test_parse_payslip_and_full_assessment_and_pdf():
    p_status, _, p_body = _asgi_request(
        "POST",
        "/api/parse-payslip",
        json_body={
            "text": (
                "Employee Name: Sneha Kulkarni\n"
                "Location: Nashik, Maharashtra\n"
                "PIN Code: 422005\n"
                "Net Salary Payable: INR 65,000\n"
                "Existing Monthly EMI: Rs. 8,000\n"
                "Requested Home Loan Amount: INR 28,00,000\n"
                "Preferred Tenure: 20 Years\n"
            )
        },
    )
    assert p_status == 200
    parsed = json.loads(p_body)
    assert parsed["monthly_net_salary"] == 65000.0
    assert parsed["existing_emi"] == 8000.0
    assert parsed["requested_loan_amount"] == 2800000.0

    assess_payload = {
        "full_name": "Sneha Kulkarni",
        "monthly_income": 65000,
        "existing_emi": 8000,
        "city": "Nashik",
        "pin_code": "422005",
        "requested_loan_amount": 2800000,
        "employment_type": "Salaried",
        "applicant_category": "Woman Applicant",
        "is_first_time_buyer": True,
        "is_woman_applicant": True,
        "preferred_tenure_years": 20,
    }
    a_status, _, a_body = _asgi_request("POST", "/api/assess", json_body=assess_payload)
    assert a_status == 200
    assessed = json.loads(a_body)
    assert assessed["is_valid"] is True
    assert assessed["subsidies"]["effective_state"] == "Maharashtra"
    assert assessed["eligibility"]["eligible_loan_range"]["max"] > 0
    assert assessed["eligibility"]["emi_breakdown"] is not None

    pdf_status, pdf_headers, pdf_body = _asgi_request("POST", "/api/report.pdf", json_body=assess_payload)
    assert pdf_status == 200
    assert pdf_headers["content-type"] == "application/pdf"
    assert pdf_body.startswith(b"%PDF")


def test_assess_rejects_invalid_input():
    bad_status, _, bad_body = _asgi_request(
        "POST",
        "/api/assess",
        json_body={
            "full_name": "A",
            "monthly_income": 0,
            "existing_emi": 0,
            "city": "",
            "pin_code": "00000",
            "requested_loan_amount": 0,
            "employment_type": "Salaried",
        },
    )
    assert bad_status == 400
    parsed = json.loads(bad_body)
    assert parsed["is_valid"] is False
    assert len(parsed["errors"]) >= 4
