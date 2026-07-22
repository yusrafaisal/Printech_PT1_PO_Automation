"""
orchestrator.py
Layer 5 (Orchestrator) - ties all layers together into one automated flow.

Flow per PDF:
  1. Ingest: scan PO_Inbox for pending PDFs
  2. Parse: extract order data from PDF (customer-specific parser)
  3. ERP: connect, clear+new, fill top section, fill each item row
     - Pauses after each item row for human review
  4. Stop before Save -- human reviews and clicks Save manually
  5. Move PDF to Done/ or Failed/ folder

Run from project root:
    C:\\PyPortable\\python.exe orchestrator.py
"""

import os
import sys
import json
import shutil
import importlib

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from ingest import scan_inbox, IngestError
from erp_driver import window_control, field_filler, grid_filler, item_picker


INBOX_DIR      = "PO_Inbox"
CONFIG_PATH    = "config/customers.json"
FIELD_MAP_PATH = "config/erp_field_map.json"
GRID_MAP_PATH  = "config/grid_layout.json"


def _load_parser(parser_name):
    """Dynamically load the right parser module from parsers/."""
    try:
        mod = importlib.import_module(f"parsers.{parser_name}")
        return mod
    except ImportError as e:
        raise RuntimeError(f"Parser 'parsers/{parser_name}.py' not found: {e}")


def _move_pdf(pdf_path, status):
    """
    Move processed PDF to Done/ or Failed/ subfolder inside its tax folder.
    e.g. PO_Inbox/COCA COLA MULTAN - .../Registered/Done/4500813090.pdf
    """
    folder = os.path.dirname(pdf_path)
    dest_dir = os.path.join(folder, status)
    os.makedirs(dest_dir, exist_ok=True)
    dest = os.path.join(dest_dir, os.path.basename(pdf_path))
    shutil.move(pdf_path, dest)
    print(f"  PDF moved to {status}/")


def _pause(msg):
    input(f"\n>>> {msg}\n>>> Press Enter to continue...")


def process_order(win, field_map, grid_layout, order, items):
    """
    Fill one complete order in the ERP.
    `order`  : dict from ingest (customer_code, oc_category, etc.)
    `items`  : list of dicts from parser (one per line item)
    """
    # All items in one PO share the same header fields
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

    # Clear + New
    print("  Starting new order (Clear + New)...")
    window_control.start_new_order(win, field_map)

    # Fill top section
    print("  Filling top section...")
    field_filler.fill_top_section(win, field_map, grid_layout, order_data)
    print(f"    Customer: {order['customer_name']} ({order['customer_code']})")
    print(f"    PO#: {first['po_number']}  Date: {first['po_date']}")
    print(f"    Delivery: {first['delivery_date']}")

    # Fill item rows
    for i, item in enumerate(items):
        row_number = i + 1
        print(f"\n  Row {row_number}: {item['client_code']} — {item['description']}")
        print(f"    Qty: {item['quantity_value']:,}  Rate: {item['rate_value']}")

        # Open item picker and select item
        item_picker.pick_item(
            win, grid_layout,
            row_number=row_number,
            client_code=item["client_code"]
        )

        # Fill rate applied, quantity, rate
        grid_filler.fill_item_row(
            win, grid_layout,
            row_number=row_number,
            rate_applied_option=order["rate_applied_option"],
            unit_column=order["unit_column"],
            quantity_value=item["quantity_value"],
            rate_value=item["rate_value"],
        )

        # Fill Schedule Date box (row 1 only -- reads Kgs from item grid)
        if row_number == 1:
            print("  Filling Schedule Date box row 1...")
            grid_filler.fill_schedule_date_row1(win, item["quantity_value"])

        print(f"  Row {row_number} filled.")

        # Pause after each row for human review
        if i < len(items) - 1:
            _pause(f"Check row {row_number} on screen. Press Enter to fill row {row_number + 1}...")

    print(f"\n  All {len(items)} row(s) filled.")
    print("  *** REVIEW THE FORM AND CLICK SAVE MANUALLY ***")
    _pause("Press Enter AFTER you have saved (or discarded) this order...")


def run():
    # Load configs
    with open(FIELD_MAP_PATH) as f:
        field_map = json.load(f)
    with open(GRID_MAP_PATH) as f:
        grid_layout = json.load(f)

    # Scan inbox
    print("=== Scanning PO_Inbox ===")
    try:
        orders = scan_inbox(INBOX_DIR, CONFIG_PATH)
    except IngestError as e:
        print(f"INGEST ERROR: {e}")
        sys.exit(1)

    if not orders:
        print("No pending PDFs found in PO_Inbox. Nothing to do.")
        sys.exit(0)

    print(f"Found {len(orders)} pending order(s).")

    # Connect to ERP once for all orders
    print("\n=== Connecting to PT-1_Sales ===")
    try:
        app, win = window_control.connect()
        window_control.enforce_known_window_state(win)
        print("Connected and maximized.")
    except window_control.ERPWindowError as e:
        print(f"ERP CONNECTION ERROR: {e}")
        sys.exit(1)

    # Process each order
    for idx, order in enumerate(orders):
        print(f"\n{'='*60}")
        print(f"Order {idx+1}/{len(orders)}: {order['po_filename']}")
        print(f"  Customer : {order['customer_name']} ({order['customer_code']})")
        print(f"  Category : {order['oc_category']}")
        print(f"{'='*60}")

        # Parse PDF
        print("  Parsing PDF...")
        try:
            parser = _load_parser(order["parser"])
            items = parser.parse(order["pdf_path"])
            print(f"  Parsed {len(items)} line item(s).")
        except Exception as e:
            print(f"  PARSE ERROR: {e}")
            print("  Skipping this PDF -- moving to Failed/")
            _move_pdf(order["pdf_path"], "Failed")
            continue

        # Fill ERP
        try:
            process_order(win, field_map, grid_layout, order, items)
            _move_pdf(order["pdf_path"], "Done")
        except Exception as e:
            print(f"  ERP ERROR: {e}")
            print("  Moving PDF to Failed/")
            _move_pdf(order["pdf_path"], "Failed")
            continue

    print(f"\n{'='*60}")
    print("All orders processed.")


if __name__ == "__main__":
    run()