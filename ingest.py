"""
ingest.py — Layer 1.
Scans PO_Inbox for PDFs matching the given tax_status subfolder.
Returns list of dicts ready for parsing.

Folder convention:
  PO_Inbox/<Customer Name> - <Customer Code>/Registered/<file>.pdf
  PO_Inbox/<Customer Name> - <Customer Code>/Unregistered/<file>.pdf
"""

import os
import re

# maps customer folder name to parser module name
# extend this as new customers are added
CUSTOMER_PARSER_MAP = {
    "COCA COLA": "cocacola",
    "NATIONAL FOODS": "nationalfoods",
    # add more: "SOME CUSTOMER": "somecustomer"
}


def _resolve_parser(customer_name: str) -> str:
    """Match customer folder name to parser. Returns parser name or raises."""
    name_up = customer_name.strip().upper()
    # exact match first
    if name_up in CUSTOMER_PARSER_MAP:
        return CUSTOMER_PARSER_MAP[name_up]
    # partial match fallback
    for key, parser in CUSTOMER_PARSER_MAP.items():
        if key in name_up or name_up in key:
            return parser
    raise ValueError(f"No parser found for customer: '{customer_name}'")


def scan(po_inbox: str, tax_status: str) -> list[dict]:
    """
    tax_status: "Registered" | "Unregistered"
    Returns list of:
        {pdf_path, customer_name, customer_code, parser}
    Skips Done/ and Failed/ subfolders.
    """
    results = []

    if not os.path.isdir(po_inbox):
        print(f"[ingest] PO_Inbox not found: {po_inbox}")
        return results

    todo_dir = os.path.join(po_inbox, "To Do")
    if not os.path.isdir(todo_dir):
        print(f"[ingest] 'To Do' folder not found: {todo_dir}")
        return results

    for customer_folder in os.listdir(todo_dir):
        customer_path = os.path.join(todo_dir, customer_folder)
        if not os.path.isdir(customer_path):
            continue

        # parse "Customer Name - CustomerCode" from folder name
        parts = re.split(r'\s*-\s*', customer_folder, maxsplit=1)
        customer_name = parts[0].strip()
        customer_code = parts[1].strip() if len(parts) == 2 else ""

        # find the matching tax_status subfolder
        tax_folder = os.path.join(customer_path, tax_status)
        if not os.path.isdir(tax_folder):
            continue

        try:
            parser = _resolve_parser(customer_name)
        except ValueError as e:
            print(f"[ingest] SKIP {customer_folder}: {e}")
            continue

        for fname in os.listdir(tax_folder):
            if not fname.lower().endswith(".pdf"):
                continue
            pdf_path = os.path.join(tax_folder, fname)
            results.append({
                "pdf_path":      pdf_path,
                "customer_name": customer_name,
                "customer_code": customer_code,
                "parser":        parser,
            })

    return results