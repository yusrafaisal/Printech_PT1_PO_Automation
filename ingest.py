"""
ingest.py
Layer 1 (Ingestion) - scans PO_Inbox folder structure and returns a list
of pending orders ready for processing.

Folder convention (standard customers):
  PO_Inbox/<Customer Name> - <Customer Code>/<Registered|Unregistered>/<PO>.pdf

Folder convention (location-map customers like COCA COLA):
  PO_Inbox/COCA COLA/<Registered|Unregistered>/<PO>.pdf
  (no customer code in folder name; code is resolved per line item at runtime)
"""

import os
import re
import json


class IngestError(Exception):
    pass


def _load_customers(config_path="config/customers.json"):
    with open(config_path) as f:
        return json.load(f)


def scan_inbox(inbox_dir="PO_Inbox", config_path="config/customers.json", server="unofficial"):
    customers = _load_customers(config_path)
    orders = []

    if not os.path.isdir(inbox_dir):
        raise IngestError(f"PO_Inbox directory not found: '{inbox_dir}'")

    # official server -> Registered folder only
    # unofficial server -> Un-Registered folder only
    SERVER_FOLDER = {
        "official":   "Registered",
        "unofficial": "Un-Registered",
    }
    TAX_FOLDER_MAP = {
        "registered":    "Registered",
        "unregistered":  "Un-Registered",
        "un-registered": "Un-Registered",
        "un_registered": "Un-Registered",
    }
    allowed_category = SERVER_FOLDER.get(server, "Registered")

    for customer_folder in sorted(os.listdir(inbox_dir)):
        customer_path = os.path.join(inbox_dir, customer_folder)
        if not os.path.isdir(customer_path):
            continue

        # Try location-map style first (exact match on folder name)
        if customer_folder in customers and customers[customer_folder].get("uses_location_map"):
            customer_name = customer_folder
            config = customers[customer_name]
            customer_code_from_folder = None  # resolved per item at runtime
        else:
            # Standard style: "Customer Name - Customer Code"
            parts = re.split(r'\s*-\s*', customer_folder, maxsplit=1)
            if len(parts) != 2:
                print(f"  [SKIP] Unrecognised folder name: {customer_folder}")
                continue

            customer_name = parts[0].strip()
            customer_code_from_folder = parts[1].strip()

            if customer_name not in customers:
                print(f"  [SKIP] Customer '{customer_name}' not in customers.json")
                continue

            config = customers[customer_name]

            if not config.get("uses_location_map") and config.get("customer_code") != customer_code_from_folder:
                print(f"  [WARN] Customer code mismatch for '{customer_name}': "
                      f"folder='{customer_code_from_folder}' config='{config['customer_code']}' -- using config")

        for tax_folder in sorted(os.listdir(customer_path)):
            tax_path = os.path.join(customer_path, tax_folder)
            if not os.path.isdir(tax_path):
                continue

            oc_category = TAX_FOLDER_MAP.get(tax_folder.lower())
            if not oc_category:
                print(f"  [SKIP] Unknown tax subfolder: {tax_folder}")
                continue
            if oc_category != allowed_category:
                continue  # wrong server -- skip this subfolder

            for filename in sorted(os.listdir(tax_path)):
                if not filename.lower().endswith(".pdf"):
                    continue

                pdf_path = os.path.join(tax_path, filename)

                order = {
                    "customer_name":       customer_name,
                    "oc_category":         oc_category,
                    "oc_type":             config["oc_type"],
                    "rate_applied_option": config["rate_applied_option"],
                    "unit_column":         config["unit_column"],
                    "parser":              config["parser"],
                    "uses_location_map":   config.get("uses_location_map", False),
                    "pdf_path":            pdf_path,
                    "po_filename":         filename,
                }

                if config.get("uses_location_map"):
                    order["location_map_config"] = config["location_map_config"]
                else:
                    order["customer_code"] = config["customer_code"]
                    order["station_code"]  = config["station_code"]

                orders.append(order)

    return orders


if __name__ == "__main__":
    orders = scan_inbox()
    print(f"Found {len(orders)} pending order(s):\n")
    for o in orders:
        print(f"  {o['customer_name']} | {o['oc_category']} | {o['po_filename']}")