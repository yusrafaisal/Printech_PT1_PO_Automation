"""
parsers/cocacola_excel.py
Layer 2 (Parsing) - extracts structured order data from Coca-Cola informal
Excel order sheets (used when a formal PO PDF has not been issued yet).

Excel characteristics:
  - Row 1 is always the header: PR#, Material, Description, UOM, QTY, Plant
  - Material  = client_code  (e.g. 410-003-502)
  - Plant     = short location code (GUJ, FSD, MUX, LHE, KHI)
  - No PO number (not issued yet) -> po_number = ""
  - No rate or delivery date      -> rate_value = None, delivery_date = ""
  - po_date                       -> today's date (DD/MM/YYYY)
  - All rows in one file treated as one order batch

Standalone test:
    python parsers/cocacola_excel.py "PO_Inbox/To Do/COCA COLA/Registered/order.xlsx"
"""

import sys
from datetime import date
import pandas as pd


# Short plant codes from the Excel → full location names that match
# the keys already used in cocacola_location_map.json
PLANT_CODE_MAP = {
    "GUJ": "Gujranwala",
    "FSD": "Faisalabad",
    "MUX": "Multan",
    "LHE": "Lahore",
    "KHI": "Karachi",
}


class CocaColaExcelParseError(Exception):
    pass


def parse(excel_path: str) -> list[dict]:
    """
    Parse a Coca-Cola informal Excel order sheet.

    Returns:
        list of dicts with keys:
            po_number, po_date, client_code, description,
            quantity_value, delivery_date, rate_value, unit, location

    Raises:
        CocaColaExcelParseError on any parsing failure.
    """
    try:
        df = pd.read_excel(excel_path, header=0, dtype=str)
    except Exception as e:
        raise CocaColaExcelParseError(f"Could not open/read Excel file: {e}")

    # Normalise column names — strip whitespace, uppercase
    df.columns = [str(c).strip().upper() for c in df.columns]

    required = {"PR#", "MATERIAL", "DESCRIPTION", "UOM", "QTY", "PLANT"}
    missing = required - set(df.columns)
    if missing:
        raise CocaColaExcelParseError(
            f"Missing expected columns: {missing}. Found: {list(df.columns)}"
        )

    today = date.today().strftime("%d/%m/%Y")
    items = []

    for idx, row in df.iterrows():
        material = str(row.get("MATERIAL", "") or "").strip()
        description = str(row.get("DESCRIPTION", "") or "").strip()
        uom = str(row.get("UOM", "PC") or "PC").strip().upper()
        qty_raw = str(row.get("QTY", "") or "").strip()
        plant = str(row.get("PLANT", "") or "").strip().upper()

        # skip blank rows
        if not material and not qty_raw:
            continue

        # parse quantity — commas are thousands separators
        try:
            quantity_value = float(qty_raw.replace(",", ""))
        except ValueError:
            raise CocaColaExcelParseError(
                f"Row {idx + 2}: could not parse QTY '{qty_raw}'"
            )

        # resolve plant code to full location name
        location = PLANT_CODE_MAP.get(plant, plant)  # fallback to raw value if unknown

        items.append({
            "po_number":      "",
            "po_date":        today,
            "client_code":    material,
            "description":    description,
            "quantity_value": quantity_value,
            "delivery_date":  "",
            "rate_value":     None,
            "unit":           "PC" if uom in ("PC", "PCS") else uom,
            "location":       location,
        })

    if not items:
        raise CocaColaExcelParseError("No line items found in Excel file.")

    return items


if __name__ == "__main__":
    import json
    path = sys.argv[1] if len(sys.argv) > 1 else "order.xlsx"
    try:
        results = parse(path)
        print(f"Parsed {len(results)} line item(s):\n")
        print(json.dumps(results, indent=2))
    except CocaColaExcelParseError as e:
        print(f"PARSE ERROR: {e}")