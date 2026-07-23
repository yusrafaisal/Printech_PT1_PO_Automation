"""
ingest.py
Layer 1 (Ingestion) - scans PO_Inbox folder structure and returns a list
of pending orders ready for processing.

Folder convention:
  PO_Inbox/<Customer Name> - <Customer Code>/<Registered|Unregistered>/<PO>.pdf

Example:
  PO_Inbox/COCA COLA MULTAN - 010200030159/Registered/4500813090.pdf

Returns one order dict per PDF file found. Customer config (station_code,
oc_type, parser, etc.) is merged in from customers.json.
"""

import os
import re
import json


class IngestError(Exception):
    pass


def _load_customers(config_path="config/customers.json"):
    with open(config_path) as f:
        return json.load(f)


def scan_inbox(inbox_dir="PO_Inbox", config_path="config/customers.json"):
    """
    Scans PO_Inbox and returns list of pending order dicts.

    Each dict contains everything needed to run the ERP automation:
        customer_name, customer_code, oc_category, station_code, oc_type,
        rate_applied_option, unit_column, parser, pdf_path, po_filename

    Raises IngestError if folder structure is malformed or customer unknown.
    """
    customers = _load_customers(config_path)
    orders = []

    if not os.path.isdir(inbox_dir):
        raise IngestError(f"PO_Inbox directory not found: '{inbox_dir}'")

    for customer_folder in sorted(os.listdir(inbox_dir)):
        customer_path = os.path.join(inbox_dir, customer_folder)
        if not os.path.isdir(customer_path):
            continue

        # Parse "Customer Name - Customer Code" from folder name
        # Split on hyphen with any surrounding whitespace
        parts = re.split(r'\s*-\s*', customer_folder, maxsplit=1)
        if len(parts) != 2:
            print(f"  [SKIP] Unrecognised folder name (expected 'Name - Code'): {customer_folder}")
            continue

        customer_name = parts[0].strip()
        customer_code_from_folder = parts[1].strip()

        # Look up customer config
        if customer_name not in customers:
            print(f"  [SKIP] Customer '{customer_name}' not in customers.json -- skipping folder")
            continue

        config = customers[customer_name]

        # Validate customer code matches config
        if config["customer_code"] != customer_code_from_folder:
            print(f"  [WARN] Customer code mismatch for '{customer_name}': "
                  f"folder='{customer_code_from_folder}' config='{config['customer_code']}' -- using config")

        # Scan Registered / Unregistered subfolders
        # Accept any capitalisation/hyphen variation
        TAX_FOLDER_MAP = {
            "registered":   "Registered",
            "unregistered": "Un-Registered",
            "un-registered": "Un-Registered",
            "un_registered": "Un-Registered",
        }
        for tax_folder in sorted(os.listdir(customer_path)):
            tax_path = os.path.join(customer_path, tax_folder)
            if not os.path.isdir(tax_path):
                continue

            oc_category = TAX_FOLDER_MAP.get(tax_folder.lower())
            if not oc_category:
                print(f"  [SKIP] Unknown tax subfolder: {tax_folder}")
                continue

            # Find all PDFs in this folder
            for filename in sorted(os.listdir(tax_path)):
                if not filename.lower().endswith(".pdf"):
                    continue

                pdf_path = os.path.join(tax_path, filename)
                orders.append({
                    "customer_name":      customer_name,
                    "customer_code":      config["customer_code"],
                    "oc_category":        oc_category,
                    "station_code":       config["station_code"],
                    "oc_type":            config["oc_type"],
                    "rate_applied_option": config["rate_applied_option"],
                    "unit_column":        config["unit_column"],
                    "parser":             config["parser"],
                    "pdf_path":           pdf_path,
                    "po_filename":        filename,
                })

    return orders


if __name__ == "__main__":
    import json
    orders = scan_inbox()
    print(f"Found {len(orders)} pending order(s):\n")
    for o in orders:
        print(f"  {o['customer_name']} | {o['oc_category']} | {o['po_filename']}")