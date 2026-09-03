"""
parsers/danpak.py
Layer 2 (Parsing) - extracts structured order data from Danpak Food Industries
(Pvt.) Ltd. Purchase Order PDFs.

PDF characteristics (confirmed from sample PO 01PODP26004783):
  - Single page, free text layout (no tables)
  - Header fields: Order No, Order Date, Required Date
  - Date format: DD-Mon-YYYY (e.g. "24-Aug-2026") → converted to DD/MM/YYYY
  - Required Date may be "-" (absent) → delivery_date = ""
  - Item line format (all on one line in extracted text):
      <S#> <ItemCode> <Description...> <Quantity> <Unit> <Price> <NetAmount>
  - Price format: comma = thousands, period = decimal (e.g. "1,190.000" → 1190.0)
  - Quantity format: period = decimal (e.g. "500.00" → 500.0)
  - Unit: KG or PC
  - client_code = Item Code (e.g. PM0000006157)
  - No location field (single customer code, no city split)

Standalone test:
    python parsers/danpak.py "PO_Inbox/To Do/DANPAK/Registered/<file>.pdf"
"""

import re
import sys
import pdfplumber


class DanpakParseError(Exception):
    pass


_MONTH_MAP = {
    "jan": "01", "feb": "02", "mar": "03", "apr": "04",
    "may": "05", "jun": "06", "jul": "07", "aug": "08",
    "sep": "09", "oct": "10", "nov": "11", "dec": "12",
}


def _parse_date(text: str) -> str:
    """Convert 'DD-Mon-YYYY' → 'DD/MM/YYYY'. Returns '' if blank or '-'."""
    text = text.strip()
    if not text or text == "-":
        return ""
    m = re.match(r"(\d{1,2})-([A-Za-z]{3})-(\d{4})", text)
    if m:
        dd = m.group(1).zfill(2)
        mm = _MONTH_MAP.get(m.group(2).lower(), "")
        yyyy = m.group(3)
        if mm:
            return f"{dd}/{mm}/{yyyy}"
    return text


def parse(pdf_path: str) -> list[dict]:
    """
    Parse a Danpak PO PDF and return a list of line item dicts.

    Returns:
        list of dicts with keys:
            po_number, po_date, client_code, description,
            quantity_value, delivery_date, rate_value, unit,
            remarks, location

    Raises:
        DanpakParseError on any parsing failure.
    """
    try:
        with pdfplumber.open(pdf_path) as pdf:
            text = "\n".join(p.extract_text() or "" for p in pdf.pages)
    except Exception as e:
        raise DanpakParseError(f"Could not open/read PDF: {e}")

    if not text.strip():
        raise DanpakParseError("PDF extracted no text — may be scanned/image.")

    # ── Header ───────────────────────────────────────────────────────────────

    po_match = re.search(r"Order No\s+(\S+)", text)
    if not po_match:
        raise DanpakParseError("Could not find 'Order No' in PDF.")
    po_number = po_match.group(1).strip()

    date_match = re.search(r"Order Date\s+(\S+)", text)
    if not date_match:
        raise DanpakParseError("Could not find 'Order Date' in PDF.")
    po_date = _parse_date(date_match.group(1))

    req_match = re.search(r"Required Date\s+(\S+)", text)
    delivery_date = _parse_date(req_match.group(1)) if req_match else ""

    # ── Line items ────────────────────────────────────────────────────────────
    # pdfplumber places all item fields on a single line even when the PDF
    # visually wraps the description — no pre-processing needed.

    item_pattern = re.compile(
        r"^\s*(\d+)\s+"                      # S# (line number)
        r"([A-Z]{2}\d+)\s+"                  # Item Code e.g. PM0000006157
        r"(.+?)\s+"                          # Description (non-greedy)
        r"([\d,]+\.?\d*)\s+"                 # Quantity e.g. 500.00
        r"(KG|KGS|PC|PCS)\s+"               # Unit
        r"([\d,]+\.?\d*)\s+"                 # Price e.g. 1,190.000
        r"[\d,]+\.?\d*$",                   # Net Amount (ignored — recalculated)
        re.MULTILINE | re.IGNORECASE,
    )

    items = []
    for m in item_pattern.finditer(text):
        client_code = m.group(2).strip()
        description = m.group(3).strip()
        qty_raw     = m.group(4).strip()
        unit_raw    = m.group(5).strip().upper()
        price_raw   = m.group(6).strip()

        try:
            quantity_value = float(qty_raw.replace(",", ""))
        except Exception:
            raise DanpakParseError(f"Could not parse quantity '{qty_raw}'")

        try:
            rate_value = float(price_raw.replace(",", ""))
        except Exception:
            raise DanpakParseError(f"Could not parse price '{price_raw}'")

        unit = "PC" if unit_raw in ("PC", "PCS") else "KG"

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
        raise DanpakParseError(
            "No line items found. PDF format may have changed.\n"
            f"Text preview:\n{text[:500]}"
        )

    return items


if __name__ == "__main__":
    import json
    path = sys.argv[1] if len(sys.argv) > 1 else "danpak.pdf"
    try:
        results = parse(path)
        print(f"Parsed {len(results)} line item(s):\n")
        print(json.dumps(results, indent=2))
    except DanpakParseError as e:
        print(f"PARSE ERROR: {e}")
