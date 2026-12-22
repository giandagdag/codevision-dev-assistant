"""Upgrade H step 9 (P3, H-15): tiles and bar_chart in the PDF writer."""

from src.agents.da_pdf_writer import PdfReport
from src.styles.da_styles import BLUE, NAVY


def test_tiles_draw_numbers_labels_and_brand_colour():
    pdf = PdfReport("f")
    pdf.tiles([("Modules affected", 12), ("Hits", 40)], colour=NAVY)
    data = pdf.to_bytes()
    assert b"(12)" in data and b"(Modules affected)" in data and b"(40)" in data
    assert b"0.118 0.169 0.271 rg" in data  # NAVY #1E2B45 as RGB


def test_bar_chart_longest_bar_is_full_width_and_value_printed():
    pdf = PdfReport("f")
    pdf.bar_chart("By capability", [("Alpha", 10, BLUE), ("Beta", 5, BLUE)], note="a note")
    page = "\n".join(pdf.pages[0])
    assert "(10)" in page and "(5)" in page and "(a note)" in page
    widths = [float(line.split()[-6]) for line in pdf.pages[0] if line.endswith("re f 0 g")]
    assert abs(widths[0] - 2 * widths[1]) < 0.02


def test_bar_chart_shows_15_bars_then_plus_n_more():
    pdf = PdfReport("f")
    pdf.bar_chart("T", [(f"row{i}", i + 1, BLUE) for i in range(20)])
    data = pdf.to_bytes()
    assert b"(row14)" in data and b"(row15)" not in data
    assert b"(+5 more)" in data


def test_empty_bar_chart_does_not_fail():
    pdf = PdfReport("f")
    pdf.bar_chart("None", [])
    assert pdf.to_bytes().startswith(b"%PDF")
