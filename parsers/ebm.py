"""
parsers/ebm.py
Layer 2 (Parsing) - extracts structured order data from English Biscuit
Manufacturers (Private) Limited Purchase Order PDFs.

PDF characteristics (confirmed from sample PO 4500122634):
  - 3 pages; pages 1-2 have item tables, page 3 is T&Cs
  - Page 1: table[0]=Attention box, table[1]=item rows
  - Page 2: table[0]=PO header box, table[1]=item rows, table[2]=TOTAL row
  - 17 columns per row:
      col[0]  S NO.
      col[1]  Material #  (client_code)
      col[2]  Description (may have \n — take first line)
      col[3]  Material Specification (ignored)
      col[4]  QTY
      col[5]  UOM  (KG or EA)
      col[6]  Per Unit Rate
      col[7]  CUR (ignored)
      col[8]  Gross Price (ignored — recalculated)
      col[16] DATE (may have multiple \n-separated dates — take first)
  - Skip header row (S NO. in col[0]) and TOTAL row (col[1]="TOTAL" or blank S NO.)
  - Date format: DD.MM.YYYY -> DD/MM/YYYY
  - Number format: comma = thousands, period = decimal
  - No location field needed

Standalone test:
    python parsers/ebm.py "PO_Inbox/To Do/EBM/Registered/<file>.pdf"
"""

import re
import sys
import pdfplumber


class EBMParseError(Exception):
    pass


def _parse_date(text):
    """DD.MM.YYYY -> DD/MM/YYYY. Takes first date if multiple."""
    text = (text or "").strip()
    if not text:
        return ""
    first = text.split("\n")[0].strip()
    return first.replace(".", "/")


def parse(pdf_path):
    try:
        with pdfplumber.open(pdf_path) as pdf:
            pages = pdf.pages
            # header from page 1 text
            text_p1 = pages[0].extract_text() or ""
            # collect item tables from pages 1 and 2
            all_tables = []
            for page in pages[:2]:
                all_tables.extend(page.extract_tables())
    except Exception as e:
        raise EBMParseError(f"Could not open/read PDF: {e}")

    # ── Header ────────────────────────────────────────────────────────────────
    po_match = re.search(r"P\.O\s*No\.\s*[:\s]*(\S+)", text_p1)
    if not po_match:
        raise EBMParseError("Could not find P.O No. in PDF.")
    po_number = po_match.group(1).strip()

    date_match = re.search(r"Date\s+(\d{2}\.\d{2}\.\d{4})", text_p1)
    if not date_match:
        raise EBMParseError("Could not find Date in PDF.")
    po_date = date_match.group(1).replace(".", "/")

    # ── Line items ────────────────────────────────────────────────────────────
    items = []

    for tbl in all_tables:
        if not tbl or len(tbl[0]) != 17:
            continue  # skip non-item tables (Attention box, PO header, TOTAL)

        for row in tbl:
            sno = (row[0] or "").strip()
            # skip header row and TOTAL/blank rows
            if not sno or not sno.isdigit():
                continue

            client_code = (row[1] or "").strip()
            if not client_code or client_code.upper() == "TOTAL":
                continue

            desc_cell = (row[2] or "").strip()
            description = desc_cell.split("\n")[0].strip()

            uom_raw  = (row[5] or "KG").strip().upper()
            qty_raw  = (row[4] or "0").strip()
            rate_raw = (row[6] or "0").strip()
            date_raw = (row[16] or "").strip()

            try:
                quantity_value = float(qty_raw.replace(",", ""))
            except Exception:
                raise EBMParseError(f"Could not parse qty '{qty_raw}'")

            try:
                rate_value = float(rate_raw.replace(",", ""))
            except Exception:
                raise EBMParseError(f"Could not parse rate '{rate_raw}'")

            unit = "PC" if uom_raw in ("EA", "PC", "PCS") else "KG"

            items.append({
                "po_number":      po_number,
                "po_date":        po_date,
                "client_code":    client_code,
                "description":    description,
                "quantity_value": quantity_value,
                "delivery_date":  _parse_date(date_raw),
                "rate_value":     rate_value,
                "unit":           unit,
                "remarks":        "",
                "location":       "",
            })

    if not items:
        raise EBMParseError(
            "No line items found. PDF format may have changed.\n"
            f"Text preview:\n{text_p1[:400]}"
        )

    return items


if __name__ == "__main__":
    import json
    path = sys.argv[1] if len(sys.argv) > 1 else "ebm.pdf"
    try:
        results = parse(path)
        print(f"Parsed {len(results)} line item(s):\n")
        print(json.dumps(results, indent=2))
    except EBMParseError as e:
        print(f"PARSE ERROR: {e}")
