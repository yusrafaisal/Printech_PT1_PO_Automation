"""
orchestrator.py
Layer 5 (Orchestrator) - ties all layers together into one automated flow.

Usage:
    C:\\PyPortable\\python.exe orchestrator.py --server unofficial
    C:\\PyPortable\\python.exe orchestrator.py --server official

Flow per PDF:
  1. Ingest: scan PO_Inbox for pending PDFs
  2. Parse: extract order data from PDF (customer-specific parser)
  3. ERP: connect, clear+new, fill top section, fill each item row
     - Pauses after each item row for human review
  4. Stop before Save -- human reviews and clicks Save manually
  5. Move PDF to Done/ or Failed/ folder
"""

import os
import sys
import json
import shutil
import argparse
import importlib

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from ingest import scan_inbox, IngestError
from erp_driver import window_control, field_filler, grid_filler, item_picker


INBOX_DIR      = "PO_Inbox"
CONFIG_PATH    = "config/customers.json"
FIELD_MAP_PATHS = {
    "unofficial": "config/erp_field_map.json",
    "official":   "config/erp_field_map_official.json",
}

GRID_LAYOUT_PATHS = {
    "unofficial": "config/grid_layout_unofficial.json",
    "official":   "config/grid_layout_official.json",
}


def _load_parser(parser_name):
    try:
        return importlib.import_module(f"parsers.{parser_name}")
    except ImportError as e:
        raise RuntimeError(f"Parser 'parsers/{parser_name}.py' not found: {e}")


def _move_pdf(pdf_path, status):
    folder = os.path.dirname(pdf_path)
    dest_dir = os.path.join(folder, status)
    os.makedirs(dest_dir, exist_ok=True)
    dest = os.path.join(dest_dir, os.path.basename(pdf_path))
    shutil.move(pdf_path, dest)
    print(f"  PDF moved to {status}/")


def _pause(msg):
    input(f"\n>>> {msg}\n>>> Press Enter to continue...")


def process_order(win, field_map, grid_layout, order, items, server):
    first = items[0]

    order_data = {
        "oc_category":        order["oc_category"],
        "oc_type":            order["oc_type"],
        "station_code":       order["station_code"],
        "customer_code":      order["customer_code"],
        "customer_po_number": first["po_number"],
        "delivery_date":      first["delivery_date"],
        "customer_po_date":   first["po_date"],
    }

    print("  Starting new order (Clear + New)...")
    window_control.start_new_order(win, field_map)

    print("  Filling top section...")
    field_filler.fill_top_section(win, field_map, grid_layout, order_data, server)
    print(f"    Customer: {order['customer_name']} ({order['customer_code']})")
    print(f"    PO#: {first['po_number']}  Date: {first['po_date']}")
    print(f"    Delivery: {first['delivery_date']}")

    for i, item in enumerate(items):
        row_number = i + 1
        print(f"\n  Row {row_number}: {item['client_code']} — {item['description']}")
        print(f"    Qty: {item['quantity_value']:,}  Rate: {item['rate_value']}")

        item_picker.pick_item(
            win, grid_layout,
            row_number=row_number,
            client_code=item["client_code"]
        )

        grid_filler.fill_item_row(
            win, grid_layout,
            row_number=row_number,
            rate_applied_option=order["rate_applied_option"],
            unit_column=order["unit_column"],
            quantity_value=item["quantity_value"],
            rate_value=item["rate_value"],
        )

        if row_number == 1:
            print("  Filling Schedule Date box row 1...")
            grid_filler.fill_schedule_date_row1(win, grid_layout, item["quantity_value"])

        print(f"  Row {row_number} filled.")

        if i < len(items) - 1:
            _pause(f"Check row {row_number}. Press Enter to fill row {row_number + 1}...")

    print(f"\n  All {len(items)} row(s) filled.")
    print("  *** REVIEW THE FORM AND CLICK SAVE MANUALLY ***")
    _pause("Press Enter AFTER you have saved (or discarded) this order...")


def run(server):
    field_map_path = FIELD_MAP_PATHS[server]
    with open(field_map_path) as f:
        field_map = json.load(f)

    grid_layout_path = GRID_LAYOUT_PATHS[server]
    with open(grid_layout_path) as f:
        grid_layout = json.load(f)

    print(f"=== Scanning PO_Inbox [{server} server] ===")
    try:
        orders = scan_inbox(INBOX_DIR, CONFIG_PATH)
    except IngestError as e:
        print(f"INGEST ERROR: {e}")
        sys.exit(1)

    if not orders:
        print("No pending PDFs found in PO_Inbox. Nothing to do.")
        sys.exit(0)

    print(f"Found {len(orders)} pending order(s).")

    print(f"\n=== Connecting to ERP [{server}] ===")
    try:
        app, win = window_control.connect(server)
        window_control.enforce_known_window_state(win)
        print("Connected and maximized.")
    except window_control.ERPWindowError as e:
        print(f"ERP CONNECTION ERROR: {e}")
        sys.exit(1)

    for idx, order in enumerate(orders):
        print(f"\n{'='*60}")
        print(f"Order {idx+1}/{len(orders)}: {order['po_filename']}")
        print(f"  Customer : {order['customer_name']} ({order['customer_code']})")
        print(f"  Category : {order['oc_category']}")
        print(f"{'='*60}")

        print("  Parsing PDF...")
        try:
            parser = _load_parser(order["parser"])
            items = parser.parse(order["pdf_path"])
            print(f"  Parsed {len(items)} line item(s).")
        except Exception as e:
            print(f"  PARSE ERROR: {e}")
            _move_pdf(order["pdf_path"], "Failed")
            continue

        try:
            process_order(win, field_map, grid_layout, order, items, server)
            _move_pdf(order["pdf_path"], "Done")
        except Exception as e:
            print(f"  ERP ERROR: {e}")
            _move_pdf(order["pdf_path"], "Failed")
            continue

    print(f"\n{'='*60}")
    print("All orders processed.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--server",
        choices=["unofficial", "official"],
        default="unofficial",
        help="Which ERP server to connect to (default: unofficial)"
    )
    args = parser.parse_args()
    run(args.server)