"""Builds the PDF of one finalised medical report.

Access checks happen in the endpoint; this module only does the layout.
"""

from datetime import datetime, timedelta, timezone
from io import BytesIO
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from db_models import MedicalReport
from schemas import AI_DISCLAIMER

NEPAL_TIME = timezone(timedelta(hours=5, minutes=45))  # Nepal has no daylight saving
CLASS_LABELS = {"glioma": "Glioma", "meningioma": "Meningioma", "notumor": "No Tumor", "pituitary": "Pituitary Tumor"}
ACCENT = colors.HexColor("#0f4c81")

_base = getSampleStyleSheet()
BODY = ParagraphStyle("Body", parent=_base["BodyText"], fontSize=10, leading=14)
TITLE = ParagraphStyle("ReportTitle", parent=_base["Title"], fontSize=18, textColor=ACCENT, alignment=0, spaceAfter=2)
HEADING = ParagraphStyle("Section", parent=_base["Heading2"], fontSize=12, textColor=ACCENT, spaceBefore=10, spaceAfter=4)
SMALL = ParagraphStyle("Small", parent=BODY, fontSize=8, leading=11, textColor=colors.HexColor("#555555"))


def _text(value, style=BODY) -> Paragraph:
    """User-entered text. Always escaped: Paragraph would otherwise read it as markup."""
    return Paragraph(escape(str(value)).replace("\n", "<br/>"), style)


def _when(value: datetime) -> str:
    return value.astimezone(NEPAL_TIME).strftime("%d %b %Y, %I:%M %p") + " (Nepal time)"


def _details(rows: list[tuple[str, object]]) -> Table:
    table = Table([[Paragraph(f"<b>{label}</b>", BODY), _text(value)] for label, value in rows],
                  colWidths=[45 * mm, 125 * mm])
    table.setStyle(TableStyle([
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LINEBELOW", (0, 0), (-1, -1), 0.4, colors.HexColor("#d9e0e7")),
        ("BACKGROUND", (0, 0), (0, -1), colors.HexColor("#f3f7fa")),
    ]))
    return table


def build_report_pdf(report: MedicalReport) -> bytes:
    patient, prediction = report.patient, report.prediction

    patient_rows = [("Name", patient.name), ("Date of birth", patient.date_of_birth.strftime("%d %b %Y")),
                    ("Gender", patient.gender.capitalize()), ("Patient ID", patient.patient_code or patient.id)]
    if patient.phone:
        patient_rows.append(("Phone", patient.phone))
    if patient.email:
        patient_rows.append(("Email", patient.email))

    report_rows = [("Report ID", report.id), ("Doctor", report.doctor.user.full_name)]
    if report.finalized_at:
        report_rows.append(("Finalized on", _when(report.finalized_at)))
    # Shown for older reports without a finalisation date, and when edited after finalisation.
    if not report.finalized_at or report.updated_at - report.finalized_at > timedelta(minutes=1):
        report_rows.append(("Last updated", _when(report.updated_at)))

    story = [
        Paragraph("NeuroScan Medical Report", TITLE),
        Paragraph("Brain MRI analysis and clinical assessment", SMALL),
        Spacer(1, 4 * mm),
        Paragraph("Report", HEADING), _details(report_rows),
        Paragraph("Patient", HEADING), _details(patient_rows),
        Paragraph("AI prediction", HEADING), _details([
            ("Category", CLASS_LABELS.get(prediction.predicted_class, prediction.predicted_class)),
            ("Confidence", f"{prediction.confidence * 100:.2f}%"),
            ("Prediction date", _when(prediction.created_at)),
        ]),
        Spacer(1, 2 * mm), Paragraph(AI_DISCLAIMER, SMALL),
    ]
    for title, value in (("Clinical observations", report.observations), ("Diagnosis notes", report.diagnosis_notes),
                         ("Recommendations", report.recommendations)):
        story += [Paragraph(title, HEADING), _text(value or "Not provided.")]

    def footer(canvas, doc):
        canvas.saveState()
        canvas.setFont("Helvetica", 8)
        canvas.setFillColor(colors.HexColor("#555555"))
        canvas.drawString(20 * mm, 12 * mm, f"Report {report.id} - Confidential medical record")
        canvas.drawRightString(190 * mm, 12 * mm, f"Page {doc.page}")
        canvas.restoreState()

    buffer = BytesIO()
    SimpleDocTemplate(buffer, pagesize=A4, leftMargin=20 * mm, rightMargin=20 * mm, topMargin=18 * mm,
                      bottomMargin=22 * mm, title=f"Medical report {report.id}", author="NeuroScan",
                      ).build(story, onFirstPage=footer, onLaterPages=footer)
    return buffer.getvalue()
