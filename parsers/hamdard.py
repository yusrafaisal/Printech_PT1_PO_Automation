"""
parsers/hamdard.py
Layer 2 (Parsing) - extracts structured order data from Hamdard Laboratories
(WAQF) Pakistan Purchase Order PDFs.

PDF characteristics (confirmed from sample PO 4100007279):
  - Single page with a 14-column item table
  - Table columns (0-indexed):
      col[0]  S.No.
      col[1]  Item Code    (client_code)
      col[2]  Item Description
      col[3]  Quantity     (Indian comma format e.g. "3,00,000" = 300000)
      col[4]  UoM          (Nos -> PC, KG -> KG)
      col[5]  Unit Price
      col[6]  Value        (ignored)
      col[7]  GST %        (ignored)
      col[8]  GST Amount   (ignored)
      col[9]  Discount     (ignored)
      col[10] Freight      (ignored)
      col[11] Total Amount (ignored)
      col[12] Delivery Date  DD-MM-YYYY
      col[13] Tax Code     (ignored)
  - Skip header row (S.No. = "S.No.") and Grand Total row (S.No. blank)
  - Date format: DD-MM-YYYY -> DD/MM/YYYY
  - PO date format: DD-MM-YYYY (e.g. "17-08-2026")
  - No location field needed

Standalone test:
    python parsers/hamdard.py "PO_Inbox/To Do/HAMDARD/Registered/<file>.pdf"
"""

import re
import sys
import pdfplumber


class HamdardParseError(Exception):
    pass


def _parse_date(text):
    """DD-MM-YYYY -> DD/MM/YYYY. Returns '' if blank."""
    text = (text or "").strip()
    if not text:
        return ""
    return text.replace("-", "/")


def parse(pdf_path):
    try:
        with pdfplumber.open(pdf_path) as pdf:
            page = pdf.pages[0]
            text = page.extract_text() or ""
            tables = page.extract_tables()
    except Exception as e:
        raise HamdardParseError(f"Could not open/read PDF: {e}")

    if not tables:
        raise HamdardParseError("No tables found in PDF.")

    # ── Header ────────────────────────────────────────────────────────────────
    po_match = re.search(r"PO No\.\s*:\s*(\d+)", text)
    if not po_match:
        raise HamdardParseError("Could not find PO No. in PDF.")
    po_number = po_match.group(1).strip()

    date_match = re.search(r"Date\s*:\s*(\d{2}-\d{2}-\d{4})", text)
    if not date_match:
        raise HamdardParseError("Could not find Date in PDF.")
    po_date = _parse_date(date_match.group(1))

    # ── Line items ────────────────────────────────────────────────────────────
    # find the 14-column item table
    item_tbl = None
    for tbl in tables:
        if tbl and len(tbl[0]) == 14:
            item_tbl = tbl
            break

    if not item_tbl:
        raise HamdardParseError("Could not find 14-column item table in PDF.")

    items = []
    for row in item_tbl[1:]:   # skip header
        sno = (row[0] or "").strip()
        if not sno or not sno.isdigit():
            continue  # skip Grand Total row

        client_code = (row[1] or "").strip()
        description = (row[2] or "").strip()
        qty_raw     = (row[3] or "0").strip()
        uom_raw     = (row[4] or "Nos").strip().upper()
        rate_raw    = (row[5] or "0").strip()
        del_raw     = (row[12] or "").strip()

        try:
            # Indian comma format: "3,00,000" -> strip all commas -> 300000
            quantity_value = float(qty_raw.replace(",", ""))
        except Exception:
            raise HamdardParseError(f"Could not parse qty '{qty_raw}'")

        try:
            rate_value = float(rate_raw.replace(",", ""))
        except Exception:
            raise HamdardParseError(f"Could not parse rate '{rate_raw}'")

        unit = "KG" if uom_raw in ("KG", "KGS") else "PC"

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
        raise HamdardParseError(
            "No line items found. PDF format may have changed.\n"
            f"Text preview:\n{text[:400]}"
        )

    return items


if __name__ == "__main__":
    import json
    path = sys.argv[1] if len(sys.argv) > 1 else "hamdard.pdf"
    try:
        results = parse(path)
        print(f"Parsed {len(results)} line item(s):\n")
        print(json.dumps(results, indent=2))
    except HamdardParseError as e:
        print(f"PARSE ERROR: {e}")
