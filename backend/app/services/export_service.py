"""
Turns a list of reports into a file for the body corporate, an insurer or an authority.
"""
import csv
import io
from typing import List
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from app.core.time import utcnow
from app.models.report import Report


def _place(report: Report) -> str:
    parts = [report.zone and report.zone.name, report.unit and report.unit.name, report.landmark]
    if report.latitude is not None:
        parts.append(f"{report.latitude:.5f}, {report.longitude:.5f}")
    return ", ".join(p for p in parts if p)


def _label(value) -> str:
    return value.value.replace("_", " ").capitalize()


def _csv_safe(value):
    """Stop spreadsheets from running text that someone typed into a report as a formula."""
    if isinstance(value, str) and value.startswith(("=", "+", "-", "@", "\t", "\r")):
        return "'" + value
    return value


def to_csv(reports: List[Report]) -> bytes:
    out = io.StringIO()
    writer = csv.writer(out)
    writer.writerow([
        "Number", "Type", "Category", "Title", "Description", "Place", "Status", "Priority",
        "Reported by", "Assigned to", "Also affected", "Seen at (UTC)", "Reported at (UTC)", "Resolved at (UTC)"
    ])
    for r in reports:
        times = [t.strftime("%Y-%m-%d %H:%M") if t else "" for t in (r.captured_at, r.created_at, r.resolved_at)]
        writer.writerow([_csv_safe(v) for v in (
            r.number, _label(r.report_type), r.category.name, r.title, r.description or "", _place(r),
            _label(r.status), _label(r.priority), r.reporter.display_name,
            r.assignee.display_name if r.assignee else "", len(r.affected), *times
        )])
    return out.getvalue().encode("utf-8-sig")  # The mark makes Excel read it as UTF-8


def to_pdf(estate_name: str, reports: List[Report]) -> bytes:
    out = io.BytesIO()
    styles = getSampleStyleSheet()
    
    def cell(value) -> Paragraph:
        return Paragraph(escape(str(value)), styles["BodyText"])
    
    rows = [["No.", "Type", "Title", "Place", "Status", "Priority", "Reported", "Resolved"]]
    for r in reports:
        rows.append([
            r.number, cell(f"{_label(r.report_type)}: {r.category.name}"), cell(r.title), cell(_place(r)),
            cell(_label(r.status)), _label(r.priority), f"{r.created_at:%Y-%m-%d}",
            f"{r.resolved_at:%Y-%m-%d}" if r.resolved_at else ""
        ])
    table = Table(rows, repeatRows=1, colWidths=[30, 125, 190, 150, 80, 55, 65, 65])
    table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1e3a8a")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LINEBELOW", (0, 0), (-1, -1), 0.5, colors.lightgrey),
    ]))
    SimpleDocTemplate(out, pagesize=landscape(A4), leftMargin=36, rightMargin=36, topMargin=36, bottomMargin=36,
                      title=f"{estate_name} reports").build([
        Paragraph(escape(f"{estate_name}: reports"), styles["Title"]),
        Paragraph(f"{len(reports)} reports, exported {utcnow():%Y-%m-%d %H:%M} UTC", styles["BodyText"]),
        Spacer(1, 12),
        table,
    ])
    return out.getvalue()
