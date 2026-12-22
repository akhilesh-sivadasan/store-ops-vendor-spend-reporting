"""Recalculate the workbook with LibreOffice and compare formula results with the pandas numbers.

Optional; needs LibreOffice (soffice) on the PATH. LibreOffice 24.2 has no XLOOKUP, so for the check
only, XLOOKUP(a, b, c, d) is rewritten as IFERROR(INDEX(c, MATCH(a, b, 0)), d) in a temporary copy."""
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

import pandas as pd
from openpyxl import load_workbook

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "output"
REPORT = OUT / "Store_Ops_Vendor_Spend_Report.xlsx"

XLOOKUP = re.compile(r"_xlfn\.XLOOKUP\(([^,]+),([^,]+),([^,]+),([^)]*)\)")

with tempfile.TemporaryDirectory() as tmp:
    tmp = Path(tmp)
    wb = load_workbook(REPORT)
    rewritten = 0
    for ws in wb.worksheets:
        for row in ws.iter_rows():
            for cell in row:
                if isinstance(cell.value, str) and "XLOOKUP" in cell.value:
                    cell.value = XLOOKUP.sub(r"IFERROR(INDEX(\3,MATCH(\1,\2,0)),\4)", cell.value)
                    rewritten += 1
    copy = tmp / "copy.xlsx"
    wb.save(copy)
    (tmp / "out").mkdir()
    subprocess.run(["soffice", "--headless", "--calc", "--convert-to", "xlsx", "--outdir", str(tmp / "out"), str(copy)],
                   check=True, capture_output=True, timeout=300)
    calc = load_workbook(tmp / "out" / "copy.xlsx", data_only=True)

    expected = pd.read_csv(OUT / "expected_formula_values.csv", index_col=0)["expected"]
    mismatches = 0
    for key, value in expected.items():
        sheet, ref = key.split("!")
        got = calc[sheet][ref].value
        ok = isinstance(got, (int, float)) and abs(got - float(value)) < 0.01
        mismatches += not ok
        print(f"{key:<30} python {float(value):>15,.2f}   workbook {got!r:>20}   {'ok' if ok else 'MISMATCH'}")

    errors = []
    for sheet in ["Monthly Summary", "Store Performance", "Vendor Spend", "data_vendor_quarter"]:
        for row in calc[sheet].iter_rows():
            for cell in row:
                if isinstance(cell.value, str) and cell.value.startswith(("#", "Err:")):
                    errors.append(f"{sheet}!{cell.coordinate}")

    ms = calc["Monthly Summary"]
    print(f"\nXLOOKUP cells checked through INDEX/MATCH: {rewritten}")
    for ref in ["B24", "B33", "C33"]:
        print(f"  Monthly Summary!{ref} = {ms[ref].value}")
    print(f"error cells: {len(errors)} {errors[:5]}")
    print(f"mismatches: {mismatches}")
