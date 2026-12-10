"""Streamlit web application for the AI-Powered Home Loan Eligibility & Subsidy Assistant."""

from __future__ import annotations

from typing import Any, Dict, List

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from services.coapplicant_engine import analyze_coapplicant_impact
from services.document_parser import extract_text_from_pdf_bytes, parse_payslip_text
from services.eligibility_engine import evaluate_all_lenders, load_lender_rules, save_lender_rules
from services.emi_calculator import calculate_emi, calculate_foir, calculate_loan_cost_breakdown, calculate_max_principal
from services.pdf_generator import generate_readiness_pdf, generate_reference_number
from services.subsidy_engine import (
    evaluate_subsidies,
    infer_state_from_location,
    load_subsidy_database,
    save_subsidy_database,
)
from utils.formatting import format_inr, format_percentage
from utils.validators import VALID_CATEGORIES, VALID_EMPLOYMENT_TYPES, validate_applicant_data

PAGES = [
    "Applicant Details",
    "Home Dashboard",
    "Loan Eligibility Calculator",
    "Lender Comparison",
    "Subsidy Finder",
    "Co-Applicant Analysis",
    "Downloadable Reports",
    "Policy & Rules Manager",
]


def empty_applicant_profile() -> Dict[str, Any]:
    """Return a clean blank applicant profile for live end-to-end intake."""
    return {
        "full_name": "",
        "monthly_income": 0.0,
        "existing_emi": 0.0,
        "city": "",
        "state": "",
        "pin_code": "",
        "requested_loan_amount": 0.0,
        "employment_type": "Salaried",
        "applicant_category": "General",
        "is_first_time_buyer": True,
        "is_woman_applicant": False,
        "preferred_tenure_years": 20,
        "coapplicant_income": 0.0,
        "coapplicant_emi": 0.0,
        "property_value": None,
        "carpet_area_sqm": None,
    }


def inject_custom_css() -> None:
    """Apply clean navy-blue and white banking dashboard styling."""
    st.markdown(
        """
        <style>
            .block-container {
                padding-top: 1.5rem;
                padding-bottom: 2.5rem;
            }
            .bank-banner {
                background: linear-gradient(135deg, #0B1F3A 0%, #1D4E89 100%);
                color: #FFFFFF;
                padding: 1.25rem 1.5rem;
                border-radius: 10px;
                margin-bottom: 1.25rem;
                box-shadow: 0 2px 8px rgba(11, 31, 58, 0.12);
            }
            .bank-banner h1 {
                margin: 0;
                font-size: 1.55rem;
                font-weight: 700;
                color: #FFFFFF;
            }
            .bank-banner p {
                margin: 0.35rem 0 0 0;
                font-size: 0.92rem;
                color: #DCE6F2;
            }
            .kpi-card {
                background-color: #FFFFFF;
                border: 1px solid #DCE4EE;
                border-top: 4px solid #13315C;
                border-radius: 8px;
                padding: 0.9rem 1rem;
                box-shadow: 0 1px 4px rgba(15, 23, 42, 0.05);
                margin-bottom: 0.75rem;
            }
            .kpi-label {
                font-size: 0.78rem;
                font-weight: 600;
                text-transform: uppercase;
                letter-spacing: 0.03em;
                color: #475569;
                margin-bottom: 0.25rem;
            }
            .kpi-value {
                font-size: 1.35rem;
                font-weight: 700;
                color: #0B1F3A;
            }
            .kpi-sub {
                font-size: 0.8rem;
                color: #64748B;
                margin-top: 0.2rem;
            }
            .status-pill-ok {
                display: inline-block;
                background: #DCFCE7;
                color: #166534;
                padding: 0.2rem 0.6rem;
                border-radius: 999px;
                font-size: 0.78rem;
                font-weight: 600;
            }
            .status-pill-warn {
                display: inline-block;
                background: #FEF3C7;
                color: #92400E;
                padding: 0.2rem 0.6rem;
                border-radius: 999px;
                font-size: 0.78rem;
                font-weight: 600;
            }
            .status-pill-bad {
                display: inline-block;
                background: #FEE2E2;
                color: #991B1B;
                padding: 0.2rem 0.6rem;
                border-radius: 999px;
                font-size: 0.78rem;
                font-weight: 600;
            }
            .demo-notice {
                background-color: #F4F7FB;
                border-left: 4px solid #1D4E89;
                padding: 0.75rem 1rem;
                border-radius: 4px;
                font-size: 0.86rem;
                color: #1E293B;
                margin-bottom: 1rem;
            }
        </style>
        """,
        unsafe_allow_html=True,
    )


def init_session_state() -> None:
    """Initialize session state with a clean applicant workflow (no pre-loaded demo data)."""
    if "applicant_data" not in st.session_state:
        st.session_state.applicant_data = empty_applicant_profile()
    if "active_page" not in st.session_state:
        st.session_state.active_page = "Applicant Details"
    if "user_role" not in st.session_state:
        st.session_state.user_role = "Prospective Home Loan Applicant"
    if "parsed_payslip" not in st.session_state:
        st.session_state.parsed_payslip = None
    if "payslip_text_input" not in st.session_state:
        st.session_state.payslip_text_input = ""
    if "include_coapplicant" not in st.session_state:
        st.session_state.include_coapplicant = False
    if "has_submitted_assessment" not in st.session_state:
        st.session_state.has_submitted_assessment = False
    if "reference_number" not in st.session_state:
        st.session_state.reference_number = ""


def render_kpi_card(label: str, value: str, subtitle: str = "") -> None:
    """Render a clean banking metric card."""
    sub_html = f"<div class='kpi-sub'>{subtitle}</div>" if subtitle else ""
    st.markdown(
        f"""
        <div class="kpi-card">
            <div class="kpi-label">{label}</div>
            <div class="kpi-value">{value}</div>
            {sub_html}
        </div>
        """,
        unsafe_allow_html=True,
    )


def run_assessment_bundle() -> Dict[str, Any]:
    """Run validation, lender evaluation, subsidy lookup, and co-applicant analysis."""
    applicant = st.session_state.applicant_data
    subsidy_db = load_subsidy_database()
    city_directory = subsidy_db.get("city_directory", [])
    lenders = load_lender_rules()

    validation = validate_applicant_data(applicant, city_directory=city_directory)
    use_coapplicant = bool(
        st.session_state.include_coapplicant and float(applicant.get("coapplicant_income") or 0) > 0
    )

    eligibility = evaluate_all_lenders(applicant, lenders=lenders, use_coapplicant=use_coapplicant)
    subsidies = evaluate_subsidies(applicant)
    coapplicant = analyze_coapplicant_impact(applicant, lenders=lenders)

    return {
        "applicant": applicant,
        "validation": validation,
        "eligibility": eligibility,
        "subsidies": subsidies,
        "coapplicant": coapplicant,
        "lenders": lenders,
        "city_directory": city_directory,
        "use_coapplicant": use_coapplicant,
    }


def render_sidebar() -> None:
    """Render sidebar role selector, navigation menu, and workflow reset."""
    with st.sidebar:
        st.markdown("### Home Loan Assistant")
        st.caption("Tier-2 India Eligibility & Subsidy Engine")

        st.session_state.user_role = st.radio(
            "User Role",
            ["Prospective Home Loan Applicant", "Retail Branch Sales Executive"],
            index=0 if st.session_state.user_role == "Prospective Home Loan Applicant" else 1,
        )

        st.divider()
        selected_page = st.radio(
            "Navigation",
            PAGES,
            index=PAGES.index(st.session_state.active_page),
        )
        st.session_state.active_page = selected_page

        st.divider()
        if st.button("Start New Assessment", width="stretch"):
            st.session_state.applicant_data = empty_applicant_profile()
            st.session_state.parsed_payslip = None
            st.session_state.payslip_text_input = ""
            st.session_state.include_coapplicant = False
            st.session_state.has_submitted_assessment = False
            st.session_state.reference_number = ""
            st.session_state.active_page = "Applicant Details"
            st.rerun()

        st.divider()
        app_data = st.session_state.applicant_data
        if st.session_state.has_submitted_assessment and app_data.get("full_name"):
            st.caption(
                f"**Active Applicant:** {app_data.get('full_name')}  \n"
                f"**Location:** {app_data.get('city', 'N/A')} ({app_data.get('pin_code', 'N/A')})  \n"
                f"**Requested:** {format_inr(float(app_data.get('requested_loan_amount') or 0))}"
            )
        else:
            st.caption("**Status:** Awaiting applicant intake")


def render_banner(title: str, subtitle: str) -> None:
    """Render page header banner."""
    st.markdown(
        f"""
        <div class="bank-banner">
            <h1>{title}</h1>
            <p>{subtitle}</p>
        </div>
        """,
        unsafe_allow_html=True,
    )


def render_home_dashboard(bundle: Dict[str, Any]) -> None:
    """Render Page 1: Home Dashboard with complete Eligibility Scorecard."""
    role = st.session_state.user_role
    is_exec = role == "Retail Branch Sales Executive"

    render_banner(
        "Home Loan Eligibility & Subsidy Scorecard",
        (
            "Branch Executive Triage View — Rapid FOIR, lender fitment, and Tier-2 subsidy readiness."
            if is_exec
            else "First-Time Buyer Dashboard — Clear indicative loan eligibility across lenders and state subsidies."
        ),
    )

    validation = bundle["validation"]
    applicant = bundle["applicant"]
    eligibility = bundle["eligibility"]
    subsidies = bundle["subsidies"]
    coapplicant = bundle["coapplicant"]

    if not st.session_state.has_submitted_assessment:
        st.info(
            "No applicant assessment has been run yet. Upload a payslip PDF, paste payslip text, or enter "
            "applicant details to compute live FOIR, lender eligibility, subsidies, and generate a PDF report."
        )
        if st.button("Enter Applicant Details / Upload Payslip", type="primary"):
            st.session_state.active_page = "Applicant Details"
            st.rerun()
        return

    if not validation.is_valid:
        st.error("Applicant profile has validation errors. Please update **Applicant Details** before relying on calculations.")
        for err in validation.errors:
            st.write(f"- {err}")
        if st.button("Go to Applicant Details", type="primary"):
            st.session_state.active_page = "Applicant Details"
            st.rerun()
        return

    if validation.warnings:
        for warn in validation.warnings:
            st.warning(warn)

    monthly_income = float(applicant["monthly_income"])
    existing_emi = float(applicant.get("existing_emi") or 0)
    co_income = float(applicant.get("coapplicant_income") or 0) if bundle["use_coapplicant"] else 0.0
    co_emi = float(applicant.get("coapplicant_emi") or 0) if bundle["use_coapplicant"] else 0.0
    combined_income = monthly_income + co_income
    combined_emi = existing_emi + co_emi
    current_foir = calculate_foir(combined_emi, combined_income)
    best_lender = eligibility["best_lender"]

    col1, col2, col3, col4 = st.columns(4)
    with col1:
        render_kpi_card(
            "Eligible Monthly Income",
            format_inr(combined_income),
            "Combined with co-applicant" if bundle["use_coapplicant"] else "Primary applicant only",
        )
    with col2:
        render_kpi_card(
            "Current FOIR",
            format_percentage(current_foir),
            f"Existing EMIs: {format_inr(combined_emi)}/mo",
        )
    with col3:
        loan_range = eligibility["eligible_loan_range"]
        range_label = (
            f"{format_inr(loan_range['min'])} – {format_inr(loan_range['max'])}"
            if loan_range["max"] > 0
            else "₹0 (Ineligible)"
        )
        render_kpi_card(
            "Eligible Loan Range",
            range_label,
            f"Best: {best_lender['lender_name']}" if best_lender else "No eligible lender",
        )
    with col4:
        render_kpi_card(
            "Estimated Subsidy",
            format_inr(subsidies["highest_estimated_subsidy"]),
            f"{len(subsidies['applicable_schemes'])} matching scheme(s)",
        )

    if eligibility["fully_eligible_count"] > 0:
        st.success(f"{eligibility['affordability_summary']} (Indicative calculation only — not a guaranteed loan approval.)")
    elif eligibility["partially_eligible_count"] > 0:
        st.warning(f"{eligibility['affordability_summary']} Review **Co-Applicant Analysis** or adjust loan terms.")
    else:
        st.error(eligibility["affordability_summary"])

    # Structured Eligibility Scorecard & Decision Sheet
    st.subheader("Eligibility Decision Sheet & Scorecard")
    s_col1, s_col2 = st.columns(2)

    with s_col1:
        st.markdown("##### 1. Applicant Summary")
        st.table(
            pd.DataFrame(
                [
                    ("Applicant Name", applicant["full_name"]),
                    ("Employment Type", applicant["employment_type"]),
                    ("Primary Net Monthly Income", format_inr(monthly_income)),
                    ("Primary Existing EMIs", format_inr(existing_emi)),
                    ("Requested Loan Amount", format_inr(float(applicant["requested_loan_amount"]))),
                    ("Preferred Tenure", f"{int(applicant['preferred_tenure_years'])} Years"),
                    ("Property City & PIN", f"{applicant['city']} ({subsidies['effective_state']}) - {applicant['pin_code']}"),
                    ("Category / Buyer Tag", f"{applicant.get('applicant_category', 'General')} | First-time: {'Yes' if applicant.get('is_first_time_buyer') else 'No'}"),
                ],
                columns=["Attribute", "Details"],
            )
        )

    with s_col2:
        st.markdown("##### 2. Financial & Final Decision Summary")
        lowest_rate_match = eligibility.get("lowest_rate_eligible_lender")
        loan_range = eligibility["eligible_loan_range"]
        range_text = (
            f"{format_inr(loan_range['min'])} to {format_inr(loan_range['max'])}"
            if loan_range["max"] > 0
            else "₹0 (Not currently eligible)"
        )
        decision_rows = [
            ("Current FOIR", format_percentage(current_foir)),
            ("Max Allowable EMI (Best Lender)", format_inr(best_lender["max_allowable_emi"]) if best_lender else "N/A"),
            ("Requested Loan EMI (Best Lender)", format_inr(best_lender["requested_loan_emi"]) if best_lender else "N/A"),
            ("Eligible Loan Range (Qualifying Lenders)", range_text),
            ("Highest Calculated Eligible Loan", format_inr(eligibility["highest_eligible_loan"])),
            ("Best Capacity Lender", best_lender["lender_name"] if best_lender else "None"),
            (
                "Lowest Rate Qualifying Lender",
                f"{lowest_rate_match['lender_name']} ({lowest_rate_match['interest_rate']:.2f}%)"
                if lowest_rate_match
                else "None for full requested amount",
            ),
            ("Recommended Tenure", f"{best_lender['recommended_tenure_years']} Years" if best_lender else "N/A"),
            ("Potential Subsidy Estimate", format_inr(subsidies["highest_estimated_subsidy"])),
        ]
        st.table(pd.DataFrame(decision_rows, columns=["Metric", "Assessment"]))

    emi_bd = eligibility.get("emi_breakdown")
    if emi_bd:
        st.markdown(f"##### Monthly EMI Breakdown ({emi_bd['lender_name']} — {format_inr(emi_bd['principal'])})")
        bd_cols = st.columns(4)
        bd_cols[0].metric("Proposed Home Loan EMI", format_inr(emi_bd["monthly_emi"]))
        bd_cols[1].metric(
            "Month-1 Principal / Interest",
            f"{format_inr(emi_bd['first_month_principal'])} / {format_inr(emi_bd['first_month_interest'])}",
        )
        bd_cols[2].metric(
            "Total Monthly Obligations",
            format_inr(emi_bd["total_monthly_obligations"]),
            delta=f"Surplus: {format_inr(emi_bd['remaining_monthly_surplus'])}/mo",
        )
        bd_cols[3].metric(
            "Total Interest Over Tenure",
            format_inr(emi_bd["total_interest"]),
            delta=f"Total Repayment: {format_inr(emi_bd['total_payment'])}",
        )

    st.markdown("##### 3. Lender Comparison Snapshot")
    lender_df = pd.DataFrame(
        [
            {
                "Lender": r["lender_name"],
                "Interest Rate": f"{r['interest_rate']:.2f}%",
                "Max Eligible Loan": format_inr(r["max_eligible_loan"]),
                "Requested Loan EMI": format_inr(r["requested_loan_emi"]),
                "Projected FOIR (Req.)": format_percentage(r["projected_foir_requested_pct"]),
                "FOIR Compliant": "Yes" if r["foir_compliant_for_requested"] else "No",
                "Status": r["status"],
            }
            for r in eligibility["results"]
        ]
    )
    st.dataframe(lender_df, width="stretch", hide_index=True)

    c_sub, c_next = st.columns(2)
    with c_sub:
        st.markdown("##### 4. Subsidy Assessment Snapshot")
        if subsidies["applicable_schemes"]:
            for scheme in subsidies["applicable_schemes"]:
                st.info(
                    f"**{scheme['scheme_name']}** — Est. up to **{format_inr(scheme['max_subsidy_amount'])}** "
                    f"({scheme['state']})"
                )
        else:
            st.warning("No configured housing subsidy schemes matched this profile.")

        if subsidies["all_missing_information"]:
            st.caption("**Missing / Unconfirmed Subsidy Details:** " + "; ".join(subsidies["all_missing_information"]))

    with c_next:
        st.markdown("##### 5. Recommended Next Steps")
        for step in eligibility["recommended_next_steps"]:
            st.write(f"- {step}")
        if coapplicant["needs_coapplicant_recommendation"]:
            st.write(
                f"- **Co-Applicant Tip:** Potential best capacity rises from "
                f"{format_inr(coapplicant['best_before_loan'])} to {format_inr(coapplicant['best_after_loan'])} "
                f"when co-applicant income is combined (subject to lender policy)."
            )
            if coapplicant.get("suggested_combinations"):
                st.caption("**Suggested Co-Applicant Income Combinations (to qualify for requested loan):**")
                combo_df = pd.DataFrame(
                    [
                        {
                            "Co-App Existing EMI": format_inr(c["coapplicant_existing_emi"]),
                            "Suggested Co-App Income": format_inr(c["suggested_coapplicant_income"]),
                            "Resulting Max Loan": format_inr(c["resulting_max_loan"]),
                        }
                        for c in coapplicant["suggested_combinations"]
                    ]
                )
                st.dataframe(combo_df, width="stretch", hide_index=True)


def render_applicant_details(bundle: Dict[str, Any]) -> None:
    """Render Page 2: Applicant Details form + PDF/Text Payslip Parser."""
    render_banner(
        "Applicant Details & Document Extraction",
        "Upload an applicant payslip PDF, paste payslip text, or enter details directly. Extracted fields require confirmation before assessment.",
    )

    st.markdown("### 1. Payslip PDF Upload or Text Extraction (Optional)")
    st.caption("Uploaded PDFs are processed strictly in memory and are never stored on disk.")

    uploaded_pdf = st.file_uploader("Upload Payslip PDF", type=["pdf"])
    if uploaded_pdf is not None and st.button("Extract from Uploaded PDF"):
        with st.spinner("Extracting text from PDF in memory..."):
            try:
                raw_bytes = uploaded_pdf.getvalue()
                extracted_text = extract_text_from_pdf_bytes(raw_bytes)
                st.session_state.payslip_text_input = extracted_text
                st.session_state.parsed_payslip = parse_payslip_text(extracted_text)
                st.success("PDF text extracted. Please review and confirm detected fields below.")
            except Exception as exc:
                st.error(f"PDF extraction failed: {exc}")

    pasted_text = st.text_area(
        "Or paste payslip / income summary text",
        value=st.session_state.payslip_text_input,
        height=140,
        placeholder="Paste payslip text here (e.g., Employee Name, Net Salary Payable, Existing EMI, Requested Home Loan Amount, City, PIN Code)...",
    )
    if st.button("Extract Fields from Pasted Text"):
        st.session_state.payslip_text_input = pasted_text
        st.session_state.parsed_payslip = parse_payslip_text(pasted_text)

    parsed = st.session_state.parsed_payslip
    if parsed is not None:
        st.markdown("#### Extracted Payslip Review (Confirmation Required)")
        if parsed["ambiguities"]:
            for amb in parsed["ambiguities"]:
                st.warning(f"Ambiguity detected: {amb}")
        if parsed["missing_fields"]:
            st.info(
                "Missing from payslip text (not silently assumed): "
                + ", ".join(parsed["missing_fields"])
            )

        c1, c2, c3 = st.columns(3)
        confirmed_net = c1.number_input(
            "Confirm Monthly Net Salary (INR)",
            min_value=0,
            step=1000,
            value=int(parsed["monthly_net_salary"] or st.session_state.applicant_data.get("monthly_income") or 0),
        )
        confirmed_emi = c2.number_input(
            "Confirm Existing EMIs (INR)",
            min_value=0,
            step=500,
            value=int(
                parsed["existing_emi"]
                if parsed["existing_emi"] is not None
                else (st.session_state.applicant_data.get("existing_emi") or 0)
            ),
        )
        confirmed_loan = c3.number_input(
            "Confirm Requested Loan (INR)",
            min_value=0,
            step=50000,
            value=int(parsed["requested_loan_amount"] or st.session_state.applicant_data.get("requested_loan_amount") or 0),
        )
        c4, c5 = st.columns(2)
        confirmed_city = c4.text_input(
            "Confirm Target City (if detected)",
            value=str(parsed.get("city") or st.session_state.applicant_data.get("city") or ""),
        )
        confirmed_pin = c5.text_input(
            "Confirm Property PIN Code (if detected)",
            value=str(parsed.get("pin_code") or st.session_state.applicant_data.get("pin_code") or ""),
            max_chars=6,
        )

        if st.button("Apply Confirmed Extracted Values to Applicant Form", type="primary"):
            updated = dict(st.session_state.applicant_data)
            if parsed.get("applicant_name"):
                updated["full_name"] = parsed["applicant_name"]
            if confirmed_net > 0:
                updated["monthly_income"] = float(confirmed_net)
            updated["existing_emi"] = float(confirmed_emi)
            if confirmed_loan > 0:
                updated["requested_loan_amount"] = float(confirmed_loan)
            if confirmed_city.strip():
                updated["city"] = confirmed_city.strip()
            if confirmed_pin.strip():
                updated["pin_code"] = confirmed_pin.strip()
            if parsed.get("employment_type"):
                updated["employment_type"] = parsed["employment_type"]
            if parsed.get("preferred_tenure_years"):
                updated["preferred_tenure_years"] = int(parsed["preferred_tenure_years"])
            st.session_state.applicant_data = updated
            st.session_state.parsed_payslip = None
            st.success("Confirmed values applied to the applicant form below.")
            st.rerun()

    st.divider()
    st.markdown("### 2. Applicant Profile Form")
    current = st.session_state.applicant_data
    city_dir = bundle["city_directory"]
    known_cities = [entry["city"] for entry in city_dir]
    city_options = ["Other (Enter manually)"] + known_cities

    current_city = str(current.get("city") or "").strip()
    if current_city in known_cities:
        default_city_idx = city_options.index(current_city)
    else:
        default_city_idx = 0

    with st.form("applicant_profile_form"):
        f_col1, f_col2 = st.columns(2)
        with f_col1:
            full_name = st.text_input("Applicant Full Name *", value=str(current.get("full_name", "")))
            monthly_income = st.number_input(
                "Monthly Net Income (INR) *",
                min_value=0,
                step=1000,
                value=int(current.get("monthly_income") or 0),
            )
            existing_emi = st.number_input(
                "Existing Monthly Loan EMI Obligations (INR) *",
                min_value=0,
                step=500,
                value=int(current.get("existing_emi") or 0),
            )
            requested_loan = st.number_input(
                "Requested Home Loan Amount (INR) *",
                min_value=0,
                step=50000,
                value=int(current.get("requested_loan_amount") or 0),
            )
            employment_type = st.selectbox(
                "Employment Type *",
                sorted(VALID_EMPLOYMENT_TYPES),
                index=0 if current.get("employment_type", "Salaried") == "Salaried" else 1,
            )
            preferred_tenure = st.slider(
                "Preferred Loan Tenure (Years) *",
                min_value=1,
                max_value=35,
                value=int(current.get("preferred_tenure_years") or 20),
            )

        with f_col2:
            chosen_city_option = st.selectbox("Target Property City (Tier-2 India) *", city_options, index=default_city_idx)
            custom_city = st.text_input(
                "If 'Other', enter Target City Name",
                value="" if current_city in known_cities else current_city,
            )
            pin_code = st.text_input("Property PIN Code (6 digits) *", value=str(current.get("pin_code", "")), max_chars=6)

            inferred_state = infer_state_from_location(
                custom_city if chosen_city_option == "Other (Enter manually)" else chosen_city_option,
                pin_code,
                city_dir,
            )
            state_input = st.text_input(
                "Target State (auto-detected for listed cities, editable)",
                value=str(current.get("state") or inferred_state or ""),
            )

            categories_sorted = ["General", "EWS", "LIG", "MIG-I", "MIG-II", "Woman Applicant", "SC/ST", "OBC"]
            curr_cat = current.get("applicant_category", "General")
            cat_idx = categories_sorted.index(curr_cat) if curr_cat in categories_sorted else 0
            applicant_category = st.selectbox("Applicant Category (for Subsidy Matching)", categories_sorted, index=cat_idx)

            chk1, chk2 = st.columns(2)
            is_first_time = chk1.checkbox("First-Time Home Buyer", value=bool(current.get("is_first_time_buyer", True)))
            is_woman = chk2.checkbox("Woman Applicant / Co-Owner", value=bool(current.get("is_woman_applicant", False)))

        st.markdown("##### Optional Co-Applicant & Property Details")
        o1, o2, o3, o4 = st.columns(4)
        co_income = o1.number_input(
            "Co-Applicant Monthly Income (INR)",
            min_value=0,
            step=1000,
            value=int(current.get("coapplicant_income") or 0),
        )
        co_emi = o2.number_input(
            "Co-Applicant Existing EMIs (INR)",
            min_value=0,
            step=500,
            value=int(current.get("coapplicant_emi") or 0),
        )
        property_value = o3.number_input(
            "Est. Property Value (INR, optional)",
            min_value=0,
            step=100000,
            value=int(current.get("property_value") or 0),
        )
        carpet_area = o4.number_input(
            "Carpet Area (sq. m., optional)",
            min_value=0,
            step=5,
            value=int(current.get("carpet_area_sqm") or 0),
        )

        use_coapp_toggle = st.checkbox(
            "Include Co-Applicant income & EMIs in lender evaluation (where permitted by lender)",
            value=bool(st.session_state.include_coapplicant),
        )

        submitted = st.form_submit_button("Validate & Run Eligibility Assessment", type="primary", width="stretch")

    if submitted:
        with st.spinner("Validating inputs and running eligibility & subsidy engines..."):
            resolved_city = custom_city.strip() if chosen_city_option == "Other (Enter manually)" else chosen_city_option
            resolved_state = state_input.strip() or (infer_state_from_location(resolved_city, pin_code, city_dir) or "")
            new_applicant = {
                "full_name": full_name.strip(),
                "monthly_income": float(monthly_income),
                "existing_emi": float(existing_emi),
                "city": resolved_city,
                "state": resolved_state,
                "pin_code": pin_code.strip(),
                "requested_loan_amount": float(requested_loan),
                "employment_type": employment_type,
                "applicant_category": applicant_category,
                "is_first_time_buyer": is_first_time,
                "is_woman_applicant": is_woman,
                "preferred_tenure_years": int(preferred_tenure),
                "coapplicant_income": float(co_income),
                "coapplicant_emi": float(co_emi),
                "property_value": float(property_value) if property_value > 0 else None,
                "carpet_area_sqm": float(carpet_area) if carpet_area > 0 else None,
            }
            val_res = validate_applicant_data(new_applicant, city_directory=city_dir)
            st.session_state.applicant_data = new_applicant
            st.session_state.include_coapplicant = use_coapp_toggle
            st.session_state.reference_number = generate_reference_number(new_applicant["full_name"])

            if not val_res.is_valid:
                st.session_state.has_submitted_assessment = False
                st.error("Please fix the following validation errors:")
                for err in val_res.errors:
                    st.write(f"- {err}")
            else:
                st.session_state.has_submitted_assessment = True
                st.session_state.active_page = "Home Dashboard"
                st.rerun()


def render_loan_calculator(bundle: Dict[str, Any]) -> None:
    """Render Page 3: Detailed FOIR & Reducing-Balance EMI Calculator."""
    render_banner(
        "Loan Eligibility & FOIR Calculator",
        "Inspect reducing-balance EMI math, FOIR limits, maximum allowable EMI, and tenure sensitivity.",
    )

    if not st.session_state.has_submitted_assessment or not bundle["validation"].is_valid:
        st.info("Please enter and submit valid applicant details on **Applicant Details** first.")
        return

    results = bundle["eligibility"]["results"]
    lender_names = [r["lender_name"] for r in results]
    selected_name = st.selectbox("Select a demonstration lender to inspect calculation breakdown", lender_names)
    selected = next(r for r in results if r["lender_name"] == selected_name)

    c1, c2, c3, c4 = st.columns(4)
    with c1:
        render_kpi_card("Eligible Income Used", format_inr(selected["eligible_income_used"]), f"Max FOIR: {selected['max_foir']:.0f}%")
    with c2:
        render_kpi_card("Max Allowable EMI", format_inr(selected["max_allowable_emi"]), f"Existing EMI: {format_inr(selected['existing_emi_used'])}")
    with c3:
        render_kpi_card("Max Eligible Loan", format_inr(selected["max_eligible_loan"]), f"Cap: {format_inr(selected['max_lender_cap'])}")
    with c4:
        render_kpi_card("Requested Loan EMI", format_inr(selected["requested_loan_emi"]), f"@ {selected['interest_rate']:.2f}% for {selected['recommended_tenure_years']} yrs")

    if selected["max_allowable_emi"] <= 0:
        st.error(
            f"Applicant does not currently meet the EMI eligibility requirement for {selected['lender_name']}: "
            f"available monthly EMI capacity is {format_inr(selected['max_allowable_emi'])}."
        )
    elif selected["within_requested_eligibility"]:
        st.success(
            f"Requested loan of {format_inr(selected['requested_loan_amount'])} is within calculated eligibility "
            f"({format_inr(selected['max_eligible_loan'])})."
        )
    else:
        st.warning(
            f"Requested loan exceeds calculated eligibility by **{format_inr(selected['shortfall_amount'])}**."
        )

    st.markdown("#### Calculation Audit Trail")
    for reason in selected["reasons"]:
        st.write(f"- {reason}")

    st.markdown("#### Monthly EMI Breakdown (Selected Lender)")
    req_bd = calculate_loan_cost_breakdown(
        selected["requested_loan_amount"],
        selected["interest_rate"],
        selected["recommended_tenure_years"],
    )
    elig_bd = calculate_loan_cost_breakdown(
        selected["max_eligible_loan"],
        selected["interest_rate"],
        selected["recommended_tenure_years"],
    )
    st.dataframe(
        pd.DataFrame(
            [
                {
                    "Scenario": f"Requested Loan ({format_inr(selected['requested_loan_amount'])})",
                    "Monthly EMI": format_inr(req_bd["monthly_emi"]),
                    "Month-1 Principal": format_inr(req_bd["first_month_principal"]),
                    "Month-1 Interest": format_inr(req_bd["first_month_interest"]),
                    "Existing EMIs": format_inr(selected["existing_emi_used"]),
                    "Total Obligations": format_inr(selected["existing_emi_used"] + req_bd["monthly_emi"]),
                    "Total Interest": format_inr(req_bd["total_interest"]),
                    "Total Repayment": format_inr(req_bd["total_payment"]),
                },
                {
                    "Scenario": f"Max Eligible Loan ({format_inr(selected['max_eligible_loan'])})",
                    "Monthly EMI": format_inr(elig_bd["monthly_emi"]),
                    "Month-1 Principal": format_inr(elig_bd["first_month_principal"]),
                    "Month-1 Interest": format_inr(elig_bd["first_month_interest"]),
                    "Existing EMIs": format_inr(selected["existing_emi_used"]),
                    "Total Obligations": format_inr(selected["existing_emi_used"] + elig_bd["monthly_emi"]),
                    "Total Interest": format_inr(elig_bd["total_interest"]),
                    "Total Repayment": format_inr(elig_bd["total_payment"]),
                },
            ]
        ),
        width="stretch",
        hide_index=True,
    )

    with st.expander("View Mathematical Formulas Used"):
        st.markdown(
            """
            - **FOIR (%)** = `(Total Monthly EMI Obligations / Eligible Monthly Net Income) × 100`
            - **Maximum Allowable EMI** = `(Eligible Monthly Income × Lender Max FOIR) - Existing Monthly EMIs`
            - **Reducing-Balance EMI** = `P × r × (1 + r)^n / ((1 + r)^n - 1)` where `r = Annual Rate / (12 × 100)` and `n = Tenure Years × 12`
            - **Inverse Max Loan Principal (P)** = `Available EMI × ((1 + r)^n - 1) / (r × (1 + r)^n)`, capped by lender maximum loan limit.
            """
        )

    st.markdown("#### Tenure Sensitivity Analysis (Selected Lender)")
    tenure_points = [t for t in [5, 10, 15, 20, 25, 30] if selected["min_tenure_years"] <= t <= selected["max_tenure_years"]]
    if selected["recommended_tenure_years"] not in tenure_points:
        tenure_points.append(selected["recommended_tenure_years"])
        tenure_points.sort()

    sensitivity_rows = []
    for t in tenure_points:
        if selected["eligible_for_lender"] and selected["max_allowable_emi"] > 0:
            raw_p = calculate_max_principal(selected["max_allowable_emi"], selected["interest_rate"], t)
            max_p = min(raw_p, selected["max_lender_cap"])
        else:
            max_p = 0.0
        req_emi = calculate_emi(selected["requested_loan_amount"], selected["interest_rate"], t)
        sensitivity_rows.append(
            {
                "Tenure (Years)": t,
                "Max Eligible Loan": format_inr(max_p),
                "Requested Loan EMI": format_inr(req_emi),
                "Fits Requested Loan?": "Yes" if max_p >= selected["requested_loan_amount"] else "No",
            }
        )
    st.dataframe(pd.DataFrame(sensitivity_rows), width="stretch", hide_index=True)


def render_lender_comparison(bundle: Dict[str, Any]) -> None:
    """Render Page 4: Lender Comparison Table & Interactive Charts."""
    render_banner(
        "Lender Comparison & Policy Fitment",
        "Compare maximum eligible loan amounts, interest rates, FOIR compliance, and lender-specific conditions.",
    )

    if not st.session_state.has_submitted_assessment or not bundle["validation"].is_valid:
        st.info("Please enter and submit valid applicant details on **Applicant Details** first.")
        return

    applicant = bundle["applicant"]
    has_co = float(applicant.get("coapplicant_income") or 0) > 0
    if has_co:
        toggle = st.checkbox(
            "Combine Co-Applicant Income (for lenders that allow it)",
            value=st.session_state.include_coapplicant,
        )
        if toggle != st.session_state.include_coapplicant:
            st.session_state.include_coapplicant = toggle
            st.rerun()

    results = bundle["eligibility"]["results"]
    table_rows = []
    for r in results:
        table_rows.append(
            {
                "Lender": r["lender_name"],
                "Interest Rate": f"{r['interest_rate']:.2f}%",
                "Max FOIR": f"{r['max_foir']:.0f}%",
                "Max Eligible Loan": format_inr(r["max_eligible_loan"]),
                "Requested Loan": format_inr(r["requested_loan_amount"]),
                "Shortfall": format_inr(r["shortfall_amount"]) if r["shortfall_amount"] > 0 else "₹0",
                "EMI (Requested)": format_inr(r["requested_loan_emi"]),
                "EMI (Max Eligible)": format_inr(r["max_eligible_loan_emi"]),
                "Rec. Tenure": f"{r['recommended_tenure_years']} yrs",
                "Proj. FOIR (Req.)": format_percentage(r["projected_foir_requested_pct"]),
                "Status": r["status"],
            }
        )
    st.dataframe(pd.DataFrame(table_rows), width="stretch", hide_index=True)

    # Charts
    ch1, ch2 = st.columns(2)
    short_names = [r["lender_name"].split(" - ")[0] for r in results]

    with ch1:
        fig_loan = go.Figure(
            data=[
                go.Bar(
                    name="Max Eligible Loan",
                    x=short_names,
                    y=[r["max_eligible_loan"] for r in results],
                    marker_color="#13315C",
                ),
                go.Bar(
                    name="Requested Loan",
                    x=short_names,
                    y=[r["requested_loan_amount"] for r in results],
                    marker_color="#94A3B8",
                ),
            ]
        )
        fig_loan.update_layout(
            title="Maximum Eligible vs. Requested Loan (INR)",
            barmode="group",
            height=360,
            margin=dict(l=20, r=20, t=45, b=20),
            legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1),
        )
        st.plotly_chart(fig_loan, width="stretch")

    with ch2:
        fig_emi = go.Figure(
            data=[
                go.Bar(
                    name="Monthly EMI (Requested Loan)",
                    x=short_names,
                    y=[r["requested_loan_emi"] for r in results],
                    marker_color="#1D4E89",
                ),
                go.Bar(
                    name="Max Allowable EMI",
                    x=short_names,
                    y=[max(0.0, r["max_allowable_emi"]) for r in results],
                    marker_color="#2E8B57",
                ),
            ]
        )
        fig_emi.update_layout(
            title="Monthly EMI vs. Maximum Allowable EMI (INR)",
            barmode="group",
            height=360,
            margin=dict(l=20, r=20, t=45, b=20),
            legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1),
        )
        st.plotly_chart(fig_emi, width="stretch")

    st.markdown("#### Detailed Lender Explanations & Policy Conditions")
    for r in results:
        badge = (
            "status-pill-ok"
            if r["within_requested_eligibility"]
            else ("status-pill-warn" if r["eligible_for_lender"] else "status-pill-bad")
        )
        with st.expander(f"{r['lender_name']} — {r['status']} (Max: {format_inr(r['max_eligible_loan'])})"):
            st.markdown(f"<span class='{badge}'>{r['status']}</span>", unsafe_allow_html=True)
            st.write(f"**Co-Applicant Income Allowed:** {'Yes' if r['allows_coapplicant'] else 'No (Primary only)'}")
            st.write(f"**Supported Employment:** {', '.join(r['supported_employment'])}")
            st.write("**Evaluation Reasons:**")
            for reason in r["reasons"]:
                st.write(f"- {reason}")
            if r["other_conditions"]:
                st.write("**Lender Policy Conditions:**")
                for cond in r["other_conditions"]:
                    st.write(f"- {cond}")


def render_subsidy_finder(bundle: Dict[str, Any]) -> None:
    """Render Page 5: Separate State Housing Subsidy Finder."""
    render_banner(
        "State & Central Housing Subsidy Finder",
        "Check Tier-2 city, PIN code, household income, and buyer category against configured housing subsidy rules.",
    )

    if not st.session_state.has_submitted_assessment or not bundle["validation"].is_valid:
        st.info("Please enter and submit valid applicant details on **Applicant Details** first.")
        return

    st.info(
        "Subsidy estimates require final verification through the official state or central housing portal."
    )

    subsidies = bundle["subsidies"]
    applicant = bundle["applicant"]

    if subsidies.get("location_error"):
        st.error(subsidies["location_error"])
        return

    c1, c2, c3 = st.columns(3)
    with c1:
        render_kpi_card("Resolved State", subsidies["effective_state"], f"City: {applicant['city']} | PIN: {applicant['pin_code']}")
    with c2:
        render_kpi_card("Potentially Applicable", str(len(subsidies["applicable_schemes"])), "Schemes matching profile")
    with c3:
        render_kpi_card("Highest Est. Subsidy", format_inr(subsidies["highest_estimated_subsidy"]), "Subject to portal verification")

    st.markdown("### Potentially Applicable Housing Schemes")
    if subsidies["applicable_schemes"]:
        for scheme in subsidies["applicable_schemes"]:
            with st.container(border=True):
                h_col, amt_col = st.columns([3, 1])
                h_col.markdown(f"#### {scheme['scheme_name']}")
                h_col.caption(f"State: {scheme['state']}  |  Validity: {scheme['validity']}  |  {scheme['income_description']}")
                amt_col.metric("Est. Max Subsidy", format_inr(scheme["max_subsidy_amount"]))

                st.write("**Matched Eligibility Conditions:**")
                for cond in scheme["met_conditions"]:
                    st.write(f"- {cond}")

                if scheme["missing_information"]:
                    st.warning("**Missing Information to Confirm:** " + "; ".join(scheme["missing_information"]))

                if scheme["property_notes"]:
                    st.caption(f"Property Requirement Note: {scheme['property_notes']}")

                with st.expander("Required Documents Checklist"):
                    for doc in scheme["required_documents"]:
                        st.write(f"- {doc}")
    else:
        st.info("No configured housing subsidies matched the current city, PIN code, income, and category combination.")

    st.markdown("### Non-Applicable Schemes & Reasons")
    for scheme in subsidies["not_applicable_schemes"]:
        with st.expander(f"{scheme['scheme_name']} ({scheme['state']}) — Not Applicable"):
            for reason in scheme["rejection_reasons"]:
                st.write(f"- {reason}")


def render_coapplicant_analysis(bundle: Dict[str, Any]) -> None:
    """Render Page 6: Co-Applicant Simulation & Capacity Comparison."""
    render_banner(
        "Co-Applicant Eligibility Analysis",
        "Evaluate how adding an earning co-applicant impacts FOIR and borrowing capacity across lenders that permit combined income.",
    )

    if not st.session_state.has_submitted_assessment or not bundle["validation"].is_valid:
        st.info("Please enter and submit valid applicant details on **Applicant Details** first.")
        return

    applicant = dict(bundle["applicant"])

    st.markdown("#### Interactive Co-Applicant Simulator")
    s1, s2, s3 = st.columns([2, 2, 1])
    sim_income = s1.number_input(
        "Co-Applicant Monthly Net Income (INR)",
        min_value=0,
        step=2500,
        value=int(applicant.get("coapplicant_income") or 30000),
    )
    sim_emi = s2.number_input(
        "Co-Applicant Existing Monthly EMIs (INR)",
        min_value=0,
        step=1000,
        value=int(applicant.get("coapplicant_emi") or 0),
    )
    if s3.button("Save to Profile", width="stretch"):
        st.session_state.applicant_data["coapplicant_income"] = float(sim_income)
        st.session_state.applicant_data["coapplicant_emi"] = float(sim_emi)
        st.session_state.include_coapplicant = sim_income > 0
        st.success("Co-applicant values saved to active applicant profile.")

    sim_applicant = dict(applicant)
    sim_applicant["coapplicant_income"] = float(sim_income)
    sim_applicant["coapplicant_emi"] = float(sim_emi)
    analysis = analyze_coapplicant_impact(sim_applicant, lenders=bundle["lenders"])

    st.info(analysis["coapplicant_requirement_notice"])

    k1, k2, k3 = st.columns(3)
    with k1:
        render_kpi_card("Best Loan (Primary Only)", format_inr(analysis["best_before_loan"]))
    with k2:
        render_kpi_card("Best Loan (With Co-Applicant)", format_inr(analysis["best_after_loan"]))
    with k3:
        render_kpi_card("Additional Loan Capacity", format_inr(analysis["max_additional_capacity"]))

    if analysis.get("suggested_combinations"):
        st.markdown("#### Suggested Co-Applicant Income Combinations (When Primary Falls Short)")
        st.dataframe(
            pd.DataFrame(
                [
                    {
                        "Co-Applicant Existing EMI": format_inr(c["coapplicant_existing_emi"]),
                        "Min. Suggested Co-Applicant Income": format_inr(c["suggested_coapplicant_income"]),
                        "Qualifying Lender Example": c["qualifying_lender_example"],
                        "Qualifying Lenders": c["qualifying_lender_count"],
                        "Resulting Highest Eligible Loan": format_inr(c["resulting_max_loan"]),
                    }
                    for c in analysis["suggested_combinations"]
                ]
            ),
            width="stretch",
            hide_index=True,
        )

    comp_rows = []
    for row in analysis["comparisons"]:
        min_inc = row["recommended_min_coapplicant_income"]
        comp_rows.append(
            {
                "Lender": row["lender_name"],
                "Allows Co-Applicant?": "Yes" if row["allows_coapplicant"] else "No",
                "Before (Max Loan)": format_inr(row["before_max_loan"]),
                "After (Max Loan)": format_inr(row["after_max_loan"]),
                "Additional Capacity": format_inr(row["additional_capacity"]),
                "FOIR Before -> After": f"{row['before_foir_pct']:.1f}% -> {row['after_foir_pct']:.1f}%",
                "Status After": row["after_status"],
                "Min. Co-App Income for Req. Loan": format_inr(min_inc) if min_inc is not None else "N/A",
            }
        )
    st.dataframe(pd.DataFrame(comp_rows), width="stretch", hide_index=True)

    short_names = [r["lender_name"].split(" - ")[0] for r in analysis["comparisons"]]
    fig = go.Figure(
        data=[
            go.Bar(name="Before Co-Applicant", x=short_names, y=[r["before_max_loan"] for r in analysis["comparisons"]], marker_color="#94A3B8"),
            go.Bar(name="After Co-Applicant", x=short_names, y=[r["after_max_loan"] for r in analysis["comparisons"]], marker_color="#13315C"),
        ]
    )
    fig.update_layout(
        title="Eligible Loan Capacity: Primary vs. With Co-Applicant (INR)",
        barmode="group",
        height=370,
        margin=dict(l=20, r=20, t=45, b=20),
    )
    st.plotly_chart(fig, width="stretch")


def render_reports_page(bundle: Dict[str, Any]) -> None:
    """Render Page 7: Downloadable PDF Readiness Certificate."""
    render_banner(
        "Downloadable Eligibility & Readiness Report",
        "Generate a branded PDF summary with applicant scorecard, FOIR math, lender comparison, and subsidy notes.",
    )

    if not st.session_state.has_submitted_assessment or not bundle["validation"].is_valid:
        st.info("Please enter and submit valid applicant details on **Applicant Details** before generating a PDF report.")
        return

    ref_no = st.session_state.reference_number
    st.markdown(f"**Application Reference Number:** `{ref_no}`")
    st.markdown(f"**Prepared For Role:** {st.session_state.user_role}")

    with st.spinner("Preparing PDF readiness certificate..."):
        pdf_bytes = generate_readiness_pdf(
            applicant=bundle["applicant"],
            eligibility_summary=bundle["eligibility"],
            subsidy_summary=bundle["subsidies"],
            coapplicant_summary=bundle["coapplicant"],
            user_role=st.session_state.user_role,
            reference_number=ref_no,
        )

    st.download_button(
        label="Download PDF Readiness Report",
        data=pdf_bytes,
        file_name=f"{ref_no}_Home_Loan_Readiness_Report.pdf",
        mime="application/pdf",
        type="primary",
        width="stretch",
    )

    st.markdown("#### Report Contents Preview")
    p1, p2 = st.columns(2)
    with p1:
        st.write("- Application Reference Number & Timestamp")
        st.write("- Applicant Summary & Property PIN Location")
        st.write("- Individual / Combined FOIR Assessment")
        st.write("- Lender Comparison Table & Recommended Tenure")
    with p2:
        st.write("- State Housing Subsidy Matches")
        st.write("- Missing Information & Required Document Checklist")
        st.write("- Co-Applicant Impact Assessment (where applicable)")
        st.write("- Recommended Next Steps & Regulatory Disclaimer")

    st.caption(
        "Disclaimer included in PDF: Calculated eligibility is indicative only and does not constitute a loan approval, "
        "financial advice, or confirmation of government subsidy eligibility."
    )


def render_policy_rules_manager() -> None:
    """Render Page 8: Live JSON Policy & Subsidy Rules Editor."""
    render_banner(
        "Policy & Rules Manager",
        "Manage live lender underwriting rules and state housing subsidy schemes stored in JSON without changing code.",
    )

    tab_lenders, tab_subsidies = st.tabs(["Lender Underwriting Rules", "State Housing Subsidies"])

    with tab_lenders:
        lenders = load_lender_rules()
        lender_names = [l["name"] for l in lenders]
        selected_lender_name = st.selectbox("Select lender to edit", lender_names)
        idx = lender_names.index(selected_lender_name)
        selected = lenders[idx]

        with st.form("edit_lender_form"):
            e1, e2, e3 = st.columns(3)
            new_name = e1.text_input("Lender Name", value=selected["name"])
            new_rate = e2.number_input("Interest Rate (% p.a.)", min_value=1.0, max_value=25.0, step=0.05, value=float(selected["interest_rate"]))
            new_foir = e3.number_input("Max FOIR (%)", min_value=10.0, max_value=90.0, step=1.0, value=float(selected["max_foir"]))

            e4, e5, e6 = st.columns(3)
            new_min_inc = e4.number_input("Min Monthly Income (INR)", min_value=0, step=1000, value=int(selected["min_income"]))
            new_max_loan = e5.number_input("Max Loan Amount (INR)", min_value=100000, step=100000, value=int(selected["max_loan_amount"]))
            new_coapp = e6.checkbox("Allows Co-Applicant Income", value=bool(selected.get("allows_coapplicant", False)))

            e7, e8, e9 = st.columns(3)
            new_min_t = e7.number_input("Min Tenure (Years)", min_value=1, max_value=30, value=int(selected["min_tenure_years"]))
            new_max_t = e8.number_input("Max Tenure (Years)", min_value=1, max_value=35, value=int(selected["max_tenure_years"]))
            new_emp = e9.multiselect("Supported Employment Types", ["Salaried", "Self-employed"], default=list(selected.get("employment_types", ["Salaried"])))

            if st.form_submit_button("Save Lender Rule Changes", type="primary"):
                if not new_emp:
                    st.error("Select at least one supported employment type.")
                elif new_min_t > new_max_t:
                    st.error("Min tenure cannot exceed max tenure.")
                else:
                    lenders[idx] = {
                        **selected,
                        "name": new_name.strip() or selected["name"],
                        "interest_rate": float(new_rate),
                        "max_foir": float(new_foir),
                        "min_income": int(new_min_inc),
                        "max_loan_amount": int(new_max_loan),
                        "min_tenure_years": int(new_min_t),
                        "max_tenure_years": int(new_max_t),
                        "allows_coapplicant": bool(new_coapp),
                        "employment_types": new_emp,
                    }
                    save_lender_rules(lenders)
                    st.success(f"Updated '{lenders[idx]['name']}' in data/lender_rules.json.")
                    st.rerun()

        with st.expander("Add a New Lender"):
            with st.form("add_lender_form"):
                a1, a2, a3 = st.columns(3)
                add_name = a1.text_input("New Lender Name")
                add_rate = a2.number_input("Interest Rate (%)", min_value=1.0, max_value=25.0, value=8.6, step=0.05)
                add_foir = a3.number_input("Max FOIR (%)", min_value=10.0, max_value=90.0, value=55.0, step=1.0)
                a4, a5, a6 = st.columns(3)
                add_min_inc = a4.number_input("Min Income (INR)", min_value=0, value=25000, step=1000)
                add_max_loan = a5.number_input("Max Loan Cap (INR)", min_value=100000, value=5000000, step=100000)
                add_coapp = a6.checkbox("Allow Co-Applicant", value=True)
                add_emp = st.multiselect("Employment Types", ["Salaried", "Self-employed"], default=["Salaried", "Self-employed"])

                if st.form_submit_button("Add Lender to JSON"):
                    if not add_name.strip():
                        st.error("Enter a lender name.")
                    elif not add_emp:
                        st.error("Select at least one employment type.")
                    else:
                        new_id = f"LENDER_{len(lenders) + 1}"
                        lenders.append(
                            {
                                "id": new_id,
                                "name": add_name.strip(),
                                "max_foir": float(add_foir),
                                "min_income": int(add_min_inc),
                                "interest_rate": float(add_rate),
                                "min_tenure_years": 5,
                                "max_tenure_years": 30,
                                "max_loan_amount": int(add_max_loan),
                                "employment_types": add_emp,
                                "allows_coapplicant": bool(add_coapp),
                                "processing_fee_pct": 0.5,
                                "other_conditions": ["Added via Policy & Rules Manager"],
                            }
                        )
                        save_lender_rules(lenders)
                        st.success(f"Added '{add_name.strip()}' to data/lender_rules.json.")
                        st.rerun()

    with tab_subsidies:
        sub_db = load_subsidy_database()
        schemes = sub_db.get("subsidies", [])
        scheme_names = [s["scheme_name"] for s in schemes]
        selected_scheme_name = st.selectbox("Select subsidy scheme to edit", scheme_names)
        s_idx = scheme_names.index(selected_scheme_name)
        sel_scheme = schemes[s_idx]

        with st.form("edit_subsidy_form"):
            sc1, sc2, sc3 = st.columns(3)
            s_name = sc1.text_input("Scheme Name", value=sel_scheme["scheme_name"])
            s_state = sc2.text_input("State", value=sel_scheme["state"])
            s_max_amt = sc3.number_input("Max Subsidy Amount (INR)", min_value=0, step=10000, value=int(sel_scheme["max_subsidy_amount"]))

            sc4, sc5, sc6 = st.columns(3)
            s_min_inc = sc4.number_input("Min Monthly Income (INR)", min_value=0, step=1000, value=int(sel_scheme["income_limits"].get("min_monthly_income", 0)))
            s_max_inc = sc5.number_input("Max Monthly Income (INR)", min_value=1000, step=5000, value=int(sel_scheme["income_limits"].get("max_monthly_income", 100000)))
            s_val = sc6.text_input("Validity", value=sel_scheme.get("validity", "2025-2027"))

            s_cats = st.multiselect(
                "Eligible Categories",
                ["General", "EWS", "LIG", "MIG-I", "MIG-II", "Woman Applicant", "SC/ST", "OBC"],
                default=[c for c in sel_scheme.get("applicant_categories", []) if c in ["General", "EWS", "LIG", "MIG-I", "MIG-II", "Woman Applicant", "SC/ST", "OBC"]],
            )
            s_prefixes = st.text_input(
                "Eligible PIN Prefixes (comma-separated, e.g. 30,31,32)",
                value=",".join(sel_scheme.get("eligible_pin_prefixes", [])),
            )

            if st.form_submit_button("Save Subsidy Scheme Changes", type="primary"):
                prefixes_clean = [p.strip() for p in s_prefixes.split(",") if p.strip()]
                schemes[s_idx] = {
                    **sel_scheme,
                    "scheme_name": s_name.strip() or sel_scheme["scheme_name"],
                    "state": s_state.strip() or sel_scheme["state"],
                    "max_subsidy_amount": int(s_max_amt),
                    "validity": s_val.strip(),
                    "applicant_categories": s_cats or sel_scheme["applicant_categories"],
                    "eligible_pin_prefixes": prefixes_clean,
                    "income_limits": {
                        **sel_scheme["income_limits"],
                        "min_monthly_income": int(s_min_inc),
                        "max_monthly_income": int(s_max_inc),
                    },
                }
                sub_db["subsidies"] = schemes
                save_subsidy_database(sub_db)
                st.success(f"Updated '{schemes[s_idx]['scheme_name']}' in data/subsidy_database.json.")
                st.rerun()


def main() -> None:
    """Application entrypoint."""
    st.set_page_config(
        page_title="Home Loan Eligibility & Subsidy Assistant",
        page_icon="🏠",
        layout="wide",
        initial_sidebar_state="expanded",
    )
    inject_custom_css()
    init_session_state()

    render_sidebar()
    bundle = run_assessment_bundle()

    page = st.session_state.active_page
    if page == "Home Dashboard":
        render_home_dashboard(bundle)
    elif page == "Applicant Details":
        render_applicant_details(bundle)
    elif page == "Loan Eligibility Calculator":
        render_loan_calculator(bundle)
    elif page == "Lender Comparison":
        render_lender_comparison(bundle)
    elif page == "Subsidy Finder":
        render_subsidy_finder(bundle)
    elif page == "Co-Applicant Analysis":
        render_coapplicant_analysis(bundle)
    elif page == "Downloadable Reports":
        render_reports_page(bundle)
    elif page == "Policy & Rules Manager":
        render_policy_rules_manager()


if __name__ == "__main__":
    main()
