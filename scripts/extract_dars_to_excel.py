#!/usr/bin/env python3
"""
Extract DARS data from a PDF (or pasted text) and write it to an Excel (.xlsx) file.
Use this to inspect how the parser categorized the data and edit it before
using the data in the rest of the app (e.g. plan generation).

Usage:
  From project root (with venv activated and PYTHONPATH set):
    python scripts/extract_dars_to_excel.py path/to/dars.pdf
    python scripts/extract_dars_to_excel.py path/to/dars.pdf -o my_dars.xlsx
    python scripts/extract_dars_to_excel.py --text "paste DARS text here" -o out.xlsx

Output: One .xlsx file with sheets:
  - Summary: credits earned/required/remaining, warnings
  - Completed: completed courses (one per row)
  - In progress: in-progress courses
  - Pre-existing (transfer): transfer/pre-existing credits
  - Remaining blocks: requirement blocks with needs-to and select-from options
"""
import argparse
import os
import sys

# Allow importing planner from project root
_PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if _PROJECT_ROOT not in sys.path:
    sys.path.insert(0, _PROJECT_ROOT)

from openpyxl import Workbook
from openpyxl.styles import Font
from planner.dars_parser import parse_dars_pdf_or_text


def _safe_str(val):
    if val is None:
        return ""
    return str(val).strip()


def write_dars_to_excel(data: dict, out_path: str) -> None:
    wb = Workbook()
    bold = Font(bold=True)

    # --- Summary sheet
    ws = wb.active
    ws.title = "Summary"
    ws["A1"] = "Current credits"
    ws["B1"] = data.get("credits_earned") if data.get("credits_earned") is not None else ""
    ws["A2"] = "Credits required (total)"
    cred_req = data.get("credits_required_total")
    ws["B2"] = cred_req if cred_req is not None else ""
    ws["A3"] = "Credits remaining"
    cred_rem = data.get("credits_remaining")
    if cred_rem is not None:
        ws["B3"] = cred_rem
    elif cred_req is not None and data.get("credits_earned") is not None:
        ws["B3"] = max(0.0, cred_req - data.get("credits_earned"))
    else:
        ws["B3"] = ""
    ws["A1"].font = ws["A2"].font = ws["A3"].font = bold
    row = 5
    warnings = data.get("warnings") or []
    if warnings:
        ws.cell(row=row, column=1, value="Warnings")
        ws.cell(row=row, column=1).font = bold
        row += 1
        for w in warnings:
            ws.cell(row=row, column=1, value=_safe_str(w))
            row += 1

    # --- Completed courses
    ws2 = wb.create_sheet("Completed", 1)
    ws2["A1"] = "Course"
    ws2["A1"].font = bold
    for i, c in enumerate(data.get("completed_courses") or [], start=2):
        ws2.cell(row=i, column=1, value=_safe_str(c))

    # --- In progress
    ws3 = wb.create_sheet("In progress", 2)
    ws3["A1"] = "Course"
    ws3["A1"].font = bold
    for i, c in enumerate(data.get("in_progress_courses") or [], start=2):
        ws3.cell(row=i, column=1, value=_safe_str(c))

    # --- Pre-existing (transfer)
    ws4 = wb.create_sheet("Pre-existing (transfer)", 3)
    ws4["A1"] = "Course"
    ws4["A1"].font = bold
    for i, c in enumerate(data.get("pre_existing_credits") or [], start=2):
        ws4.cell(row=i, column=1, value=_safe_str(c))

    # --- Remaining blocks
    ws5 = wb.create_sheet("Remaining blocks", 4)
    ws5["A1"] = "Block name"
    ws5["B1"] = "Credits needed"
    ws5["C1"] = "Type"
    ws5["D1"] = "Courses / options"
    for c in "ABCD":
        ws5[f"{c}1"].font = bold
    row = 2
    for b in data.get("remaining_blocks") or []:
        block_name = _safe_str(b.get("block_name"))
        cred = b.get("block_credits_needed")
        needs = b.get("needs_to_courses") or b.get("needed_courses") or []
        if needs:
            ws5.cell(row=row, column=1, value=block_name)
            ws5.cell(row=row, column=2, value=cred)
            ws5.cell(row=row, column=3, value="Needs to")
            ws5.cell(row=row, column=4, value=", ".join(_safe_str(c) for c in needs))
            row += 1
        for g in b.get("select_from_groups") or []:
            gname = _safe_str(g.get("group_name") or "Electives")
            opts = g.get("options") or []
            ws5.cell(row=row, column=1, value=block_name)
            ws5.cell(row=row, column=2, value=cred)
            ws5.cell(row=row, column=3, value=f"Select from: {gname}")
            ws5.cell(row=row, column=4, value=", ".join(_safe_str(o) for o in opts))
            row += 1
        if not needs and not (b.get("select_from_groups")):
            ws5.cell(row=row, column=1, value=block_name)
            ws5.cell(row=row, column=2, value=cred)
            ws5.cell(row=row, column=3, value="(no courses)")
            row += 1

    wb.save(out_path)


def main():
    ap = argparse.ArgumentParser(
        description="Extract DARS from PDF or text and save to Excel for review/editing."
    )
    ap.add_argument(
        "pdf_path",
        nargs="?",
        default=None,
        help="Path to DARS PDF file",
    )
    ap.add_argument(
        "--text",
        "-t",
        type=str,
        default=None,
        help="DARS text (alternative to PDF). If set, PDF path is ignored.",
    )
    ap.add_argument(
        "-o", "--output",
        type=str,
        default=None,
        help="Output .xlsx path (default: dars_extract.xlsx in current directory)",
    )
    args = ap.parse_args()

    if args.text:
        data = parse_dars_pdf_or_text(dars_text=args.text)
        default_out = "dars_extract.xlsx"
    elif args.pdf_path and os.path.isfile(args.pdf_path):
        data = parse_dars_pdf_or_text(pdf_path=args.pdf_path)
        base = os.path.splitext(os.path.basename(args.pdf_path))[0]
        default_out = f"{base}_dars_extract.xlsx"
    else:
        if not args.pdf_path and not args.text:
            ap.error("Provide a PDF path or --text with pasted DARS text.")
        ap.error(f"PDF file not found: {args.pdf_path}")

    out_path = args.output or default_out
    out_path = os.path.abspath(out_path)
    write_dars_to_excel(data, out_path)
    print(f"Wrote: {out_path}")
    if data.get("warnings"):
        for w in data["warnings"]:
            print(f"  Warning: {w}")


if __name__ == "__main__":
    main()
