"""
parsers/candyland.py
Layer 2 (Parsing) - extracts structured order data from Ismail Industries
Limited Purchase Order PDFs.

PDF characteristics (confirmed from sample POs 4100149932, 4100149935):
  - Single page with a table; pdfplumber extracts it cleanly
  - 13 columns (index 0-12); index 9 is always None (merged cell artefact)
  - Header row is row[0]; item rows have a numeric SR# in col[0]
  - REMARKS and Amount-in-Words rows at the bottom -- skipped
  - col[0]  SR#
  - col[1]  Item Code + Description (newline-separated; code is first line)
  - col[2]  Specification (ignored)
  - col[3]  Delivery Date  e.g. "26-Aug-26 to 26-Aug-26" -> use first date
  - col[4]  Qty            e.g. "7,000.0"
  - col[5]  UOM            e.g. "KG"
  - col[6]  Rate           e.g. "995.00"
  - col[8]  Amount Excl GST (ignored -- recalculated)
  - col[11] "18.00 1,253,700.00" -- GST% is first token (ignored)
  - col[12] Total Amount (ignored)

  Date format: DD-Mon-YY  e.g. "26-Aug-26" -> "26/08/2026"
  Number format: comma = thousands, period = decimal
  Header date format: DD-Mon-YYYY e.g. "27-Jul-2026"
  client_code = Item Code (numeric string, e.g. "20012343")
  No location field needed.

Standalone test:
    python parsers/candyland.py "PO_Inbox/To Do/CANDYLAND/Registered/<file>.pdf"
"""

import re
import sys
import pdfplumber


class CandylandParseError(Exception):
    pass


_MONTH_MAP = {
    "jan": "01", "feb": "02", "mar": "03", "apr": "04",
    "may": "05", "jun": "06", "jul": "07", "aug": "08",
    "sep": "09", "oct": "10", "nov": "11", "dec": "12",
}


def _parse_date(text):
    """DD-Mon-YY or DD-Mon-YYYY -> DD/MM/YYYY. Returns '' if blank."""
    text = text.strip()
    if not text or text == "-":
        return ""
    text = text.split(" to ")[0].strip()
    m = re.match(r"(\d{1,2})-([A-Za-z]{3})-(\d{2,4})$", text)
    if not m:
        return ""
    dd = m.group(1).zfill(2)
    mm = _MONTH_MAP.get(m.group(2).lower(), "")
    yr = m.group(3)
    if len(yr) == 2:
        yr = "20" + yr
    return f"{dd}/{mm}/{yr}" if mm else ""


def parse(pdf_path):
    try:
        with pdfplumber.open(pdf_path) as pdf:
            page = pdf.pages[0]
            text = page.extract_text() or ""
            tables = page.extract_tables()
    except Exception as e:
        raise CandylandParseError(f"Could not open/read PDF: {e}")

    if not tables:
        raise CandylandParseError("No tables found in PDF.")

    # Header
    po_match = re.search(r"P\.O\s*No\s*:\s*(\S+)", text)
    if not po_match:
        raise CandylandParseError("Could not find P.O No in PDF.")
    po_number = po_match.group(1).strip()

    date_match = re.search(r"Date:\s*(\S+)", text)
    if not date_match:
        raise CandylandParseError("Could not find Date in PDF.")
    po_date = _parse_date(date_match.group(1))

    # Line items
    tbl = tables[0]
    items = []

    for row in tbl[1:]:
        sr = (row[0] or "").strip()
        if not sr.isdigit():
            continue

        item_cell = (row[1] or "").strip()
        cell_lines = item_cell.split("\n")
        client_code = cell_lines[0].strip()
        description = " ".join(l.strip() for l in cell_lines[1:] if l.strip())

        delivery_date = _parse_date((row[3] or "").strip())
        qty_raw  = (row[4] or "0").strip()
        uom_raw  = (row[5] or "KG").strip().upper()
        rate_raw = (row[6] or "0").strip()

        try:
            quantity_value = float(qty_raw.replace(",", ""))
        except Exception:
            raise CandylandParseError(f"Could not parse qty '{qty_raw}'")

        try:
            rate_value = float(rate_raw.replace(",", ""))
        except Exception:
            raise CandylandParseError(f"Could not parse rate '{rate_raw}'")

        unit = "PC" if uom_raw in ("PC", "PCS") else "KG"

        items.append({
            "po_number":      po_number,
            "po_date":        po_date,
            "client_code":    client_code,
            "description":    description,
            "quantity_value": quantity_value,
            "delivery_date":  delivery_date,
            "rate_value":     rate_value,
            "unit":           unit,
            "remarks":        "",
            "location":       "",
        })

    if not items:
        raise CandylandParseError(
            "No line items found. PDF format may have changed.\n"
            f"Text preview:\n{text[:400]}"
        )

    return items


if __name__ == "__main__":
    import json
    path = sys.argv[1] if len(sys.argv) > 1 else "candyland.pdf"
    try:
        results = parse(path)
        print(f"Parsed {len(results)} line item(s):\n")
        print(json.dumps(results, indent=2))
    except CandylandParseError as e:
        print(f"PARSE ERROR: {e}")
