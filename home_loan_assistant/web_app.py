"""Standard localhost web application (Starlette + Uvicorn) for the Home Loan Eligibility & Subsidy Assistant."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, List

import uvicorn
from starlette.applications import Starlette
from starlette.requests import Request
from starlette.responses import JSONResponse, Response
from starlette.routing import Mount, Route
from starlette.staticfiles import StaticFiles
from starlette.templating import Jinja2Templates

from services.coapplicant_engine import analyze_coapplicant_impact
from services.document_parser import extract_text_from_pdf_bytes, parse_payslip_text
from services.eligibility_engine import evaluate_all_lenders, load_lender_rules, save_lender_rules
from services.emi_calculator import (
    calculate_emi,
    calculate_foir,
    calculate_loan_cost_breakdown,
    calculate_max_principal,
)
from services.pdf_generator import generate_readiness_pdf, generate_reference_number
from services.subsidy_engine import (
    evaluate_subsidies,
    infer_state_from_location,
    load_subsidy_database,
    save_subsidy_database,
)
from utils.validators import validate_applicant_data

BASE_DIR = Path(__file__).resolve().parent
TEMPLATES = Jinja2Templates(directory=str(BASE_DIR / "templates"))


def _normalize_applicant(raw: Dict[str, Any], city_directory: List[Dict[str, Any]]) -> Dict[str, Any]:
    """Normalize incoming JSON applicant fields and resolve state from city/PIN if blank."""
    city = str(raw.get("city") or "").strip()
    pin_code = str(raw.get("pin_code") or "").strip()
    explicit_state = str(raw.get("state") or "").strip()
    resolved_state = explicit_state or (infer_state_from_location(city, pin_code, city_directory) or "")

    def _opt_float(val: Any) -> float | None:
        if val in (None, "", 0, "0"):
            return None
        fval = float(val)
        return fval if fval > 0 else None

    return {
        "full_name": str(raw.get("full_name") or "").strip(),
        "monthly_income": float(raw.get("monthly_income") or 0.0),
        "existing_emi": float(raw.get("existing_emi") or 0.0),
        "city": city,
        "state": resolved_state,
        "pin_code": pin_code,
        "requested_loan_amount": float(raw.get("requested_loan_amount") or 0.0),
        "employment_type": str(raw.get("employment_type") or "Salaried").strip(),
        "applicant_category": str(raw.get("applicant_category") or "General").strip(),
        "is_first_time_buyer": bool(raw.get("is_first_time_buyer", True)),
        "is_woman_applicant": bool(raw.get("is_woman_applicant", False)),
        "preferred_tenure_years": int(float(raw.get("preferred_tenure_years") or 20)),
        "coapplicant_income": float(raw.get("coapplicant_income") or 0.0),
        "coapplicant_emi": float(raw.get("coapplicant_emi") or 0.0),
        "property_value": _opt_float(raw.get("property_value")),
        "carpet_area_sqm": _opt_float(raw.get("carpet_area_sqm")),
    }


def _build_lender_details(results: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Attach EMI breakdown & tenure sensitivity table to each lender evaluation result."""
    enriched: List[Dict[str, Any]] = []
    for res in results:
        req_bd = calculate_loan_cost_breakdown(
            res["requested_loan_amount"],
            res["interest_rate"],
            res["recommended_tenure_years"],
        )
        elig_bd = calculate_loan_cost_breakdown(
            res["max_eligible_loan"],
            res["interest_rate"],
            res["recommended_tenure_years"],
        )
        tenure_points = [
            t
            for t in [5, 10, 15, 20, 25, 30]
            if res["min_tenure_years"] <= t <= res["max_tenure_years"]
        ]
        if res["recommended_tenure_years"] not in tenure_points:
            tenure_points.append(res["recommended_tenure_years"])
            tenure_points.sort()

        sensitivity = []
        for t in tenure_points:
            if res["eligible_for_lender"] and res["max_allowable_emi"] > 0:
                raw_p = calculate_max_principal(res["max_allowable_emi"], res["interest_rate"], t)
                max_p = round(min(raw_p, res["max_lender_cap"]), 2)
            else:
                max_p = 0.0
            req_emi = round(calculate_emi(res["requested_loan_amount"], res["interest_rate"], t), 2)
            sensitivity.append(
                {
                    "tenure_years": t,
                    "max_eligible_loan": max_p,
                    "requested_loan_emi": req_emi,
                    "fits_requested": max_p >= res["requested_loan_amount"] > 0,
                }
            )

        item = dict(res)
        item["requested_breakdown"] = req_bd
        item["eligible_breakdown"] = elig_bd
        item["tenure_sensitivity"] = sensitivity
        enriched.append(item)
    return enriched


async def home_page(request: Request) -> Response:
    """Serve the single-page standard HTML/CSS/JS banking dashboard."""
    subsidy_db = load_subsidy_database()
    return TEMPLATES.TemplateResponse(
        request,
        "index.html",
        {
            "cities": [c["city"] for c in subsidy_db.get("city_directory", [])],
        },
    )


async def api_bootstrap(request: Request) -> JSONResponse:
    """Return city directory, lender rules, and subsidy database for UI controls."""
    subsidy_db = load_subsidy_database()
    lenders = load_lender_rules()
    return JSONResponse(
        {
            "city_directory": subsidy_db.get("city_directory", []),
            "lenders": lenders,
            "subsidies": subsidy_db.get("subsidies", []),
        }
    )


async def api_infer_state(request: Request) -> JSONResponse:
    """Resolve Indian state from city name and/or 6-digit PIN code."""
    city = request.query_params.get("city", "")
    pin_code = request.query_params.get("pin_code", "")
    subsidy_db = load_subsidy_database()
    state = infer_state_from_location(city, pin_code, subsidy_db.get("city_directory", []))
    return JSONResponse({"state": state or ""})


async def api_parse_payslip(request: Request) -> JSONResponse:
    """Extract payslip text in memory from PDF upload or pasted text and detect ambiguities."""
    content_type = request.headers.get("content-type", "")
    raw_text = ""

    if "multipart/form-data" in content_type:
        form = await request.form()
        uploaded = form.get("file")
        pasted = str(form.get("text") or "")
        if uploaded is not None and hasattr(uploaded, "read"):
            pdf_bytes = await uploaded.read()
            if pdf_bytes:
                try:
                    raw_text = extract_text_from_pdf_bytes(pdf_bytes)
                except ValueError as exc:
                    return JSONResponse({"error": str(exc)}, status_code=400)
        if not raw_text and pasted.strip():
            raw_text = pasted
    else:
        payload = await request.json()
        raw_text = str(payload.get("text") or "")

    parsed = parse_payslip_text(raw_text)
    parsed["extracted_text"] = raw_text
    return JSONResponse(parsed)


async def api_assess(request: Request) -> JSONResponse:
    """Validate applicant inputs and execute lender, FOIR, subsidy, and co-applicant engines."""
    payload = await request.json()
    subsidy_db = load_subsidy_database()
    city_dir = subsidy_db.get("city_directory", [])
    lenders = load_lender_rules()

    applicant = _normalize_applicant(payload, city_dir)
    validation = validate_applicant_data(applicant, city_directory=city_dir)
    if not validation.is_valid:
        return JSONResponse(
            {
                "is_valid": False,
                "errors": validation.errors,
                "warnings": validation.warnings,
                "missing_confirmations": validation.missing_confirmations,
            },
            status_code=400,
        )

    include_coapplicant = bool(payload.get("include_coapplicant", applicant["coapplicant_income"] > 0))
    use_coapp = include_coapplicant and applicant["coapplicant_income"] > 0

    eligibility = evaluate_all_lenders(applicant, lenders=lenders, use_coapplicant=use_coapp)
    eligibility["results"] = _build_lender_details(eligibility["results"])

    subsidies = evaluate_subsidies(applicant)
    coapplicant = analyze_coapplicant_impact(applicant, lenders=lenders)

    eff_income = applicant["monthly_income"] + (applicant["coapplicant_income"] if use_coapp else 0.0)
    eff_emi = applicant["existing_emi"] + (applicant["coapplicant_emi"] if use_coapp else 0.0)
    current_foir = calculate_foir(eff_emi, eff_income) if eff_income > 0 else 0.0

    ref_no = str(payload.get("reference_number") or "").strip() or generate_reference_number(applicant["full_name"])

    return JSONResponse(
        {
            "is_valid": True,
            "reference_number": ref_no,
            "applicant": applicant,
            "include_coapplicant": use_coapp,
            "effective_income": eff_income,
            "effective_existing_emi": eff_emi,
            "current_foir_pct": round(current_foir, 2),
            "validation": {
                "errors": validation.errors,
                "warnings": validation.warnings,
                "missing_confirmations": validation.missing_confirmations,
            },
            "eligibility": eligibility,
            "subsidies": subsidies,
            "coapplicant": coapplicant,
        }
    )


async def api_coapplicant_sim(request: Request) -> JSONResponse:
    """Simulate co-applicant income & EMI impact without modifying saved applicant state."""
    payload = await request.json()
    subsidy_db = load_subsidy_database()
    city_dir = subsidy_db.get("city_directory", [])
    lenders = load_lender_rules()

    applicant = _normalize_applicant(payload, city_dir)
    analysis = analyze_coapplicant_impact(applicant, lenders=lenders)
    return JSONResponse(analysis)


async def api_report_pdf(request: Request) -> Response:
    """Generate and return the ReportLab PDF Readiness Certificate."""
    payload = await request.json()
    subsidy_db = load_subsidy_database()
    city_dir = subsidy_db.get("city_directory", [])
    lenders = load_lender_rules()

    applicant = _normalize_applicant(payload, city_dir)
    validation = validate_applicant_data(applicant, city_directory=city_dir)
    if not validation.is_valid:
        return JSONResponse({"errors": validation.errors}, status_code=400)

    include_coapplicant = bool(payload.get("include_coapplicant", applicant["coapplicant_income"] > 0))
    use_coapp = include_coapplicant and applicant["coapplicant_income"] > 0
    eligibility = evaluate_all_lenders(applicant, lenders=lenders, use_coapplicant=use_coapp)
    subsidies = evaluate_subsidies(applicant)
    coapplicant = analyze_coapplicant_impact(applicant, lenders=lenders)

    ref_no = str(payload.get("reference_number") or "").strip() or generate_reference_number(applicant["full_name"])
    user_role = str(payload.get("user_role") or "Prospective Home Loan Applicant")

    pdf_bytes = generate_readiness_pdf(
        applicant=applicant,
        eligibility_summary=eligibility,
        subsidy_summary=subsidies,
        coapplicant_summary=coapplicant,
        user_role=user_role,
        reference_number=ref_no,
    )
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'attachment; filename="{ref_no}_Home_Loan_Readiness_Report.pdf"'
        },
    )


async def api_save_lender(request: Request) -> JSONResponse:
    """Update an existing lender or add a new lender to data/lender_rules.json."""
    payload = await request.json()
    lenders = load_lender_rules()
    lender_id = str(payload.get("id") or "").strip()
    name = str(payload.get("name") or "").strip()
    emp_types = payload.get("employment_types") or []
    min_t = int(payload.get("min_tenure_years", 5))
    max_t = int(payload.get("max_tenure_years", 30))

    if not name:
        return JSONResponse({"error": "Lender name is required."}, status_code=400)
    if not emp_types:
        return JSONResponse({"error": "Select at least one supported employment type."}, status_code=400)
    if min_t > max_t:
        return JSONResponse({"error": "Minimum tenure cannot exceed maximum tenure."}, status_code=400)

    existing_idx = next((i for i, item in enumerate(lenders) if item.get("id") == lender_id), None)
    if existing_idx is not None:
        lenders[existing_idx] = {
            **lenders[existing_idx],
            "name": name,
            "interest_rate": float(payload["interest_rate"]),
            "max_foir": float(payload["max_foir"]),
            "min_income": int(payload["min_income"]),
            "max_loan_amount": int(payload["max_loan_amount"]),
            "min_tenure_years": min_t,
            "max_tenure_years": max_t,
            "allows_coapplicant": bool(payload.get("allows_coapplicant", False)),
            "employment_types": list(emp_types),
        }
    else:
        new_id = lender_id or f"LENDER_{len(lenders) + 1}"
        lenders.append(
            {
                "id": new_id,
                "name": name,
                "interest_rate": float(payload["interest_rate"]),
                "max_foir": float(payload["max_foir"]),
                "min_income": int(payload["min_income"]),
                "max_loan_amount": int(payload["max_loan_amount"]),
                "min_tenure_years": min_t,
                "max_tenure_years": max_t,
                "allows_coapplicant": bool(payload.get("allows_coapplicant", True)),
                "employment_types": list(emp_types),
                "processing_fee_pct": float(payload.get("processing_fee_pct", 0.5)),
                "other_conditions": payload.get("other_conditions") or ["Configured via Policy & Rules Manager"],
            }
        )

    save_lender_rules(lenders)
    return JSONResponse({"status": "saved", "lenders": lenders})


async def api_save_subsidy(request: Request) -> JSONResponse:
    """Update a state housing subsidy scheme in data/subsidy_database.json."""
    payload = await request.json()
    sub_db = load_subsidy_database()
    schemes = sub_db.get("subsidies", [])
    scheme_id = str(payload.get("scheme_id") or "").strip()

    idx = next((i for i, item in enumerate(schemes) if item.get("scheme_id") == scheme_id), None)
    if idx is None:
        return JSONResponse({"error": f"Unknown scheme_id '{scheme_id}'."}, status_code=404)

    prefixes = payload.get("eligible_pin_prefixes")
    if isinstance(prefixes, str):
        prefixes = [p.strip() for p in prefixes.split(",") if p.strip()]

    schemes[idx] = {
        **schemes[idx],
        "scheme_name": str(payload.get("scheme_name") or schemes[idx]["scheme_name"]).strip(),
        "state": str(payload.get("state") or schemes[idx]["state"]).strip(),
        "max_subsidy_amount": int(payload.get("max_subsidy_amount", schemes[idx]["max_subsidy_amount"])),
        "validity": str(payload.get("validity") or schemes[idx].get("validity", "")).strip(),
        "applicant_categories": payload.get("applicant_categories") or schemes[idx]["applicant_categories"],
        "eligible_pin_prefixes": prefixes if prefixes is not None else schemes[idx].get("eligible_pin_prefixes", []),
        "income_limits": {
            **schemes[idx]["income_limits"],
            "min_monthly_income": int(payload.get("min_monthly_income", schemes[idx]["income_limits"].get("min_monthly_income", 0))),
            "max_monthly_income": int(payload.get("max_monthly_income", schemes[idx]["income_limits"].get("max_monthly_income", 100000))),
        },
    }
    sub_db["subsidies"] = schemes
    save_subsidy_database(sub_db)
    return JSONResponse({"status": "saved", "subsidies": schemes})


routes = [
    Route("/", home_page, methods=["GET"]),
    Route("/api/bootstrap", api_bootstrap, methods=["GET"]),
    Route("/api/infer-state", api_infer_state, methods=["GET"]),
    Route("/api/parse-payslip", api_parse_payslip, methods=["POST"]),
    Route("/api/assess", api_assess, methods=["POST"]),
    Route("/api/coapplicant", api_coapplicant_sim, methods=["POST"]),
    Route("/api/report.pdf", api_report_pdf, methods=["POST"]),
    Route("/api/rules/lenders", api_save_lender, methods=["POST"]),
    Route("/api/rules/subsidies", api_save_subsidy, methods=["POST"]),
    Mount("/static", app=StaticFiles(directory=str(BASE_DIR / "static")), name="static"),
]

app = Starlette(debug=False, routes=routes)


if __name__ == "__main__":
    uvicorn.run(app, host="127.0.0.1", port=8000)
