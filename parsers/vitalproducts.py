"""
parsers/vitalproducts.py
Layer 2 (Parsing) - extracts structured order data from Eastern Products
(Pvt) Limited / Vital Products Purchase Order PDFs.

Note: Eastern Products (Pvt) Ltd is the operating company under Vital Group.
      Maps to "VITAL PRODUCTS" folder, which fuzzy-matches against
      "VITAL PRODUCTS (PRIVATE) LIMITED" (official) or
      "VITAL PRODUCTS - AC030180" (unofficial) in customers.xlsx.

PDF characteristics (confirmed from sample PO PO00011563):
  - Single page with one 9-column table
  - Table columns:
      col[0]  S.No (e.g. "1\nSize\nSpec\nNote:" -- take first line)
      col[1]  Product Description (first line before \n is item name;
              subsequent lines are size/spec -- take first line as description,
              second line as remarks)
      col[2]  Qty
      col[3]  UOM  (NOS -> PC, KG -> KG)
      col[4]  Unit Price (rate)
      col[5]  Value Excl. GST (ignored -- recalculated)
      col[6]  GST Rate% (ignored)
      col[7]  GST Amount (ignored)
      col[8]  Due Date DD/MM/YYYY -> used as delivery_date
  - Skip header row (col[0] is None) and totals row (col[2] is None)
  - PO# format: PO00011563 (from text)
  - Date format: DD/MM/YYYY (already correct, no conversion needed)
  - Number format: comma = thousands, period = decimal
  - client_code = Product Description first token (e.g. "VLCB5KG")
  - No location field needed

Standalone test:
    python parsers/vitalproducts.py "PO_Inbox/To Do/VITAL PRODUCTS/Registered/<file>.pdf"
"""

import re
import sys
import pdfplumber


class VitalProductsParseError(Exception):
    pass


def parse(pdf_path):
    try:
        with pdfplumber.open(pdf_path) as pdf:
            page = pdf.pages[0]
            text = page.extract_text() or ""
            tables = page.extract_tables()
    except Exception as e:
        raise VitalProductsParseError(f"Could not open/read PDF: {e}")

    if not tables:
        raise VitalProductsParseError("No tables found in PDF.")

    # ── Header ────────────────────────────────────────────────────────────────
    po_match = re.search(r"PO Number\s+(\S+)", text)
    if not po_match:
        raise VitalProductsParseError("Could not find PO Number in PDF.")
    po_number = po_match.group(1).strip()

    date_match = re.search(r"Order Date\s+(\d{2}/\d{2}/\d{4})", text)
    if not date_match:
        raise VitalProductsParseError("Could not find Order Date in PDF.")
    # date is already DD/MM/YYYY
    po_date = date_match.group(1).strip()

    # ── Line items ────────────────────────────────────────────────────────────
    tbl = tables[0]
    items = []

    for row in tbl:
        sno_cell = (row[0] or "").strip()
        sno = sno_cell.split("\n")[0].strip()

        # skip header (sno is None/blank) and totals row (qty is blank)
        if not sno or not sno.isdigit():
            continue
        qty_raw = (row[2] or "").strip()
        if not qty_raw:
            continue

        desc_cell  = (row[1] or "").strip()
        desc_lines = desc_cell.split("\n")
        description = desc_lines[0].strip()
        # use client_code as first word of description (e.g. "VLCB5KG")
        client_code = description.split()[0] if description else ""

        uom_raw  = (row[3] or "NOS").strip().upper()
        rate_raw = (row[4] or "0").strip()
        del_raw  = (row[8] or "").strip()

        try:
            quantity_value = float(qty_raw.replace(",", ""))
        except Exception:
            raise VitalProductsParseError(f"Could not parse qty '{qty_raw}'")

        try:
            rate_value = float(rate_raw.replace(",", ""))
        except Exception:
            raise VitalProductsParseError(f"Could not parse rate '{rate_raw}'")

        # NOS / EA / PCS -> PC; KG -> KG
        unit = "KG" if uom_raw in ("KG", "KGS") else "PC"

        items.append({
            "po_number":      po_number,
            "po_date":        po_date,
            "client_code":    client_code,
            "description":    description,
            "quantity_value": quantity_value,
            "delivery_date":  del_raw,
            "rate_value":     rate_value,
            "unit":           unit,
            "remarks":        "",
            "location":       "",
        })

    if not items:
        raise VitalProductsParseError(
            "No line items found. PDF format may have changed.\n"
            f"Text preview:\n{text[:400]}"
        )

    return items


if __name__ == "__main__":
    import json
    path = sys.argv[1] if len(sys.argv) > 1 else "vitalproducts.pdf"
    try:
        results = parse(path)
        print(f"Parsed {len(results)} line item(s):\n")
        print(json.dumps(results, indent=2))
    except VitalProductsParseError as e:
        print(f"PARSE ERROR: {e}")
