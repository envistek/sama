"""SAMA-Adapt | One-page-per-village PDF report (fpdf2, no external fonts)."""
from __future__ import annotations

from datetime import date

import pandas as pd
from fpdf import FPDF

TEAL = (13, 110, 110)
GREY = (90, 90, 90)


def _t(s) -> str:
    """Make text safe for the built-in PDF fonts."""
    s = str(s)
    for a, b in {"–": "-", "—": "-", "‘": "'", "’": "'", "“": '"',
                 "”": '"', "•": "-", "≥": ">=", "≤": "<=", "₹": "Rs."}.items():
        s = s.replace(a, b)
    return s.encode("latin-1", "replace").decode("latin-1")


class _PDF(FPDF):
    def header(self):
        self.set_font("Helvetica", "B", 14)
        self.set_text_color(*TEAL)
        self.cell(0, 8, "SAMA-Adapt", new_x="LMARGIN", new_y="NEXT")
        self.set_font("Helvetica", "", 9)
        self.set_text_color(*GREY)
        self.cell(0, 5, "Gender-Responsive Climate Risk to Finance Platform", new_x="LMARGIN", new_y="NEXT")
        self.ln(2)
        self.set_draw_color(*TEAL)
        self.line(self.l_margin, self.get_y(), self.w - self.r_margin, self.get_y())
        self.ln(4)

    def footer(self):
        self.set_y(-12)
        self.set_font("Helvetica", "I", 8)
        self.set_text_color(*GREY)
        self.cell(0, 6, _t(f"Developed by EnvisTek Environment & Climate Services | envistek.in | "
                           f"Generated {date.today():%d %b %Y} | Page {self.page_no()}"), align="C")


def _h(pdf, text):
    pdf.set_font("Helvetica", "B", 11)
    pdf.set_text_color(*TEAL)
    pdf.ln(2)
    pdf.cell(0, 7, _t(text), new_x="LMARGIN", new_y="NEXT")
    pdf.set_text_color(0, 0, 0)


def _p(pdf, text, size=9, bold=False):
    pdf.set_font("Helvetica", "B" if bold else "", size)
    pdf.multi_cell(0, 5, _t(text), new_x="LMARGIN", new_y="NEXT")


def village_report(village: str, index_row: pd.Series, plan: dict, finance: pd.DataFrame,
                   driver_share: float | None) -> bytes:
    pdf = _PDF(format="A4")
    pdf.set_auto_page_break(True, margin=15)
    pdf.add_page()
    pdf.set_font("Helvetica", "B", 16)
    pdf.cell(0, 9, _t(f"Village report: {village}"), new_x="LMARGIN", new_y="NEXT")

    _h(pdf, "1. Vulnerability index (higher = more vulnerable, scale 1 to 5)")
    pdf.set_font("Helvetica", "B", 9)
    w = [70, 50, 50]
    for t, wi in zip(["Component", "Gender-specific", "Non-gender"], w):
        pdf.cell(wi, 6, t, border=1)
    pdf.ln()
    pdf.set_font("Helvetica", "", 9)
    for c in ["Exposure", "Sensitivity", "Adaptive Capacity"]:
        pdf.cell(w[0], 6, c, border=1)
        pdf.cell(w[1], 6, f"{index_row[f'{c} (Gender-Specific)']:.2f}", border=1)
        pdf.cell(w[2], 6, f"{index_row[f'{c} (Non-Gender)']:.2f}", border=1)
        pdf.ln()
    if driver_share is not None:
        _p(pdf, f"Share of indicators flagged as vulnerability drivers: {driver_share:.1f}%")

    _h(pdf, "2. Priority vulnerability drivers (ranked by score)")
    for i, (_, r) in enumerate(plan["actions"].iterrows(), 1):
        _p(pdf, f"{i}. {r['Driver']}  [score {r['Score']:.2f}; {r['Category']}; {r['Gender lens']}]")

    _h(pdf, "3. Adaptation actions and indicative funding windows")
    for _, r in finance.iterrows():
        _p(pdf, f"[{r['Sector']}] {r['Action']}", bold=True)
        _p(pdf, f"    Funding: {r['Suggested funding windows']}", size=8)

    pdf.ln(3)
    _p(pdf, "Funding windows are indicative matches for planning discussions. "
            "Check current scheme guidelines and eligibility before preparing proposals.", size=7)
    return bytes(pdf.output())
