from __future__ import annotations

import io
from decimal import Decimal
from functools import lru_cache
from pathlib import Path
from typing import Any, Sequence

from openpyxl import Workbook
from openpyxl.cell import Cell
from openpyxl.styles import Font
from openpyxl.worksheet.worksheet import Worksheet
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

XLSX_MIME = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
PDF_MIME = "application/pdf"
FORMUL_BASLANGICLARI = ("=", "+", "-", "@", "\t", "\r")

_FONT_CANDIDATES = (
    ("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"),
    ("/usr/share/fonts/dejavu/DejaVuSans.ttf", "/usr/share/fonts/dejavu/DejaVuSans-Bold.ttf"),
    ("/usr/share/fonts/TTF/DejaVuSans.ttf", "/usr/share/fonts/TTF/DejaVuSans-Bold.ttf"),
)


@lru_cache(maxsize=1)
def _register_fonts() -> tuple[str, str]:
    for regular, bold in _FONT_CANDIDATES:
        if Path(regular).exists() and Path(bold).exists():
            pdfmetrics.registerFont(TTFont("ErpSans", regular))
            pdfmetrics.registerFont(TTFont("ErpSans-Bold", bold))
            return "ErpSans", "ErpSans-Bold"
    for found in sorted(Path("/usr/share/fonts").rglob("DejaVuSans.ttf")):
        bold = found.with_name("DejaVuSans-Bold.ttf")
        if bold.exists():
            pdfmetrics.registerFont(TTFont("ErpSans", str(found)))
            pdfmetrics.registerFont(TTFont("ErpSans-Bold", str(bold)))
            return "ErpSans", "ErpSans-Bold"
    return "Helvetica", "Helvetica-Bold"


def _fmt(v: Any) -> str:
    if isinstance(v, Decimal):
        s = f"{v:,.2f}"
        return s.replace(",", "X").replace(".", ",").replace("X", ".")
    if v is None:
        return ""
    return str(v)


def _hucre_guvenli(hucre: Cell) -> None:
    if isinstance(hucre.value, str) and hucre.value.startswith(FORMUL_BASLANGICLARI):
        hucre.data_type = "s"
        hucre.quotePrefix = True


def _satir_ekle(ws: Worksheet, satir: Sequence[Any]) -> None:
    ws.append(list(satir))
    for hucre in ws[ws.max_row]:
        _hucre_guvenli(hucre)


def build_xlsx(
    sheet: str,
    headers: Sequence[str],
    rows: Sequence[Sequence[Any]],
    preamble: Sequence[tuple[str, Any]] = (),
    footer: Sequence[Any] | None = None,
) -> bytes:
    wb = Workbook()
    ws = wb.active
    ws.title = sheet[:31]
    bold = Font(bold=True)
    for k, v in preamble:
        _satir_ekle(ws, [k, v])
        ws.cell(ws.max_row, 1).font = bold
        if isinstance(v, Decimal):
            ws.cell(ws.max_row, 2).number_format = "#,##0.00"
    if preamble:
        ws.append([])
    _satir_ekle(ws, list(headers))
    for c in ws[ws.max_row]:
        c.font = bold
    all_rows = list(rows)
    if footer is not None:
        all_rows.append(footer)
    for row in all_rows:
        _satir_ekle(ws, list(row))
        for c in ws[ws.max_row]:
            if isinstance(c.value, Decimal):
                c.number_format = "#,##0.00"
            elif hasattr(c.value, "tzinfo") and c.value.tzinfo is not None:
                c.value = c.value.replace(tzinfo=None)
    if footer is not None:
        for c in ws[ws.max_row]:
            c.font = bold
    for i, h in enumerate(headers, start=1):
        width = max([len(str(h))] + [len(_fmt(r[i - 1])) for r in all_rows if i - 1 < len(r)]) + 2
        ws.column_dimensions[ws.cell(1, i).column_letter].width = min(width, 60)
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def build_pdf(
    title: str,
    headers: Sequence[str],
    rows: Sequence[Sequence[Any]],
    preamble: Sequence[tuple[str, Any]] = (),
    footer: Sequence[Any] | None = None,
) -> bytes:
    regular, bold = _register_fonts()
    base = getSampleStyleSheet()
    title_style = ParagraphStyle("t", parent=base["Title"], fontName=bold, fontSize=16)
    text_style = ParagraphStyle("p", parent=base["Normal"], fontName=regular, fontSize=9)
    buf = io.BytesIO()
    doc = SimpleDocTemplate(
        buf, pagesize=landscape(A4), leftMargin=24, rightMargin=24, topMargin=24, bottomMargin=24, title=title
    )
    story: list[Any] = [Paragraph(_esc(title), title_style)]
    for k, v in preamble:
        story.append(Paragraph(f"<b>{_esc(k)}:</b> {_esc(_fmt(v))}", text_style))
    story.append(Spacer(1, 10))
    all_rows = list(rows)
    if footer is not None:
        all_rows.append(footer)
    data = [list(headers)] + [[_fmt(c) for c in r] for r in all_rows]
    table = Table(data, repeatRows=1)
    style = [
        ("FONTNAME", (0, 0), (-1, -1), regular),
        ("FONTNAME", (0, 0), (-1, 0), bold),
        ("FONTSIZE", (0, 0), (-1, -1), 8),
        ("BACKGROUND", (0, 0), (-1, 0), colors.lightgrey),
        ("GRID", (0, 0), (-1, -1), 0.25, colors.grey),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
    ]
    for ci, h in enumerate(headers):
        sample = next((r[ci] for r in all_rows if ci < len(r) and r[ci] is not None), None)
        if isinstance(sample, Decimal):
            style.append(("ALIGN", (ci, 0), (ci, -1), "RIGHT"))
    if footer is not None:
        style.append(("FONTNAME", (0, len(data) - 1), (-1, len(data) - 1), bold))
    table.setStyle(TableStyle(style))
    story.append(table)
    doc.build(story)
    return buf.getvalue()


def _esc(s: str) -> str:
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
