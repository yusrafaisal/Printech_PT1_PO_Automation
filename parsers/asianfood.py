"""
Parser for Mayfair / Asian Food Industries Ltd. purchase orders.

PDF structure:
- 6 pages; pages 1-4 contain line item tables, pages 5-6 are summary/T&Cs.
- Each page has 2 tables: header info (table 0) and line items (table 1).
- Column indices in line item table:
    0  Sr. #.
    1  Material No / PR No.  (Material No on first line, PR No on second — split by \n)
    2  Material Description  (first line is item name, subsequent lines are specs)
    3  UOM
    4  Qty
    5  Rate
    6  None (merged cell artefact)
    7  Amount
    8  GST (e.g. "18.00 %\n83,700.00")
    9  None
    10 Amount in PKR
- Rows where Sr.# is empty/blank are page-carry-over description rows — skipped.
- All items are KG.
- Delivery Date is embedded in the Material Description field, not a standalone column.
- No delivery location field.

Standalone test:
    python parsers/asianfood.py "PO_Inbox/To Do/MAYFAIR/Registered/Ptech_100960.pdf"
"""

import re
import sys
import pdfplumber


# ── helpers ──────────────────────────────────────────────────────────────────

def _parse_number(text: str) -> float:
    """Strip commas (thousands separator) and cast to float."""
    if not text:
        return 0.0
    return float(text.replace(",", "").strip())


def _extract_delivery_date(description: str) -> str:
    """Pull 'Delivery Date: DD.MM.YYYY' from the description text."""
    m = re.search(r"Delivery Date[:\s]+(\d{2}\.\d{2}\.\d{4})", description)
    if m:
        # convert DD.MM.YYYY → DD/MM/YYYY
        return m.group(1).replace(".", "/")
    return ""


# ── main parse function ───────────────────────────────────────────────────────

def parse(pdf_path: str) -> list[dict]:
    results = []

    with pdfplumber.open(pdf_path) as pdf:
        # ── header: grab PO# and date from page 1 ───────────────────────────
        header_table = pdf.pages[0].extract_tables()[0]
        po_number = ""
        po_date = ""
        for row in header_table:
            for cell in row:
                if not cell:
                    continue
                m = re.search(r"Purchase Order #.*?(\d{10,})", cell, re.DOTALL)
                if m:
                    po_number = m.group(1).strip()
                m2 = re.search(r"PO Date[:\s]+(\d{2}\.\d{2}\.\d{4})", cell)
                if m2:
                    po_date = m2.group(1).replace(".", "/")

        # fallback: search raw text of page 1
        if not po_number or not po_date:
            text = pdf.pages[0].extract_text() or ""
            if not po_number:
                m = re.search(r"Purchase Order #[:\s]*(\d+)", text)
                if m:
                    po_number = m.group(1).strip()
            if not po_date:
                m = re.search(r"PO Date[:\s]*(\d{2}\.\d{2}\.\d{4})", text)
                if m:
                    po_date = m.group(1).replace(".", "/")

        # ── line items: pages 1–4 (stop before summary/T&C pages) ───────────
        # Collect all delivery dates from spillover rows too, so we can fill
        # in gaps caused by page-break truncation of descriptions.
        all_delivery_dates = []
        for page in pdf.pages[:4]:
            full_text = page.extract_text() or ""
            for m in re.finditer(r"Delivery Date[:\s]+(\d{2}\.\d{2}\.\d{4})", full_text):
                d = m.group(1).replace(".", "/")
                if d not in all_delivery_dates:
                    all_delivery_dates.append(d)
        # Most common date used as the fallback
        fallback_delivery_date = all_delivery_dates[0] if all_delivery_dates else ""

        for page in pdf.pages[:4]:
            tables = page.extract_tables()
            if len(tables) < 2:
                continue
            item_table = tables[1]

            for row in item_table:
                # skip header row and blank/spillover rows
                sr = (row[0] or "").strip()
                if not sr or not sr.isdigit():
                    continue

                # Material No is the first line of col 1; PR No is the second
                mat_cell = (row[1] or "").strip()
                mat_parts = mat_cell.split("\n")
                client_code = mat_parts[0].strip() if mat_parts else ""

                description_raw = (row[2] or "").strip()
                # first line of description is the item name
                desc_lines = description_raw.split("\n")
                description = desc_lines[0].strip()

                uom = (row[3] or "KG").strip()
                qty_str = (row[4] or "0").strip()
                rate_str = (row[5] or "0").strip()

                quantity_value = _parse_number(qty_str)
                rate_value = _parse_number(rate_str)

                delivery_date = _extract_delivery_date(description_raw) or fallback_delivery_date

                results.append({
                    "po_number":      po_number,
                    "po_date":        po_date,
                    "client_code":    client_code,
                    "description":    description,
                    "quantity_value": quantity_value,
                    "delivery_date":  delivery_date,
                    "rate_value":     rate_value,
                    "unit":           "KG" if uom.upper() in ("KG", "KGS") else uom.upper(),
                    "remarks":        "",
                    "location":       "",
                })

    return results


# ── standalone test ───────────────────────────────────────────────────────────

if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Usage: python parsers/asianfood.py <path_to_pdf>")
        sys.exit(1)

    items = parse(sys.argv[1])
    print(f"\nParsed {len(items)} line items:\n")
    for i, item in enumerate(items, 1):
        print(
            f"  {i:>2}. [{item['client_code']}] {item['description'][:50]}"
            f"  qty={item['quantity_value']}  rate={item['rate_value']}"
            f"  del={item['delivery_date']}"
        )
    print(f"\nPO#: {items[0]['po_number']}  PO Date: {items[0]['po_date']}")