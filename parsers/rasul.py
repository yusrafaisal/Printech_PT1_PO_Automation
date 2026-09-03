"""
parsers/rasul.py
Layer 2 (Parsing) - extracts structured order data from Rasul Flour Mills
(Pvt.) Limited Purchase Order PDFs.

PDF characteristics (confirmed from sample PO PO-0826-50):
  - 2 pages; items on page 1, shipment schedule on page 2
  - No tables — pure free text layout
  - Item line format:
      <S#> <Item Name> Kg <Qty> <Rate> VAT <Tax%> <Freight> <Amount>
  - Spec lines start with '*' — skipped
  - Delivery date from page 2: "Shipment Date : DD-Mon-YY"
  - Date format: D-Mon-YY (e.g. "6-Aug-26") -> DD/MM/YYYY
  - No item code — client_code = item description
    (excel_writer fuzzy-matches against Item name in item_master)
  - All items KG
  - No location field needed

Standalone test:
    python parsers/rasul.py "PO_Inbox/To Do/RASUL FLOUR MILLS/Registered/<file>.pdf"
"""

import re
import sys
import pdfplumber


class RasulParseError(Exception):
    pass


_MONTH_MAP = {
    "jan": "01", "feb": "02", "mar": "03", "apr": "04",
    "may": "05", "jun": "06", "jul": "07", "aug": "08",
    "sep": "09", "oct": "10", "nov": "11", "dec": "12",
}


def _parse_date(text: str) -> str:
    """D-Mon-YY or DD-Mon-YYYY -> DD/MM/YYYY."""
    text = (text or "").strip()
    if not text:
        return ""
    m = re.match(r"(\d{1,2})-([A-Za-z]{3})-(\d{2,4})$", text)
    if not m:
        return ""
    dd = m.group(1).zfill(2)
    mm = _MONTH_MAP.get(m.group(2).lower(), "")
    yr = m.group(3)
    if len(yr) == 2:
        yr = "20" + yr
    return f"{dd}/{mm}/{yr}" if mm else ""


def parse(pdf_path: str) -> list[dict]:
    try:
        with pdfplumber.open(pdf_path) as pdf:
            page1_text = pdf.pages[0].extract_text() or ""
            page2_text = pdf.pages[1].extract_text() if len(pdf.pages) > 1 else ""
    except Exception as e:
        raise RasulParseError(f"Could not open/read PDF: {e}")

    # ── Header ────────────────────────────────────────────────────────────────
    po_match = re.search(r"PO Number\s*:\s*(\S+)", page1_text)
    if not po_match:
        raise RasulParseError("Could not find PO Number in PDF.")
    po_number = po_match.group(1).strip()

    date_match = re.search(r"PO Date\s*:\s*(\S+)", page1_text)
    if not date_match:
        raise RasulParseError("Could not find PO Date in PDF.")
    po_date = _parse_date(date_match.group(1))

    # Delivery date from page 2 shipment schedule
    del_match = re.search(r"Shipment Date\s*:\s*(\S+)", page2_text)
    delivery_date = _parse_date(del_match.group(1)) if del_match else ""

    # ── Line items via regex on page 1 text ───────────────────────────────────
    # Pattern: <S#> <Item Name (words/spaces/parens)> Kg <Qty> <Rate> VAT <Tax%> <Freight> <Amount>
    item_pattern = re.compile(
        r"^(\d+)\s+"                             # S#
        r"(.+?)\s+"                              # Item Name (non-greedy)
        r"Kg\s+"                                 # Unit (always Kg)
        r"([\d,]+\.?\d*)\s+"                     # Quantity
        r"([\d,]+\.?\d*)\s+"                     # Rate
        r"VAT\s+[\d.]+\s+"                       # Sales Tax Mode + %
        r"[\d,]+\.?\d*\s+"                       # Freight
        r"[\d,]+\.?\d*$",                        # Amount
        re.MULTILINE | re.IGNORECASE,
    )

    items = []
    for m in item_pattern.finditer(page1_text):
        description = m.group(2).strip()
        qty_raw     = m.group(3).strip()
        rate_raw    = m.group(4).strip()

        try:
            quantity_value = float(qty_raw.replace(",", ""))
        except Exception:
            raise RasulParseError(f"Could not parse qty '{qty_raw}'")

        try:
            rate_value = float(rate_raw.replace(",", ""))
        except Exception:
            raise RasulParseError(f"Could not parse rate '{rate_raw}'")

        items.append({
            "po_number":      po_number,
            "po_date":        po_date,
            "client_code":    description,
            "description":    description,
            "quantity_value": quantity_value,
            "delivery_date":  delivery_date,
            "rate_value":     rate_value,
            "unit":           "KG",
            "remarks":        "",
            "location":       "",
        })

    if not items:
        raise RasulParseError(
            "No line items found. PDF format may have changed.\n"
            f"Text preview:\n{page1_text[:400]}"
        )

    return items


if __name__ == "__main__":
    import json
    path = sys.argv[1] if len(sys.argv) > 1 else "rasul.pdf"
    try:
        results = parse(path)
        print(f"Parsed {len(results)} line item(s):\n")
        print(json.dumps(results, indent=2))
    except RasulParseError as e:
        print(f"PARSE ERROR: {e}")
