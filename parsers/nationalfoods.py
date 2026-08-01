"""
Parser for National Foods Limited POs.

PDF format:
- PO date: "DD-Mon-YYYY" text format in header
- Delivery date: per row, already DD/MM/YYYY
- Unit Price: direct rate per KG (no division needed)
- Numbers: quantity uses period as decimal (500.00), price uses comma as thousands (1,100)
- Repeated header row per item — filtered out by S.No pattern check
- Delivery Location → goes into remarks field
"""

import re
import sys
import json
import pdfplumber
from datetime import datetime


def parse(pdf_path: str) -> list[dict]:
    with pdfplumber.open(pdf_path) as pdf:
        full_text = "\n".join(page.extract_text() or "" for page in pdf.pages)
        all_tables = []
        for page in pdf.pages:
            tables = page.extract_tables()
            if tables:
                all_tables.extend(tables)

    # PO number
    po_match = re.search(r'PO No[.\s]+(\d+)', full_text)
    po_number = po_match.group(1).strip() if po_match else ""

    # PO date: "09-Jul-2026" → "09/07/2026"
    date_match = re.search(r'PO Date[:\s]+(\d{2}-\w{3}-\d{4})', full_text)
    po_date = ""
    if date_match:
        try:
            po_date = datetime.strptime(date_match.group(1), "%d-%b-%Y").strftime("%d/%m/%Y")
        except ValueError:
            po_date = date_match.group(1)

    # Delivery location extracted per-row from table (row[4]), set below
    delivery_location = ""

    # Parse line items
    SKIP_FIRST_CELL = {"S.No", "Material", "GROSS PRICE", "GRAND TOTAL", ""}
    items = []

    for table in all_tables:
        for row in table:
            if row is None:
                continue
            row = [c.strip() if c else "" for c in row]
            if not row:
                continue
            # skip header/summary rows
            if row[0] in SKIP_FIRST_CELL:
                continue
            # must be numeric S.No like "00010"
            if not re.match(r'^\d+$', row[0]):
                continue

            try:
                # Columns: S.No(0) | Material(1) | Description(2) | DeliveryDate(3) | DeliveryLocation(4) | None(5) | Quantity(6) | UoM(7) | UnitPrice(8) | GrossPrice(9)
                client_code    = row[1].strip()
                description    = row[2].strip()
                delivery_date  = row[3].strip()      # already DD/MM/YYYY
                remarks        = row[4].strip() if row[4] else ""

                # quantity: period = decimal separator (500.00 → 500.0)
                qty_str = row[6].replace(",", "")
                quantity_value = float(qty_str)

                # unit price: comma = thousands separator (1,100 → 1100)
                rate_str = row[8].replace(",", "")
                rate_value = float(rate_str)

                items.append({
                    "po_number":      po_number,
                    "po_date":        po_date,
                    "client_code":    client_code,
                    "description":    description,
                    "quantity_value": quantity_value,
                    "delivery_date":  delivery_date,
                    "rate_value":     rate_value,
                    "remarks":        remarks,
                })

            except (IndexError, ValueError):
                continue

    return items


if __name__ == "__main__":
    results = parse(sys.argv[1])
    print(json.dumps(results, indent=2))