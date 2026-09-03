"""
parsers/hudsonpharma.py
Layer 2 (Parsing) - extracts structured order data from Hudson Pharma
(Private) Limited Purchase Order PDFs.

PDF characteristics (confirmed from sample POs PO23563, PO23566):
  - Single page; free text layout — pdfplumber misses some item rows via table
    extraction so we parse from raw text instead
  - Item lines appear between "Product Qty Unit of Measure Unit Price Amount"
    header and "Subtotal" footer
  - Line format: <Description> <Qty> <UOM> <UnitPrice> <Amount Rs.>
  - No item code — client_code = product description
  - Date format: MM/DD/YYYY -> DD/MM/YYYY
  - Dates are on the values line below labels:
      "PO23563 07/21/2026 07/17/2026 Ovais Budhani 07/21/2026"
      index 0 = Order Date, index 1 = Expected Arrival (delivery_date)
  - UOM: "Unit(s)" -> PC, "kg" -> KG
  - Number format: comma = thousands, period = decimal
  - No location field needed

Standalone test:
    python parsers/hudsonpharma.py "PO_Inbox/To Do/HUDSON PHARMA/Registered/<file>.pdf"
"""

import re
import sys
import pdfplumber


class HudsonPharmaParseError(Exception):
    pass


def _parse_date(text):
    """MM/DD/YYYY -> DD/MM/YYYY. Returns '' if blank."""
    text = (text or "").strip()
    if not text:
        return ""
    m = re.match(r"(\d{2})/(\d{2})/(\d{4})", text)
    if m:
        return f"{m.group(2)}/{m.group(1)}/{m.group(3)}"
    return text


def parse(pdf_path):
    try:
        with pdfplumber.open(pdf_path) as pdf:
            text = "\n".join(p.extract_text() or "" for p in pdf.pages)
    except Exception as e:
        raise HudsonPharmaParseError(f"Could not open/read PDF: {e}")

    # ── Header ────────────────────────────────────────────────────────────────
    po_match = re.search(r"Purchase Order Confirmation #\s+(\S+)", text)
    if not po_match:
        raise HudsonPharmaParseError("Could not find PO number in PDF.")
    po_number = po_match.group(1).strip()

    # All dates in document order: Order Date, Expected Arrival, Approval Date
    all_dates = re.findall(r"\d{2}/\d{2}/\d{4}", text)
    po_date       = _parse_date(all_dates[0]) if len(all_dates) > 0 else ""
    delivery_date = _parse_date(all_dates[1]) if len(all_dates) > 1 else ""

    # ── Line items via text parsing ───────────────────────────────────────────
    # Extract block between column header and Subtotal
    block_match = re.search(
        r"Product\s+Qty\s+Unit of Measure\s+Unit Price\s+Amount\s*\n"
        r"(.*?)"
        r"\nSubtotal",
        text,
        re.DOTALL,
    )
    if not block_match:
        raise HudsonPharmaParseError("Could not find item block in PDF.")

    item_block = block_match.group(1).strip()

    # Each line: <description (may include spaces)> <qty> <uom> <unit_price> <amount Rs.>
    # Anchor on the numeric qty and known UOM tokens
    item_pattern = re.compile(
        r"^(.+?)\s+"                          # description (non-greedy)
        r"([\d,]+\.\d+)\s+"                   # qty  e.g. 1.0000
        r"(Unit\(s\)|kg|KG|kgs|KGS|EA|NOS)\s+"  # UOM
        r"([\d,]+\.\d+)\s+"                   # unit price
        r"[\d,]+\.\d+\s*Rs\.",                # amount (ignored)
        re.MULTILINE | re.IGNORECASE,
    )

    items = []
    for m in item_pattern.finditer(item_block):
        product  = m.group(1).strip()
        qty_raw  = m.group(2).strip()
        uom_raw  = m.group(3).strip().lower()
        rate_raw = m.group(4).strip()

        try:
            quantity_value = float(qty_raw.replace(",", ""))
        except Exception:
            raise HudsonPharmaParseError(f"Could not parse qty '{qty_raw}'")

        try:
            rate_value = float(rate_raw.replace(",", ""))
        except Exception:
            raise HudsonPharmaParseError(f"Could not parse rate '{rate_raw}'")

        unit = "KG" if uom_raw in ("kg", "kgs", "kilogram") else "PC"

        items.append({
            "po_number":      po_number,
            "po_date":        po_date,
            "client_code":    product,
            "description":    product,
            "quantity_value": quantity_value,
            "delivery_date":  delivery_date,
            "rate_value":     rate_value,
            "unit":           unit,
            "remarks":        "",
            "location":       "",
        })

    if not items:
        raise HudsonPharmaParseError(
            "No line items found. PDF format may have changed.\n"
            f"Text preview:\n{text[:400]}"
        )

    return items


if __name__ == "__main__":
    import json
    path = sys.argv[1] if len(sys.argv) > 1 else "hudsonpharma.pdf"
    try:
        results = parse(path)
        print(f"Parsed {len(results)} line item(s):\n")
        print(json.dumps(results, indent=2))
    except HudsonPharmaParseError as e:
        print(f"PARSE ERROR: {e}")
