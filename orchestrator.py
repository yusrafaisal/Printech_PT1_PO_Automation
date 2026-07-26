"""
orchestrator.py
Layer 5 (Orchestrator) - ties all layers together into one automated flow.

Usage:
    C:\\PyPortable\\python.exe orchestrator.py --server unofficial
    C:\\PyPortable\\python.exe orchestrator.py --server official

Flow per PDF:
  - For standard customers: one OC per PDF (all items go into grid rows)
  - For location-map customers (e.g. COCA COLA): one OC per line item,
    customer code resolved from location column via cocacola_location_map.json
    Each OC pauses for human save before moving to the next item.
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
    shutil.move(pdf_path, os.path.join(dest_dir, os.path.basename(pdf_path)))
    print(f"  PDF moved to {status}/")


def _pause(msg):
    input(f"\n>>> {msg}\n>>> Press Enter to continue...")


def _fill_single_oc(win, field_map, grid_layout, order_data, item, order, server):
    """Fill header + row 1 for one line item. Does not save."""
    window_control.focus_erp(win)   # always re-focus before touching ERP
    window_control.start_new_order(win, field_map)
    field_filler.fill_top_section(win, field_map, grid_layout, order_data, server)

    print(f"    Customer : {order_data['customer_code']} | Location: {item.get('location', '-')}")
    print(f"    PO#: {order_data['customer_po_number']}  Date: {order_data['customer_po_date']}")
    print(f"    Item: {item['client_code']} — {item['description']}")
    print(f"    Qty: {item['quantity_value']:,}  Rate: {item['rate_value']}")

    item_picker.pick_item(win, grid_layout, row_number=1, client_code=item["client_code"])
    grid_filler.fill_item_row(
        win, grid_layout,
        row_number=1,
        rate_applied_option=order["rate_applied_option"],
        unit_column=order["unit_column"],
        quantity_value=item["quantity_value"],
        rate_value=item["rate_value"],
    )
    grid_filler.fill_schedule_date_row1(win, grid_layout, item["quantity_value"])


def process_order_location_map(win, field_map, grid_layout, order, items, server, location_map):
    """One OC per line item. Customer code resolved from item location."""
    total = len(items)
    skipped = 0

    for idx, item in enumerate(items):
        loc_key = item.get("location", "").strip()
        loc_data = location_map.get(server, {}).get(loc_key)

        if not loc_data:
            print(f"\n  [SKIP] Item {idx+1}/{total}: No mapping for location '{loc_key}' on {server} server.")
            skipped += 1
            continue

        _check_pause()
        print(f"\n  --- Item {idx+1}/{total} ---")

        order_data = {
            "oc_category":        order["oc_category"],
            "oc_type":            order["oc_type"],
            "station_code":       loc_data["station_code"],
            "customer_code":      loc_data["customer_code"],
            "customer_po_number": item["po_number"],
            "delivery_date":      item["delivery_date"],
            "customer_po_date":   item["po_date"],
        }

        _fill_single_oc(win, field_map, grid_layout, order_data, item, order, server)

        print(f"\n  *** REVIEW AND SAVE MANUALLY ***")
        if idx < total - 1:
            _pause(f"Press Enter after saving item {idx+1} to continue to item {idx+2}...")
        else:
            _pause("Press Enter after saving the last item...")

    done = total - skipped
    print(f"\n  {done}/{total} item(s) processed ({skipped} skipped -- no location mapping).")


def process_order_standard(win, field_map, grid_layout, order, items, server):
    """Original flow: one OC, all items in grid rows."""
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

    for i, item in enumerate(items):
        row_number = i + 1
        print(f"\n  Row {row_number}: {item['client_code']} — {item['description']}")
        print(f"    Qty: {item['quantity_value']:,}  Rate: {item['rate_value']}")

        item_picker.pick_item(win, grid_layout, row_number=row_number, client_code=item["client_code"])
        grid_filler.fill_item_row(
            win, grid_layout,
            row_number=row_number,
            rate_applied_option=order["rate_applied_option"],
            unit_column=order["unit_column"],
            quantity_value=item["quantity_value"],
            rate_value=item["rate_value"],
        )

        if row_number == 1:
            grid_filler.fill_schedule_date_row1(win, grid_layout, item["quantity_value"])

        print(f"  Row {row_number} filled.")
        if i < len(items) - 1:
            _pause(f"Check row {row_number}. Press Enter to fill row {row_number + 1}...")

    print(f"\n  All {len(items)} row(s) filled.")
    print("  *** REVIEW THE FORM AND CLICK SAVE MANUALLY ***")
    _pause("Press Enter AFTER you have saved (or discarded) this order...")


def run(server):
    with open(FIELD_MAP_PATHS[server]) as f:
        field_map = json.load(f)
    with open(GRID_LAYOUT_PATHS[server]) as f:
        grid_layout = json.load(f)

    print(f"=== Scanning PO_Inbox [{server} server] ===")
    try:
        orders = scan_inbox(INBOX_DIR, CONFIG_PATH, server=server)
    except IngestError as e:
        print(f"INGEST ERROR: {e}")
        sys.exit(1)

    if not orders:
        print("No pending PDFs found. Nothing to do.")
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
        print(f"  Customer : {order['customer_name']} | Category: {order['oc_category']}")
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
            if order.get("uses_location_map"):
                with open(order["location_map_config"]) as f:
                    location_map = json.load(f)
                process_order_location_map(win, field_map, grid_layout, order, items, server, location_map)
            else:
                process_order_standard(win, field_map, grid_layout, order, items, server)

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
    )
    args = parser.parse_args()
    run(args.server)