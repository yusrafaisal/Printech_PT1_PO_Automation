"""
ingest.py — Layer 1.
Scans PO_Inbox for PDFs, Excel files, and images matching the given tax_status subfolder.
Returns list of dicts ready for parsing.

Folder convention:
  PO_Inbox/To Do/<Customer Name>/Registered/<file>.pdf   (or .xlsx / .jpg / .jpeg / .png)
  PO_Inbox/To Do/<Customer Name>/Unregistered/<file>.pdf (or .xlsx / .jpg / .jpeg / .png)

Excel files (.xlsx) are only supported for customers in CUSTOMER_EXCEL_PARSER_MAP.
Image files (.jpg/.jpeg/.png) are only supported for customers in CUSTOMER_IMAGE_PARSER_MAP.
All other customers use PDF only.
"""

import os
import re

# Maps customer folder name → PDF parser module name
CUSTOMER_PARSER_MAP = {
    "COCA COLA":                     "cocacola",
    "NATIONAL FOODS":                "nationalfoods",
    "ASIAN FOOD":                    "asianfood",
    "DANPAK":                        "danpak",
    "CANDYLAND":                     "candyland",
    "CONTINENTAL BISCUITS":          "continentalbiscuits",
    "ENGLISH BISCUIT MANUFACTURERS": "ebm",
    "COLGATE PALMOLIVE":             "colgate",
    "VITAL PRODUCTS":                "vitalproducts",
    "HUDSON PHARMA": "hudsonpharma",
    "HAMDARD": "hamdard",
    "RASUL FLOUR MILLS": "rasul",
    # add more: "SOME CUSTOMER": "somecustomer"
}

# Maps customer folder name → Excel parser module name (only where supported)
CUSTOMER_EXCEL_PARSER_MAP = {
    "COCA COLA": "cocacola_excel",
    "TAPAL TEA": "tapal",
}

# Maps customer folder name → Image parser module name (only where supported)
CUSTOMER_IMAGE_PARSER_MAP = {
    "MEZAN TEA": "mezan",
    "FM FOODS": "fmfoods",
}

IMAGE_EXTENSIONS = (".jpg", ".jpeg", ".png")


def _resolve_parser(customer_name: str, parser_map: dict) -> str:
    """Match customer folder name to parser. Returns parser name or raises."""
    name_up = customer_name.strip().upper()
    if name_up in parser_map:
        return parser_map[name_up]
    for key, parser in parser_map.items():
        if key in name_up or name_up in key:
            return parser
    raise ValueError(f"No parser found for customer: '{customer_name}'")


def scan(po_inbox: str, tax_status: str) -> list[dict]:
    """
    tax_status: "Registered" | "Unregistered"
    Returns list of:
        {file_path, customer_name, customer_code, parser}
    Skips Completed/ and Failed/ subfolders.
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

        parts = re.split(r'\s*-\s*', customer_folder, maxsplit=1)
        customer_name = parts[0].strip()
        customer_code = parts[1].strip() if len(parts) == 2 else ""

        tax_folder = os.path.join(customer_path, tax_status)
        if not os.path.isdir(tax_folder):
            continue

        for fname in os.listdir(tax_folder):
            fpath = os.path.join(tax_folder, fname)
            flower = fname.lower()

            if flower.endswith(".pdf"):
                try:
                    parser = _resolve_parser(customer_name, CUSTOMER_PARSER_MAP)
                except ValueError as e:
                    print(f"[ingest] SKIP {fname}: {e}")
                    continue
                results.append({
                    "file_path":     fpath,
                    "customer_name": customer_name,
                    "customer_code": customer_code,
                    "parser":        parser,
                })

            elif flower.endswith(".xlsx"):
                try:
                    parser = _resolve_parser(customer_name, CUSTOMER_EXCEL_PARSER_MAP)
                except ValueError:
                    print(f"[ingest] SKIP {fname}: no Excel parser for '{customer_name}'")
                    continue
                results.append({
                    "file_path":     fpath,
                    "customer_name": customer_name,
                    "customer_code": customer_code,
                    "parser":        parser,
                })

            elif any(flower.endswith(ext) for ext in IMAGE_EXTENSIONS):
                try:
                    parser = _resolve_parser(customer_name, CUSTOMER_IMAGE_PARSER_MAP)
                except ValueError:
                    print(f"[ingest] SKIP {fname}: no image parser for '{customer_name}'")
                    continue
                results.append({
                    "file_path":     fpath,
                    "customer_name": customer_name,
                    "customer_code": customer_code,
                    "parser":        parser,
                })

    return results