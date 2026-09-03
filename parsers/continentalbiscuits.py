"""
parsers/continental.py
Layer 2 (Parsing) - extracts structured order data from Continental Biscuits
Ltd. Purchase Order PDFs.

PDF characteristics (confirmed from sample PO 4500070788):
  - 2 pages; item table is on page 1 (table index 0)
  - Table columns:
      col[0] Stock Code  (client_code)
      col[1] Item Description (may wrap to second line via \n)
      col[2] Unit (KG)
      col[3] Price Per Unit
      col[4] Quantity
      col[5] Sales Tax (ignored)
      col[6] Value Excl. S.Tax (ignored -- recalculated)
      col[7] Delivery Date  DD.MM.YYYY
  - Skip GRAND TOTAL row (Stock Code is blank)
  - Date format: DD.MM.YYYY -> DD/MM/YYYY
  - Number format: comma = thousands, period = decimal
  - No location field needed

Standalone test:
    python parsers/continental.py "PO_Inbox/To Do/CONTINENTAL/Registered/<file>.pdf"
"""

import re
import sys
import pdfplumber


class ContinentalParseError(Exception):
    pass


def _parse_date(text):
    """DD.MM.YYYY -> DD/MM/YYYY. Returns '' if blank."""
    text = (text or "").strip()
    if not text:
        return ""
    return text.replace(".", "/")


def parse(pdf_path):
    try:
        with pdfplumber.open(pdf_path) as pdf:
            page = pdf.pages[0]
            text = page.extract_text() or ""
            tables = page.extract_tables()
    except Exception as e:
        raise ContinentalParseError(f"Could not open/read PDF: {e}")

    if not tables:
        raise ContinentalParseError("No tables found in PDF.")

    # ── Header ────────────────────────────────────────────────────────────────
    po_match = re.search(r"Purchase Order No\s*:\s*(\S+)", text)
    if not po_match:
        raise ContinentalParseError("Could not find Purchase Order No in PDF.")
    po_number = po_match.group(1).strip()

    date_match = re.search(r"Purchase Order Date\s*:\s*(\S+)", text)
    if not date_match:
        raise ContinentalParseError("Could not find Purchase Order Date in PDF.")
    po_date = _parse_date(date_match.group(1))

    # ── Line items ────────────────────────────────────────────────────────────
    tbl = tables[0]
    items = []

    for row in tbl[1:]:   # skip header row
        stock_code = (row[0] or "").strip()
        if not stock_code or not stock_code.isdigit():
            continue  # skip GRAND TOTAL and blank rows

        # description may have spec wrapped on second line — take first line only
        desc_cell = (row[1] or "").strip()
        description = desc_cell.split("\n")[0].strip()

        uom_raw  = (row[2] or "KG").strip().upper()
        rate_raw = (row[3] or "0").strip()
        qty_raw  = (row[4] or "0").strip()
        del_raw  = (row[7] or "").strip()

        try:
            quantity_value = float(qty_raw.replace(",", ""))
        except Exception:
            raise ContinentalParseError(f"Could not parse qty '{qty_raw}'")

        try:
            rate_value = float(rate_raw.replace(",", ""))
        except Exception:
            raise ContinentalParseError(f"Could not parse rate '{rate_raw}'")

        unit = "PC" if uom_raw in ("PC", "PCS") else "KG"

        items.append({
            "po_number":      po_number,
            "po_date":        po_date,
            "client_code":    stock_code,
            "description":    description,
            "quantity_value": quantity_value,
            "delivery_date":  _parse_date(del_raw),
            "rate_value":     rate_value,
            "unit":           unit,
            "remarks":        "",
            "location":       "",
        })

    if not items:
        raise ContinentalParseError(
            "No line items found. PDF format may have changed.\n"
            f"Text preview:\n{text[:400]}"
        )

    return items


if __name__ == "__main__":
    import json
    path = sys.argv[1] if len(sys.argv) > 1 else "continental.pdf"
    try:
        results = parse(path)
        print(f"Parsed {len(results)} line item(s):\n")
        print(json.dumps(results, indent=2))
    except ContinentalParseError as e:
        print(f"PARSE ERROR: {e}")
