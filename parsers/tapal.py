"""
parsers/tapal.py
Tapal Tea (Pvt.) Ltd. — Flexible Schedule Excel orders

Format:
  - Row 1-2: empty
  - Row 3: header row
      col 2: Category
      col 3: Supplier
      col 4: ITEM CODE       → client_code
      col 5: Material Desc   → description
      col 6: Plant           → goes into remarks (e.g. "Karachi", "Lahore")
      col 7: UNIT            → "EA" → unit="PC", "KG" → unit="KG"
      col 8-11: weekly qty columns (Sep Total formula is unevaluated in read-only)
      col 12: Sep Total (formula — skipped; we sum cols 8-11 ourselves)
  - Rows 4+: data rows (ALL rows output, even if qty = 0)

Behaviour (per spec):
  - po_number : blank (filled manually later)
  - po_date   : today's date (auto, same as Coca-Cola Excel)
  - rate_value: None (blank in output)
  - delivery_date: "" (not in file)
  - quantity  : sum of week cols 8–11; None cells treated as 0
  - remarks   : Plant value (e.g. "Karachi", "Lahore")
  - location  : "" (single customer code — no city split needed)
  - unit      : "EA" → "PC", "KG" → "KG"
"""

import os
import sys
from datetime import date
from openpyxl import load_workbook

# Column indices (0-based within each row tuple)
COL_ITEM_CODE  = 4
COL_DESC       = 5
COL_PLANT      = 6
COL_UNIT       = 7
COL_TOTAL      = 14  # "Total" column (rightmost yellow header — Sep + Oct combined)
HEADER_ROW     = 3   # 1-based row number of the header
DATA_START_ROW = 4   # 1-based row number of first data row


def _normalise_unit(raw_unit):
    """Map Tapal unit codes to the system's "PC" / "KG" convention."""
    if raw_unit is None:
        return "PC"
    u = str(raw_unit).strip().upper()
    if u == "KG":
        return "KG"
    return "PC"   # EA and anything else → PC


def parse(file_path):
    """
    Parse a Tapal Tea flexible schedule Excel file.

    Returns a list of dicts — one per data row (including zero-qty rows).
    """
    wb = load_workbook(file_path, read_only=True, data_only=True)
    ws = wb.active

    today = date.today().strftime("%d/%m/%Y")
    results = []

    for row_idx, row in enumerate(ws.iter_rows(min_row=DATA_START_ROW, values_only=True)):
        # Skip entirely empty rows (e.g. trailing blank rows in the file)
        if all(cell is None for cell in row):
            continue

        client_code  = str(row[COL_ITEM_CODE]).strip() if row[COL_ITEM_CODE] is not None else ""
        description  = str(row[COL_DESC]).strip()      if row[COL_DESC]      is not None else ""
        plant        = str(row[COL_PLANT]).strip()     if row[COL_PLANT]     is not None else ""
        raw_unit     = row[COL_UNIT]
        raw_total    = row[COL_TOTAL]
        qty          = float(raw_total) if isinstance(raw_total, (int, float)) else 0.0
        unit         = _normalise_unit(raw_unit)

        results.append({
            "po_number":      "",
            "po_date":        today,
            "client_code":    client_code,
            "description":    description,
            "quantity_value": float(qty),
            "delivery_date":  "",
            "rate_value":     None,
            "unit":           unit,
            "remarks":        plant,
            "location":       "",
        })

    wb.close()
    return results


# ── Standalone test ────────────────────────────────────────────────────────────
if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Usage: python tapal.py <path_to_excel>")
        sys.exit(1)

    path = sys.argv[1]
    if not os.path.exists(path):
        print(f"File not found: {path}")
        sys.exit(1)

    items = parse(path)
    print(f"\nParsed {len(items)} line items from: {os.path.basename(path)}\n")
    print(f"{'#':<4} {'client_code':<14} {'unit':<5} {'qty':>8}  {'remarks':<12}  description")
    print("-" * 80)
    for i, item in enumerate(items, 1):
        print(
            f"{i:<4} {item['client_code']:<14} {item['unit']:<5} "
            f"{item['quantity_value']:>8.0f}  {item['remarks']:<12}  {item['description']}"
        )