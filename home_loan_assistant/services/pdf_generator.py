"""ReportLab PDF generator for the Home Loan Eligibility & Readiness Report."""

from __future__ import annotations

import io
from datetime import datetime
from typing import Any, Dict, List, Optional

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.pdfgen import canvas
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from utils.formatting import format_inr_ascii, format_percentage

NAVY = colors.HexColor("#0B1F3A")
STEEL_BLUE = colors.HexColor("#1D4E89")
LIGHT_BG = colors.HexColor("#F3F6FA")
BORDER_GRAY = colors.HexColor("#CBD5E1")
SUCCESS_GREEN = colors.HexColor("#166534")
WARNING_AMBER = colors.HexColor("#92400E")

REQUIRED_DISCLAIMER = (
    "This report is generated from configured lender policy rules and housing subsidy criteria. "
    "Calculated eligibility is indicative only and does not constitute a loan approval, "
    "financial advice, or confirmation of government subsidy eligibility. "
    "Final decisions depend on lender verification and applicable official scheme requirements."
)


class _NumberedCanvas(canvas.Canvas):
    """Canvas subclass that renders 'Page X of Y' footers on every page."""

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self._saved_page_states: List[Dict[str, Any]] = []

    def showPage(self) -> None:
        self._saved_page_states.append(dict(self.__dict__))
        self._startPage()

    def save(self) -> None:
        total_pages = len(self._saved_page_states)
        for state in self._saved_page_states:
            self.__dict__.update(state)
            self._draw_footer(total_pages)
            super().showPage()
        super().save()

    def _draw_footer(self, page_count: int) -> None:
        self.saveState()
        self.setFont("Helvetica", 8)
        self.setFillColor(colors.HexColor("#64748B"))
        self.drawString(16 * mm, 10 * mm, "Home Loan Eligibility & Readiness Report")
        self.drawRightString(A4[0] - 16 * mm, 10 * mm, f"Page {self._pageNumber} of {page_count}")
        self.restoreState()


def generate_reference_number(applicant_name: str) -> str:
    """Create a deterministic-looking application reference code with timestamp."""
    initials = "".join(part[0].upper() for part in (applicant_name or "HL").split()[:2]) or "HL"
    stamp = datetime.now().strftime("%Y%m%d-%H%M")
    return f"HLA-{initials}-{stamp}"


def generate_readiness_pdf(
    applicant: Dict[str, Any],
    eligibility_summary: Dict[str, Any],
    subsidy_summary: Dict[str, Any],
    coapplicant_summary: Optional[Dict[str, Any]] = None,
    user_role: str = "Prospective Home Loan Applicant",
    reference_number: Optional[str] = None,
) -> bytes:
    """Build the downloadable PDF report in memory and return PDF bytes."""
    buffer = io.BytesIO()
    ref_no = reference_number or generate_reference_number(str(applicant.get("full_name", "Applicant")))

    doc = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        leftMargin=16 * mm,
        rightMargin=16 * mm,
        topMargin=16 * mm,
        bottomMargin=18 * mm,
        title="Home Loan Eligibility & Readiness Report",
    )

    styles = getSampleStyleSheet()
    title_style = ParagraphStyle(
        "ReportTitle",
        parent=styles["Title"],
        fontName="Helvetica-Bold",
        fontSize=17,
        leading=22,
        textColor=colors.white,
        alignment=0,
    )
    subtitle_style = ParagraphStyle(
        "ReportSubtitle",
        parent=styles["Normal"],
        fontName="Helvetica",
        fontSize=9,
        leading=12,
        textColor=colors.HexColor("#DCE6F2"),
    )
    section_style = ParagraphStyle(
        "SectionHeader",
        parent=styles["Heading2"],
        fontName="Helvetica-Bold",
        fontSize=11.5,
        leading=15,
        textColor=NAVY,
        spaceBefore=10,
        spaceAfter=5,
    )
    body_style = ParagraphStyle(
        "BodyTextCustom",
        parent=styles["Normal"],
        fontName="Helvetica",
        fontSize=9,
        leading=13,
        textColor=colors.HexColor("#1E293B"),
    )
    cell_style = ParagraphStyle(
        "TableCell",
        parent=styles["Normal"],
        fontName="Helvetica",
        fontSize=8,
        leading=10.5,
        textColor=colors.HexColor("#1E293B"),
    )
    cell_bold = ParagraphStyle(
        "TableCellBold",
        parent=cell_style,
        fontName="Helvetica-Bold",
    )
    disclaimer_style = ParagraphStyle(
        "DisclaimerStyle",
        parent=styles["Normal"],
        fontName="Helvetica-Oblique",
        fontSize=8.2,
        leading=11.5,
        textColor=colors.HexColor("#475569"),
    )

    story: List[Any] = []

    # Header banner
    generated_at = datetime.now().strftime("%d %b %Y, %I:%M %p")
    header_table = Table(
        [
            [Paragraph("Home Loan Eligibility & Readiness Report", title_style)],
            [Paragraph(f"Reference No: {ref_no}  |  Generated: {generated_at}  |  Prepared For: {user_role}", subtitle_style)],
        ],
        colWidths=[178 * mm],
    )
    header_table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, -1), NAVY),
                ("LEFTPADDING", (0, 0), (-1, -1), 10),
                ("RIGHTPADDING", (0, 0), (-1, -1), 10),
                ("TOPPADDING", (0, 0), (0, 0), 10),
                ("BOTTOMPADDING", (0, 1), (0, 1), 10),
            ]
        )
    )
    story.append(header_table)
    story.append(Spacer(1, 8))

    # 1. Applicant Summary
    story.append(Paragraph("1. Applicant Summary", section_style))
    co_income = float(applicant.get("coapplicant_income") or 0)
    co_emi = float(applicant.get("coapplicant_emi") or 0)
    applicant_rows = [
        [
            Paragraph("<b>Applicant Name</b>", cell_style),
            Paragraph(str(applicant.get("full_name", "N/A")), cell_style),
            Paragraph("<b>Employment Type</b>", cell_style),
            Paragraph(str(applicant.get("employment_type", "N/A")), cell_style),
        ],
        [
            Paragraph("<b>Monthly Net Income</b>", cell_style),
            Paragraph(format_inr_ascii(float(applicant.get("monthly_income") or 0)), cell_style),
            Paragraph("<b>Existing Monthly EMIs</b>", cell_style),
            Paragraph(format_inr_ascii(float(applicant.get("existing_emi") or 0)), cell_style),
        ],
        [
            Paragraph("<b>Target Location</b>", cell_style),
            Paragraph(
                f"{applicant.get('city', 'N/A')} ({subsidy_summary.get('effective_state', 'Unknown')}) - {applicant.get('pin_code', 'N/A')}",
                cell_style,
            ),
            Paragraph("<b>Applicant Category</b>", cell_style),
            Paragraph(str(applicant.get("applicant_category", "General")), cell_style),
        ],
        [
            Paragraph("<b>Requested Loan</b>", cell_style),
            Paragraph(format_inr_ascii(float(applicant.get("requested_loan_amount") or 0)), cell_style),
            Paragraph("<b>Preferred Tenure</b>", cell_style),
            Paragraph(f"{int(round(float(applicant.get('preferred_tenure_years') or 20)))} Years", cell_style),
        ],
        [
            Paragraph("<b>Co-Applicant Income</b>", cell_style),
            Paragraph(format_inr_ascii(co_income), cell_style),
            Paragraph("<b>Co-Applicant EMIs</b>", cell_style),
            Paragraph(format_inr_ascii(co_emi), cell_style),
        ],
    ]
    app_table = Table(applicant_rows, colWidths=[38 * mm, 51 * mm, 38 * mm, 51 * mm])
    app_table.setStyle(
        TableStyle(
            [
                ("GRID", (0, 0), (-1, -1), 0.5, BORDER_GRAY),
                ("BACKGROUND", (0, 0), (0, -1), LIGHT_BG),
                ("BACKGROUND", (2, 0), (2, -1), LIGHT_BG),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("LEFTPADDING", (0, 0), (-1, -1), 6),
                ("RIGHTPADDING", (0, 0), (-1, -1), 6),
                ("TOPPADDING", (0, 0), (-1, -1), 5),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
            ]
        )
    )
    story.append(app_table)
    story.append(Spacer(1, 6))

    # 2. Financial Assessment & FOIR
    story.append(Paragraph("2. Financial Assessment, FOIR & Monthly EMI Breakdown", section_style))
    best_lender = eligibility_summary.get("best_lender")
    primary_income = float(applicant.get("monthly_income") or 0)
    primary_emi = float(applicant.get("existing_emi") or 0)
    base_foir = (primary_emi / primary_income * 100.0) if primary_income > 0 else 0.0
    loan_range = eligibility_summary.get("eligible_loan_range", {"min": 0.0, "max": 0.0})
    range_str = (
        f"{format_inr_ascii(loan_range['min'])} to {format_inr_ascii(loan_range['max'])}"
        if loan_range.get("max", 0) > 0
        else "INR 0 (Not currently eligible)"
    )

    story.append(
        Paragraph(
            f"<b>Current Individual FOIR:</b> {format_percentage(base_foir)} "
            f"({format_inr_ascii(primary_emi)} existing obligations / {format_inr_ascii(primary_income)} net income). "
            f"<b>Eligible Loan Range:</b> {range_str}. "
            f"{eligibility_summary.get('affordability_summary', '')}",
            body_style,
        )
    )
    if best_lender:
        story.append(
            Paragraph(
                f"<b>Highest Indicative Eligibility:</b> {format_inr_ascii(best_lender['max_eligible_loan'])} with "
                f"{best_lender['lender_name']} at {best_lender['interest_rate']:.2f}% p.a. for "
                f"{best_lender['recommended_tenure_years']} years (Max Allowable EMI: "
                f"{format_inr_ascii(best_lender['max_allowable_emi'])}).",
                body_style,
            )
        )
    emi_bd = eligibility_summary.get("emi_breakdown")
    if emi_bd:
        story.append(
            Paragraph(
                f"<b>Monthly EMI Breakdown ({emi_bd['lender_name']} on {format_inr_ascii(emi_bd['principal'])}):</b> "
                f"Proposed EMI: {format_inr_ascii(emi_bd['monthly_emi'])} "
                f"(Month-1 Principal: {format_inr_ascii(emi_bd['first_month_principal'])}, "
                f"Month-1 Interest: {format_inr_ascii(emi_bd['first_month_interest'])})  |  "
                f"Existing EMIs: {format_inr_ascii(emi_bd['existing_emi'])}  |  "
                f"Total Monthly Obligations: {format_inr_ascii(emi_bd['total_monthly_obligations'])}  |  "
                f"Total Interest Over Tenure: {format_inr_ascii(emi_bd['total_interest'])}.",
                body_style,
            )
        )
    story.append(Spacer(1, 6))

    # 3. Lender Comparison Table
    story.append(Paragraph("3. Lender Comparison & Estimated Loan Eligibility", section_style))
    lender_rows = [
        [
            Paragraph("Lender", cell_bold),
            Paragraph("Rate", cell_bold),
            Paragraph("FOIR Cap", cell_bold),
            Paragraph("Max Eligible Loan", cell_bold),
            Paragraph("Req. Loan EMI", cell_bold),
            Paragraph("Tenure", cell_bold),
            Paragraph("Status", cell_bold),
        ]
    ]
    for res in eligibility_summary.get("results", []):
        lender_rows.append(
            [
                Paragraph(res["lender_name"], cell_style),
                Paragraph(f"{res['interest_rate']:.2f}%", cell_style),
                Paragraph(f"{res['max_foir']:.0f}%", cell_style),
                Paragraph(format_inr_ascii(res["max_eligible_loan"]), cell_style),
                Paragraph(format_inr_ascii(res["requested_loan_emi"]), cell_style),
                Paragraph(f"{res['recommended_tenure_years']} yrs", cell_style),
                Paragraph(res["status"], cell_style),
            ]
        )
    lender_table = Table(
        lender_rows,
        colWidths=[48 * mm, 16 * mm, 18 * mm, 29 * mm, 24 * mm, 15 * mm, 28 * mm],
        repeatRows=1,
    )
    lender_table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), STEEL_BLUE),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("GRID", (0, 0), (-1, -1), 0.5, BORDER_GRAY),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, LIGHT_BG]),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("LEFTPADDING", (0, 0), (-1, -1), 4),
                ("RIGHTPADDING", (0, 0), (-1, -1), 4),
                ("TOPPADDING", (0, 0), (-1, -1), 4),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
            ]
        )
    )
    story.append(lender_table)
    story.append(Spacer(1, 6))

    # 4. Potential Subsidy Assessment
    story.append(Paragraph("4. Potential State Housing Subsidy Assessment", section_style))
    applicable_schemes = subsidy_summary.get("applicable_schemes", [])
    if applicable_schemes:
        sub_rows = [
            [
                Paragraph("Scheme Name", cell_bold),
                Paragraph("State", cell_bold),
                Paragraph("Est. Max Subsidy", cell_bold),
                Paragraph("Key Conditions / Missing Info", cell_bold),
            ]
        ]
        for scheme in applicable_schemes:
            notes = "; ".join(scheme["met_conditions"][:2])
            if scheme["missing_information"]:
                notes += " | Missing: " + "; ".join(scheme["missing_information"])
            sub_rows.append(
                [
                    Paragraph(scheme["scheme_name"], cell_style),
                    Paragraph(scheme["state"], cell_style),
                    Paragraph(format_inr_ascii(scheme["max_subsidy_amount"]), cell_style),
                    Paragraph(notes, cell_style),
                ]
            )
        sub_table = Table(sub_rows, colWidths=[58 * mm, 28 * mm, 28 * mm, 64 * mm], repeatRows=1)
        sub_table.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, 0), NAVY),
                    ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                    ("GRID", (0, 0), (-1, -1), 0.5, BORDER_GRAY),
                    ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, LIGHT_BG]),
                    ("VALIGN", (0, 0), (-1, -1), "TOP"),
                    ("LEFTPADDING", (0, 0), (-1, -1), 5),
                    ("RIGHTPADDING", (0, 0), (-1, -1), 5),
                    ("TOPPADDING", (0, 0), (-1, -1), 4),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
                ]
            )
        )
        story.append(sub_table)
    else:
        story.append(
            Paragraph(
                subsidy_summary.get("location_error")
                or "No configured subsidy schemes matched the entered location, income, and category criteria.",
                body_style,
            )
        )

    missing_docs = subsidy_summary.get("all_required_documents", [])
    missing_info_list = subsidy_summary.get("all_missing_information", [])
    story.append(Spacer(1, 5))
    story.append(Paragraph("5. Required Documents & Missing Information", section_style))
    if missing_info_list:
        story.append(Paragraph("<b>Information to Confirm:</b> " + "; ".join(missing_info_list), body_style))
    if missing_docs:
        for doc_item in missing_docs:
            story.append(Paragraph(f"• {doc_item}", body_style))
    else:
        story.append(Paragraph("• Standard KYC, income proof (payslips/ITR), bank statements, and property title papers.", body_style))

    # 6. Co-Applicant Analysis (if relevant)
    if coapplicant_summary and (
        coapplicant_summary.get("has_coapplicant_details")
        or coapplicant_summary.get("needs_coapplicant_recommendation")
    ):
        story.append(Spacer(1, 5))
        story.append(Paragraph("6. Co-Applicant Impact Assessment", section_style))
        story.append(
            Paragraph(
                f"Individual Best Eligible Loan: {format_inr_ascii(coapplicant_summary['best_before_loan'])}  |  "
                f"With Co-Applicant ({format_inr_ascii(coapplicant_summary['coapplicant_income'])}/mo): "
                f"{format_inr_ascii(coapplicant_summary['best_after_loan'])}  |  "
                f"Additional Capacity: {format_inr_ascii(coapplicant_summary['max_additional_capacity'])}.",
                body_style,
            )
        )
        story.append(Paragraph(coapplicant_summary["coapplicant_requirement_notice"], body_style))
        for combo in coapplicant_summary.get("suggested_combinations", []):
            story.append(
                Paragraph(
                    f"• Suggested Co-Applicant Combination: Net Income {format_inr_ascii(combo['suggested_coapplicant_income'])}/mo "
                    f"with Existing EMI {format_inr_ascii(combo['coapplicant_existing_emi'])}/mo -> "
                    f"Max Eligible Loan {format_inr_ascii(combo['resulting_max_loan'])} ({combo['qualifying_lender_example']}).",
                    body_style,
                )
            )

    # 7. Recommended Next Steps
    story.append(Spacer(1, 5))
    story.append(Paragraph("7. Recommended Next Steps", section_style))
    for step_text in eligibility_summary.get("recommended_next_steps", []):
        story.append(Paragraph(f"• {step_text}", body_style))

    # 8. Disclaimer
    story.append(Spacer(1, 10))
    disclaimer_box = Table(
        [[Paragraph(f"<b>Important Disclaimer:</b> {REQUIRED_DISCLAIMER}", disclaimer_style)]],
        colWidths=[178 * mm],
    )
    disclaimer_box.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, -1), LIGHT_BG),
                ("BOX", (0, 0), (-1, -1), 0.75, BORDER_GRAY),
                ("LEFTPADDING", (0, 0), (-1, -1), 8),
                ("RIGHTPADDING", (0, 0), (-1, -1), 8),
                ("TOPPADDING", (0, 0), (-1, -1), 7),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 7),
            ]
        )
    )
    story.append(disclaimer_box)

    doc.build(story, canvasmaker=_NumberedCanvas)
    return buffer.getvalue()
