#!/usr/bin/env python3

import argparse, os, json, re
from io import BytesIO
from datetime import datetime
from PIL import Image as PILImage
import matplotlib.pyplot as plt

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import cm
from reportlab.platypus import (
    SimpleDocTemplate,
    Paragraph,
    Spacer,
    Image,
    Table,
    TableStyle,
    PageBreak,
    KeepTogether,
)
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfbase import pdfmetrics
from pygments import highlight
from pygments.lexers import PythonLexer
from pygments.formatter import Formatter


class ReportLabFormatter(Formatter):
    """Pygments kod renklendirmesini ReportLab HTML etiketlerine dönüştürür."""

    def __init__(self, **options):
        super().__init__(**options)
        self.styles = {
            "Keyword": "#0033B3",
            "Name.Function": "#00627A",
            "String": "#067D17",
            "Comment": "#8C8C8C",
            "Number": "#1750EB",
            "Operator": "#000000",
        }

    def format(self, tokensource, outfile):
        for ttype, value in tokensource:
            # Escape HTML characters first so ReportLab doesn't fail
            value = (
                value.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
            )

            # Replace spaces with &nbsp; ONLY in raw text before tags are injected
            value = value.replace(" ", "&nbsp;")

            # Determine color based on token type
            color = None
            for key, hex_code in self.styles.items():
                if str(ttype).startswith(f"Token.{key}"):
                    color = hex_code
                    break

            if color and value.strip():
                # Split lines to preserve layout
                lines = value.split("\n")
                formatted_lines = [
                    f"<font color='{color}'>{line}</font>" if line else ""
                    for line in lines
                ]
                outfile.write("\n".join(formatted_lines))
            else:
                outfile.write(value)


def format_python_code_to_html(file_path):
    """Reads a Python file, highlights syntax, and returns a list of highlighted lines."""
    try:
        with open(file_path, "r", encoding="utf-8") as f:
            code_text = f.read()

        # Get the highlighted text from custom Pygments formatter
        raw_html = highlight(code_text, PythonLexer(), ReportLabFormatter())

        # Split by newline to manage page breaks properly line by line
        return raw_html.split("\n")
    except Exception as e:
        return [f"<font color='red'>Failed to load code: {e}</font>"]


# Font
try:
    pdfmetrics.registerFont(TTFont("DejaVuSansMono", "DejaVuSansMono.ttf"))
    MONO_FONT = "DejaVuSansMono"
except Exception:
    MONO_FONT = "Courier"

PAGE_WIDTH, PAGE_HEIGHT = A4
LEFT_MARGIN = RIGHT_MARGIN = TOP_MARGIN = BOTTOM_MARGIN = 2 * cm
USABLE_WIDTH = PAGE_WIDTH - LEFT_MARGIN - RIGHT_MARGIN
USABLE_HEIGHT = PAGE_HEIGHT - TOP_MARGIN - BOTTOM_MARGIN


# ----------------------------------------------------------------------
# Helpers
# ----------------------------------------------------------------------
def load_json(path):
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def ensure_list(x):
    if isinstance(x, list):
        return x
    if x is None:
        return []
    return [x]


def peripheral_family(name: str):
    if not name:
        return ""
    s = name.strip().lower()
    m = re.match(r"([a-zA-Z_]+)", s)
    return m.group(1) if m else s


def make_table(title, headers, rows):
    """Generic table generator."""
    data = [headers] + rows
    col_widths = [max(2, len(h)) * 4 for h in headers]
    table = Table(
        data, colWidths=[3 * cm, 5 * cm, 4 * cm, 3 * cm, 3 * cm][: len(headers)]
    )
    style = TableStyle(
        [
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#003366")),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
            ("ALIGN", (0, 0), (-1, -1), "LEFT"),
            ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
            ("FONTSIZE", (0, 0), (-1, -1), 9),
            ("INNERGRID", (0, 0), (-1, -1), 0.25, colors.grey),
            ("BOX", (0, 0), (-1, -1), 0.25, colors.grey),
        ]
    )
    table.setStyle(style)
    return table


def make_centered_image(img_path, max_w=USABLE_WIDTH, max_h=USABLE_HEIGHT * 0.6):
    """Centers image, resizes only if too big."""
    img = PILImage.open(img_path)
    w_px, h_px = img.size
    dpi = img.info.get("dpi", (96, 96))[0] or 96
    w_pt, h_pt = w_px * 72.0 / dpi, h_px * 72.0 / dpi
    scale = min(1.0, max_w / w_pt, max_h / h_pt)
    w, h = w_pt * scale, h_pt * scale
    buf = BytesIO()
    img.save(buf, format="PNG")
    buf.seek(0)
    rl_img = Image(buf, width=w, height=h)
    rl_img.hAlign = "CENTER"
    return rl_img


# ----------------------------------------------------------------------
# Log parsing and styling
# ----------------------------------------------------------------------
LOG_RE = re.compile(r"^(\d{1,2}:\d{2}:\d{2}\.\d+)\s*\[([^\]]+)\]\s*(.*)$")


def parse_logs(text):
    parsed = []
    for line in text.splitlines():
        m = LOG_RE.match(line)
        if m:
            ts, lvl, msg = m.groups()
            parsed.append((ts, lvl.upper(), msg))
        else:
            parsed.append((None, None, line))
    return parsed


def level_color(level):
    level = (level or "").upper()
    return {
        "INFO": "#2E7D32",
        "WARNING": "#ff4d94",
        "NOISY": "#1565C0",
        "ERROR": "#C62828",
        "DEBUG": "#616161",
        "FATAL": "#8B0000",
    }.get(level, "#424242")


# ----------------------------------------------------------------------
# Main PDF builder
# ----------------------------------------------------------------------
def build_pdf(connections_path, diagram_path, log_path, log_custom, code_path, out_pdf):
    connections = load_json(connections_path).get("connections", [])
    mcu = load_json(connections_path).get("mcu", "unknown")

    log_lines = []
    with open(log_path, "r", encoding="utf-8", errors="ignore") as f:
        for i, line in enumerate(f):
            if i >= 1000:
                break
            log_lines.append(line)

    log_text = "".join(log_lines)
    logs = parse_logs(log_text)

    # PDF setup
    doc = SimpleDocTemplate(
        out_pdf,
        pagesize=A4,
        rightMargin=RIGHT_MARGIN,
        leftMargin=LEFT_MARGIN,
        topMargin=TOP_MARGIN,
        bottomMargin=BOTTOM_MARGIN,
    )
    styles = getSampleStyleSheet()
    story = []

    # Cover page
    title_style = ParagraphStyle(
        "Title",
        parent=styles["Title"],
        fontSize=28,
        alignment=1,
        textColor=colors.HexColor("#003366"),
    )

    print(mcu)
    story += [
        Spacer(1, 3 * cm),
        Paragraph("FW Test Report", title_style),
        Spacer(1, 0.5 * cm),
        Paragraph(
            f"Generated on: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
            styles["Normal"],
        ),
        Spacer(1, 0.2 * cm),
        Paragraph(f"MCU: <b>{mcu}</b>", styles["Normal"]),
        Spacer(1, 2 * cm),
    ]

    # 2. Tested peripherals
    story.append(Paragraph("Tested Peripherals", styles["Heading2"]))
    rows = [
        [
            str(i + 1),
            c.get("peripheral", ""),
            c.get("sensor", ""),
            c.get("port", ""),
            str(c.get("pin", "")),
        ]
        for i, c in enumerate(connections)
    ]
    story.append(
        make_table("Tested", ["#", "Peripheral", "Sensor", "Port", "Pin"], rows)
    )
    story.append(PageBreak())

    # 4. System Diagram
    story.append(Paragraph("System Diagram", styles["Heading2"]))
    try:
        story.append(make_centered_image(diagram_path))
    except Exception as e:
        story.append(
            Paragraph(f"⚠️ Diagram could not be loaded: {e}", styles["Normal"])
        )
    story.append(PageBreak())

    # 5. Logs
    story.append(Paragraph("Logs", styles["Heading2"]))
    story.append(Spacer(1, 0.3 * cm))
    for ts, lvl, msg in logs:
        if lvl and lvl.upper() in ("RENODE"):  # skip renode related things
            continue
        ts_html = f"<font color='#888888'>{ts or ''}</font>"
        lvl_html = f"<font color='{level_color(lvl)}'><b>[{lvl or ''}]</b></font>"
        esc_msg = (
            (msg or "").replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
        )
        html = (
            f"{ts_html} {lvl_html} <font face='{MONO_FONT}' size='8'>{esc_msg}</font>"
        )
        story.append(Paragraph(html, ParagraphStyle("LogLine", fontSize=9, leading=11)))
    # done

    # ----------------------------------------------------------------------
    # 6. customer test script
    # ----------------------------------------------------------------------
    story.append(PageBreak())
    story.append(Paragraph("Customer Test Script", styles["Heading2"]))
    story.append(Spacer(1, 0.4 * cm))

    # Clean code style configuration
    code_style = ParagraphStyle(
        "PythonCodeStyle",
        fontName=MONO_FONT,
        fontSize=8,
        leading=11,
        textColor=colors.HexColor("#24292E"),
    )

    # Fetch highlighted lines as a list
    code_lines = format_python_code_to_html(code_path)

    # Process each line individually to allow clean page breaks
    for line in code_lines:
        # Use a non-breaking space if the line is completely empty to preserve spacing
        display_line = line if line.strip() else "&nbsp;"
        line_para = Paragraph(display_line, code_style)

        # Wrap each line in a seamless table row to build a continuous grey background box
        line_table = Table([[line_para]], colWidths=[USABLE_WIDTH])
        line_table.setStyle(
            TableStyle(
                [
                    (
                        "BACKGROUND",
                        (0, 0),
                        (-1, -1),
                        colors.HexColor("#F6F8FA"),
                    ),  # GitHub light theme bg
                    (
                        "LINELEFT",
                        (0, 0),
                        (0, -1),
                        0.5,
                        colors.HexColor("#E1E4E8"),
                    ),  # Sleek left border
                    (
                        "LINERIGHT",
                        (0, 0),
                        (0, -1),
                        0.5,
                        colors.HexColor("#E1E4E8"),
                    ),  # Sleek right border
                    ("TOPPADDING", (0, 0), (-1, -1), 1),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 1),
                    ("LEFTPADDING", (0, 0), (-1, -1), 10),
                    ("RIGHTPADDING", (0, 0), (-1, -1), 10),
                ]
            )
        )
        story.append(line_table)
    # ----------------------------------------------------------------------

    story.append(PageBreak())
    # 7. Custom Logs
    story.append(Paragraph("Customer Test Logs", styles["Heading2"]))
    with open(f"{log_custom}", "r", encoding="utf-8") as myfile:
        for aline in myfile:
            story.append(Paragraph(f"{aline}", styles["Normal"]))

    story.append(PageBreak())
    # 8. repl and resc insertion
    story.append(Paragraph("Renode Scripts", styles["Heading2"]))
    story.append(Paragraph("repl File", styles["Heading3"]))
    with open(f"/workspace/uploads/example.repl", "r", encoding="utf-8") as myfile:
        for aline in myfile:
            story.append(Paragraph(f"{aline}", styles["Normal"]))
    story.append(Paragraph("", styles["Normal"]))
    story.append(Paragraph("resc File", styles["Heading3"]))
    with open(f"/workspace/uploads/example.resc", "r", encoding="utf-8") as myfile:
        for aline in myfile:
            story.append(Paragraph(f"{aline}", styles["Normal"]))


    doc.build(story)
    print(f"PDF generated: {out_pdf}")


# ----------------------------------------------------------------------
def main():
    p = argparse.ArgumentParser()
    p.add_argument("--connections", required=True)
    p.add_argument("--diagram", required=True)
    p.add_argument("--log", required=True)
    p.add_argument("--custom", required=True)
    p.add_argument("--code", required=True)
    p.add_argument("--out", default="report.pdf")
    args = p.parse_args()

    build_pdf(
        args.connections, args.diagram, args.log, args.custom, args.code, args.out
    )


if __name__ == "__main__":
    main()
