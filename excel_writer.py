"""
excel_writer.py — Layer 4.
Builds/appends Excel output from parsed order dicts.

Customer resolution:
  - Coca-Cola: uses cocacola_location_map.json keyed by order["location"]
  - Others: fuzzy match folder name against customers.xlsx Title column

New columns vs v1: Station Name, Customer Title, Client Code (raw)
Coca-Cola: Rate Applied = "Pcs", qty → Quantity (Pcs), Quantity Kgs blank

v2 change: Two permanent files (Registered.xlsx / Unregistered.xlsx).
Every run appends new rows; ID continues from the last row in the file.
"""

import json
import os
import re
import pandas as pd
import openpyxl
from openpyxl.styles import PatternFill, Font, Alignment
from datetime import date

# ── column definitions ───────────────────────────────────────────────────────

OFFICIAL_COLS = [
    "ID", "Date", "OC Category", "OC Type",
    "Station Code", "Station Name",
    "Customer Code", "Customer Title",
    "Customer P.O.#", "Customer PO Date.",
    "Remarks",
    "Client Code",           # raw from PDF
    "Item Code", "Item",
    "Rate Applied",
    "Quantity Kgs", "Meters", "Quantity (Pcs)",
    "Rate", "Amount",
]

UNOFFICIAL_COLS = [
    "ID", "Date", "OC Category", "OC Type",
    "Station Code", "Station Name",
    "Customer Code", "Customer Title",
    "Customer P.O.#", "Delivery Date", "Customer PO Date.",
    "Remarks",
    "Client Code",
    "Item Code", "Item",
    "Rate Applied",
    "Quantity Kgs", "Meters", "Quantity (Pcs)",
    "Rate", "Amount",
]

SERVER_DEFAULTS = {
    "official":   {"OC Category": "Registered",   "OC Type": "Approved", "Station Code": 11},
    "unofficial": {"OC Category": "Un-Registered", "OC Type": "Approved", "Station Code": 11},
}

RED_FILL    = PatternFill(start_color="FFCCCC", end_color="FFCCCC", fill_type="solid")
HEADER_FILL = PatternFill(start_color="2F4F8F", end_color="2F4F8F", fill_type="solid")
HEADER_FONT = Font(color="FFFFFF", bold=True, name="Arial", size=10)
BODY_FONT   = Font(name="Arial", size=10)

COL_WIDTHS = {
    "ID": 6, "Date": 14, "OC Category": 14, "OC Type": 12,
    "Station Code": 12, "Station Name": 22,
    "Customer Code": 20, "Customer Title": 30,
    "Customer P.O.#": 18, "Delivery Date": 14, "Customer PO Date.": 16,
    "Remarks": 24, "Client Code": 16,
    "Item Code": 16, "Item": 40, "Rate Applied": 12,
    "Quantity Kgs": 14, "Meters": 10, "Quantity (Pcs)": 14,
    "Rate": 12, "Amount": 14,
}

# customers whose customer_code is resolved per-order via their own map
LOCATION_MAPPED_CUSTOMERS = {"COCA COLA"}

# customers that provide no client code — item matched by description text instead
DESCRIPTION_MATCHED_CUSTOMERS = {"HUDSON PHARMA", "FM FOODS", "RASUL FLOOR MILLS"}


def _load_item_master(path: str) -> tuple[dict, dict]:
    """
    Returns:
      by_client_code  : {client_code: (ItemCode, Item)}
      by_description  : {item_description_upper: (ItemCode, Item)}
                        — used for customers that send no client code
    """
    df = pd.read_excel(path, dtype=str).fillna("")
    by_client_code = {}
    by_description = {}
    for _, row in df.iterrows():
        item_code = row.get("ItemCode", "").strip()
        item_name = row.get("Item",     "").strip()
        cc        = row.get("Client_Code", "").strip()
        if cc:
            by_client_code[cc] = (item_code, item_name)
        if item_name:
            by_description[item_name.upper()] = (item_code, item_name)
    return by_client_code, by_description


def _load_customer_master(path: str) -> tuple[dict, dict]:
    """Returns ({title_upper: code}, {code: title})"""
    df = pd.read_excel(path, dtype=str).fillna("")
    by_title = {}
    by_code  = {}
    for _, row in df.iterrows():
        title = row.get("Title", "").strip()
        code  = row.get("Code",  "").strip()
        if title and code:
            by_title[title.upper()] = code
            by_code[code] = title
    return by_title, by_code


def _load_area_codes(path: str) -> dict:
    """Returns {code_int: area_name}"""
    df = pd.read_excel(path, dtype=str).fillna("")
    mapping = {}
    for _, row in df.iterrows():
        try:
            code = int(str(row.get("AreaCode", "")).strip())
            area = row.get("Area", "").strip()
            if area:
                mapping[code] = area
        except ValueError:
            continue
    return mapping


def _load_location_map(path: str) -> dict:
    """Returns the full cocacola_location_map.json dict."""
    with open(path, "r") as f:
        return json.load(f)


def _fuzzy_customer_match(name: str, by_title: dict) -> str:
    name_up = name.strip().upper()
    if name_up in by_title:
        return by_title[name_up]
    name_words = set(re.split(r'\W+', name_up)) - {""}
    best_code, best_score = "", 0
    for title, code in by_title.items():
        score = len(name_words & (set(re.split(r'\W+', title)) - {""}))
        if score > best_score:
            best_score, best_code = score, code
    return best_code if best_score > 0 else ""


def _load_existing_rows(out_path: str, item_map: dict) -> tuple[list[dict], int]:
    """
    Read existing rows from the persistent Excel file.
    Returns (existing_rows, next_start_id).
    Re-checks Client Code against item_map so red fill is always accurate.
    """
    existing_rows = []
    start_id = 1
    try:
        existing_wb = openpyxl.load_workbook(out_path)
        existing_ws = existing_wb.active
        headers = [cell.value for cell in existing_ws[1]]
        for row in existing_ws.iter_rows(min_row=2, values_only=True):
            if any(v is not None for v in row):  # skip blank rows
                row_dict = dict(zip(headers, row))
                # re-check item master so red fill stays accurate across runs
                client_code = str(row_dict.get("Client Code") or "").strip()
                row_dict["_missing_item"] = bool(client_code and client_code not in item_map)
                existing_rows.append(row_dict)
        if existing_rows:
            last_id = max((r.get("ID") or 0) for r in existing_rows)
            start_id = int(last_id) + 1
    except Exception as e:
        print(f"[WARN] Could not read existing file, starting fresh: {e}")
        existing_rows = []
        start_id = 1
    return existing_rows, start_id


def write_excel(orders: list[dict], server: str, base_dir: str) -> str:
    today = date.today().isoformat()
    label = "Registered" if server == "official" else "Unregistered"

    server_folder = "Official Server-excels" if server == "official" else "Unofficial Server-excels"
    item_map, item_desc_map = _load_item_master(os.path.join(base_dir, server_folder, "item_master.xlsx"))
    by_title, by_code = _load_customer_master(os.path.join(base_dir, server_folder, "customers.xlsx"))
    area_map = _load_area_codes(os.path.join(base_dir, server_folder, "area_codes.xlsx"))

    loc_map_path = os.path.join(base_dir, "config", "cocacola_location_map.json")
    coca_loc_map = _load_location_map(loc_map_path) if os.path.exists(loc_map_path) else {}

    defaults = SERVER_DEFAULTS[server]
    cols     = OFFICIAL_COLS if server == "official" else UNOFFICIAL_COLS

    station_code = defaults["Station Code"]
    station_name = area_map.get(station_code, "")

    # ── load existing file for append ────────────────────────────────────────
    output_dir = os.path.join(base_dir, "Output")
    os.makedirs(output_dir, exist_ok=True)
    out_path = os.path.join(output_dir, f"{label}.xlsx")

    existing_rows, start_id = ([], 1)
    if os.path.exists(out_path):
        existing_rows, start_id = _load_existing_rows(out_path, item_map)  # item_map = by_client_code
        print(f"[excel_writer] Existing file found — {len(existing_rows)} row(s), "
              f"next ID starts at {start_id}")

    # ── build new rows ───────────────────────────────────────────────────────
    new_rows = []
    missing_items = set()

    for idx, order in enumerate(orders, start=start_id):
        client_code      = str(order.get("client_code", "")).strip()
        customer_name_up = order.get("customer_name", "").strip().upper()

        if customer_name_up in DESCRIPTION_MATCHED_CUSTOMERS:
            # No client code in PO — match item master by description text
            description_key = str(order.get("description", "")).strip().upper()
            item_match      = item_desc_map.get(description_key)
        else:
            item_match = item_map.get(client_code)

        item_code = item_match[0] if item_match else ""
        item_name = item_match[1] if item_match else ""
        if not item_match:
            missing_items.add(client_code)

        # ── customer resolution ──────────────────────────────────────────────

        if customer_name_up in LOCATION_MAPPED_CUSTOMERS:
            location = order.get("location", "").strip()
            server_loc_map = coca_loc_map.get(server, {})
            loc_entry = server_loc_map.get(location, None)
            if loc_entry is None:
                for key, entry in server_loc_map.items():
                    if key.lower() in location.lower() or location.lower() in key.lower():
                        loc_entry = entry
                        break
            customer_code  = loc_entry["customer_code"] if loc_entry else ""
            customer_title = by_code.get(customer_code, "")
        else:
            customer_code  = _fuzzy_customer_match(order.get("customer_name", ""), by_title)
            customer_title = by_code.get(customer_code, "")

        # ── unit / quantity logic ────────────────────────────────────────────
        unit = order.get("unit", "Kgs").strip().upper()
        qty  = order.get("quantity_value", 0)
        rate = order.get("rate_value") or 0

        if unit in ("PC", "PCS"):
            rate_applied = "Pcs"
            qty_kgs      = ""
            qty_pcs      = qty
        else:
            rate_applied = "Kgs"
            qty_kgs      = qty
            qty_pcs      = ""

        amount = round(qty * rate, 2) if rate else ""

        row = {
            "ID":                idx,
            "Date":              today,
            "OC Category":       defaults["OC Category"],
            "OC Type":           defaults["OC Type"],
            "Station Code":      station_code,
            "Station Name":      station_name,
            "Customer Code":     customer_code,
            "Customer Title":    customer_title,
            "Customer P.O.#":    order.get("po_number", ""),
            "Customer PO Date.": order.get("po_date", ""),
            "Remarks":           order.get("remarks", ""),
            "Client Code":       client_code,
            "Item Code":         item_code,
            "Item":              item_name,
            "Rate Applied":      rate_applied,
            "Quantity Kgs":      qty_kgs,
            "Meters":            "",
            "Quantity (Pcs)":    qty_pcs,
            "Rate":              rate if rate else "",
            "Amount":            amount,
            "_missing_item":     not bool(item_match),
        }

        if server == "unofficial":
            row["Delivery Date"] = order.get("delivery_date", "")

        new_rows.append(row)

    # ── write xlsx (all rows: existing + new) ────────────────────────────────
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = label

    # header
    for col_idx, col_name in enumerate(cols, start=1):
        cell = ws.cell(row=1, column=col_idx, value=col_name)
        cell.fill = HEADER_FILL
        cell.font = HEADER_FONT
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
    ws.row_dimensions[1].height = 30

    # all rows
    for row_idx, row in enumerate(existing_rows + new_rows, start=2):
        is_missing = row.get("_missing_item", False)
        for col_idx, col_name in enumerate(cols, start=1):
            cell = ws.cell(row=row_idx, column=col_idx, value=row.get(col_name, ""))
            cell.font = BODY_FONT
            cell.alignment = Alignment(vertical="center")
            if is_missing:
                cell.fill = RED_FILL

    # column widths
    for col_idx, col_name in enumerate(cols, start=1):
        ws.column_dimensions[openpyxl.utils.get_column_letter(col_idx)].width = \
            COL_WIDTHS.get(col_name, 14)

    ws.freeze_panes = "A2"
    wb.save(out_path)

    if missing_items:
        print(f"[WARN] {len(missing_items)} client_code(s) had no item master match "
              f"(rows flagged red): {missing_items}")
    print(f"[OK] Written: {out_path}  ({len(existing_rows)} existing + {len(new_rows)} new = "
          f"{len(existing_rows) + len(new_rows)} total rows)")
    return out_path