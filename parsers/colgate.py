"""
parsers/colgate.py
Layer 2 (Parsing) - extracts structured order data from Colgate-Palmolive
(Pakistan) Ltd. Purchase Order PDFs.

PDF characteristics (confirmed from sample POs 4500147748, 4500147801):
  - Multi-page PDF; item pages have a 9-column table, T&C pages have 1-col tables
  - Only pages with 9-column tables are processed
  - Table structure (9 cols, 0-indexed):
      col[0]  S.NO.         (e.g. "00010"; skip if None or non-numeric)
      col[1]  Product Code  (client_code)
      col[2]  Item Description + spec (\n-separated; take first line)
      col[3]  Unit          (KG or EA)
      col[4]  Rate block    "776.00\nPer\n1" or "4,704.14\nPer\n1000"
                            -> rate_per_unit = price / per_qty
      col[5]  Quantity
      col[6]  Amount PKR + S.TAX etc (ignored)
      col[7]  Delivery Date DD.MM.YYYY (FROM date)
      col[8]  TO date (ignored)
  - Skip header rows (S.NO. = "S.NO.") and SUBTOTAL/blank rows
  - Date format: DD.MM.YYYY -> DD/MM/YYYY
  - Number format: comma = thousands, period = decimal
  - No location field needed

Standalone test:
    python parsers/colgate.py "PO_Inbox/To Do/COLGATE PALMOLIVE/Registered/<file>.pdf"
"""

import re
import sys
import pdfplumber


class ColgateParseError(Exception):
    pass


def _parse_date(text):
    """DD.MM.YYYY -> DD/MM/YYYY. Returns '' if blank."""
    text = (text or "").strip()
    if not text:
        return ""
    return text.replace(".", "/")


def _parse_rate_block(text):
    """
    Parse rate block like "776.00\nPer\n1" or "4,704.14\nPer\n1000".
    Returns rate_per_unit = price / per_qty.
    """
    lines = [l.strip() for l in (text or "").split("\n") if l.strip()]
    # lines[0] = price, lines[1] = "Per", lines[2] = per_qty
    if not lines:
        return 0.0
    price = float(lines[0].replace(",", ""))
    per_qty = float(lines[2].replace(",", "")) if len(lines) >= 3 else 1.0
    if per_qty == 0:
        per_qty = 1.0
    return round(price / per_qty, 5)


def parse(pdf_path):
    try:
        with pdfplumber.open(pdf_path) as pdf:
            text_p1 = pdf.pages[0].extract_text() or ""
            all_tables = []
            for page in pdf.pages:
                tables = page.extract_tables()
                for tbl in tables:
                    if tbl and len(tbl[0]) == 9:
                        all_tables.append(tbl)
    except Exception as e:
        raise ColgateParseError(f"Could not open/read PDF: {e}")

    if not all_tables:
        raise ColgateParseError("No item tables found in PDF.")

    # ── Header ────────────────────────────────────────────────────────────────
    po_match = re.search(r"PO\s*NO\.\s*[:\s]*(\d+)", text_p1)
    if not po_match:
        raise ColgateParseError("Could not find PO NO. in PDF.")
    po_number = po_match.group(1).strip()

    date_match = re.search(r"DATE\s+(\d{2}\.\d{2}\.\d{4})", text_p1)
    if not date_match:
        raise ColgateParseError("Could not find DATE in PDF.")
    po_date = _parse_date(date_match.group(1))

    # ── Line items ────────────────────────────────────────────────────────────
    items = []

    for tbl in all_tables:
        for row in tbl:
            sno = (row[0] or "").strip()
            # skip header and blank/total rows — valid S.NO. is numeric like "00010"
            if not sno or not sno.isdigit():
                continue

            client_code = (row[1] or "").strip()
            if not client_code:
                continue

            desc_cell = (row[2] or "").strip()
            description = desc_cell.split("\n")[0].strip()

            uom_raw  = (row[3] or "KG").strip().upper()
            rate_raw = (row[4] or "").strip()
            qty_raw  = (row[5] or "0").strip()
            del_raw  = (row[7] or "").strip()

            try:
                quantity_value = float(qty_raw.replace(",", ""))
            except Exception:
                raise ColgateParseError(f"Could not parse qty '{qty_raw}'")

            try:
                rate_value = _parse_rate_block(rate_raw)
            except Exception:
                raise ColgateParseError(f"Could not parse rate block '{rate_raw}'")

            unit = "PC" if uom_raw in ("EA", "PC", "PCS") else "KG"

            items.append({
                "po_number":      po_number,
                "po_date":        po_date,
                "client_code":    client_code,
                "description":    description,
                "quantity_value": quantity_value,
                "delivery_date":  _parse_date(del_raw),
                "rate_value":     rate_value,
                "unit":           unit,
                "remarks":        "",
                "location":       "",
            })

    if not items:
        raise ColgateParseError(
            "No line items found. PDF format may have changed.\n"
            f"Text preview:\n{text_p1[:400]}"
        )

    return items


if __name__ == "__main__":
    import json
    path = sys.argv[1] if len(sys.argv) > 1 else "colgate.pdf"
    try:
        results = parse(path)
        print(f"Parsed {len(results)} line item(s):\n")
        print(json.dumps(results, indent=2))
    except ColgateParseError as e:
        print(f"PARSE ERROR: {e}")
