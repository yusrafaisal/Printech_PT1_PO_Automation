"""
parsers/cocacola.py
Layer 2 (Parsing) - extracts structured order data from Coca-Cola Beverages
Pakistan Ltd. Purchase Order PDFs.

PDF characteristics (confirmed from sample PO 4500813090):
  - Clean extractable text (not scanned)
  - Page 1 contains all order data (header + line items)
  - Pages 2+ are Terms & Conditions -- ignored
  - Mixed number formats on same line:
      Quantity : comma = thousands separator  e.g. "3,000,000" -> 3000000
      Price    : comma = decimal separator    e.g. "702,27"    -> 702.27
      Unit Qty : period = thousands separator e.g. "1.000"     -> 1000
  - ".00" appears on the line after quantity (PDF line wrap) -- stripped

Extracted fields per line item:
  po_number, po_date, client_code, description,
  quantity_value (int), delivery_date, rate_value (float), unit, location
"""

import re
import pdfplumber


class CocaColaParseError(Exception):
    pass


def _parse_quantity(text):
    """
    Parse quantity: comma is thousands separator.
    "3,000,000" -> 3000000
    "800,000.0" -> 800000  (PDF wraps trailing "0" to next line, leaving ".0" attached)
    """
    text = text.strip()
    if '.' in text:
        text = text.split('.')[0]  # drop decimal part entirely
    return int(text.replace(',', ''))


def _parse_price(text):
    """
    Parse price: comma is decimal separator, period is thousands separator.
    "702,27" -> 702.27
    "2.106.810,00" -> 2106810.0
    """
    text = text.strip()
    if ',' in text:
        text = text.replace('.', '').replace(',', '.')
    else:
        text = text.replace('.', '')
    return float(text)


def _parse_unit_qty(text):
    """
    Parse unit quantity: period is thousands separator.
    "1.000" -> 1000.0
    """
    return float(text.strip().replace('.', '').replace(',', '.') if ',' in text else text.strip().replace('.', '') or '1')


def _reformat_date(date_str):
    """DD.MM.YYYY -> DD/MM/YYYY"""
    return date_str.strip().replace('.', '/')


def parse(pdf_path):
    """
    Parse a Coca-Cola PO PDF and return a list of line item dicts.

    Returns:
        list of dicts with keys:
            po_number, po_date, client_code, description,
            quantity_value, delivery_date, rate_value, unit, location

    Raises:
        CocaColaParseError on any parsing failure.
    """
    try:
        with pdfplumber.open(pdf_path) as pdf:
            page1 = pdf.pages[0]
            text = page1.extract_text()
    except Exception as e:
        raise CocaColaParseError(f"Could not open/read PDF: {e}")

    if not text:
        raise CocaColaParseError("Page 1 extracted no text -- PDF may be scanned/image.")

    # ── Header ───────────────────────────────────────────────────────────────

    po_match = re.search(r'Purch\.\s*Order:\s*(\d+)', text)
    if not po_match:
        raise CocaColaParseError("Could not find 'Purch. Order' number in PDF.")
    po_number = po_match.group(1).strip()

    date_match = re.search(r'Date:\s*(\d{2}\.\d{2}\.\d{4})', text)
    if not date_match:
        raise CocaColaParseError("Could not find 'Date' in PDF header.")
    po_date = _reformat_date(date_match.group(1))

    # ── Line items ───────────────────────────────────────────────────────────
    # Confirmed raw line from PDF:
    # "50 410-005-755 LBL OPP COCACOLA 2.0L 3,000,000 PC Multan 10.05.2026 702,27 PKR 1.000"
    # followed by ".00" on the next line (PDF wraps the quantity's decimal part)

    # Strip PDF line-wrap artifacts: quantity digits wrap to next line as ".00" or "0"
    # e.g. "1,080,000\n.00\nPC" and "800,000.0\n0\nPC" both become a single clean line
    clean_text = re.sub(r'\n(\.00|0)\n', '\n', text)

    item_pattern = re.compile(
        r'^\s*\d+\s+'                           # line number
        r'(\d[\d\-]+)\s+'                       # client_code e.g. 410-005-755
        r'(.+?)\s+'                             # description (non-greedy)
        r'([\d,]+(?:\.\d+)?)\s+'                # quantity e.g. 3,000,000 or 800,000.0
        r'(PC|KG|M)\s+'                         # unit
        r'(\S+)\s+'                             # location e.g. Multan
        r'(\d{2}\.\d{2}\.\d{4})\s+'            # delivery date
        r'([\d.,]+)\s+PKR\s+'                   # price e.g. 702,27 or 4.663,36
        r'([\d.]+)',                            # unit qty e.g. 1.000
        re.MULTILINE | re.IGNORECASE
    )

    items = []
    for m in item_pattern.finditer(clean_text):
        client_code  = m.group(1).strip()
        description  = m.group(2).strip()
        qty_raw      = m.group(3).strip()
        unit         = m.group(4).strip()
        location     = m.group(5).strip()
        dlv_raw      = m.group(6).strip()
        price_raw    = m.group(7).strip()
        unit_qty_raw = m.group(8).strip()

        try:
            quantity_value = _parse_quantity(qty_raw)
        except Exception:
            raise CocaColaParseError(f"Could not parse quantity '{qty_raw}'")

        try:
            price    = _parse_price(price_raw)
            unit_qty = float(unit_qty_raw.replace('.', ''))  # 1.000 -> 1000
            rate_value = round(price / unit_qty, 5)
        except Exception:
            raise CocaColaParseError(f"Could not parse price '{price_raw}' / unit_qty '{unit_qty_raw}'")

        items.append({
            "po_number":      po_number,
            "po_date":        po_date,
            "client_code":    client_code,
            "description":    description,
            "quantity_value": quantity_value,
            "delivery_date":  _reformat_date(dlv_raw),
            "rate_value":     rate_value,
            "unit":           unit,
            "location":       location,
        })

    if not items:
        raise CocaColaParseError(
            "No line items found. PDF format may have changed.\n"
            f"Extracted text preview:\n{text[:500]}"
        )

    return items


if __name__ == "__main__":
    import sys, json
    path = sys.argv[1] if len(sys.argv) > 1 else "4500813090.pdf"
    try:
        results = parse(path)
        print(f"Parsed {len(results)} line item(s):\n")
        print(json.dumps(results, indent=2))
    except CocaColaParseError as e:
        print(f"PARSE ERROR: {e}")