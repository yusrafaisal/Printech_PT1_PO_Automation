"""
field_filler.py
Layer 4 (ERP Driver) - fills the top-section fields of the Order Confirmation
screen using auto_id mapping plus coordinate-based clicks for controls
invisible to UIA (OC dropdowns) and UIA-based clicks for date panes.

Confirmed behaviors (2026-07-19):
  - Station Code + Customer Code need TAB after filling for name to populate.
  - Delivery Date and Customer PO Date: located via UIA title_re pattern,
    found_index=1 for delivery, found_index=0 for customer PO (confirmed).
  - OC Category: coordinate click + UP arrow navigation (empty->Un-Reg->Reg).
      Registered    = 2x UP
      Un-Registered = 1x UP
  - OC Type: coordinate click + first letter (A=Approved, C=Cancel,
      H=Hold, M=Material Order) -- first-letter selection confirmed working.
  - After Clear + New, focus may land on Print button -- close any stray
    Print dialog and establish safe focus before sending keypresses.
  All coordinates measured at 1280x720 RDP session resolution.
"""

import time
from pywinauto import mouse


class FieldFillError(Exception):
    pass


def _safe_focus(win):
    """
    Clicks a safe neutral area to move focus away from the Print button
    which gets focus after Clear + New.
    """
    try:
        win.set_focus()
        time.sleep(0.3)
        mouse.click(button="left", coords=(190, 205))
        time.sleep(0.4)
    except Exception:
        pass


def _close_print_dialog_if_open(win):
    """
    After Clear + New, a stray keypress can trigger the Print dialog.
    Detect and close it via the Exit button before proceeding.
    """
    try:
        print_dialog = win.child_window(title="Printing Options...", control_type="Window")
        if print_dialog.exists() and print_dialog.is_visible():
            exit_btn = print_dialog.child_window(title="Exit", control_type="Button")
            exit_btn.click_input()
            time.sleep(0.4)
            print("[WARNING] Print dialog was open and closed automatically.")
    except Exception:
        pass


def fill_editable_field(win, field_map, field_name, value, tab_after=False):
    """
    Fills a single Edit field by auto_id.
    tab_after=True sends TAB after filling -- required for station_code and
    customer_code so the ERP resolves the adjacent name display field.
    """
    if field_name not in field_map["editable_fields"]:
        raise FieldFillError(f"Unknown field '{field_name}' -- not in erp_field_map.json")

    auto_id = field_map["editable_fields"][field_name]
    try:
        field = win.child_window(auto_id=auto_id, control_type="Edit")
        field.set_focus()
        field.set_edit_text(str(value))
        if tab_after:
            time.sleep(0.2)
            win.type_keys("{TAB}")
            time.sleep(0.5)
    except Exception as e:
        raise FieldFillError(f"Could not fill '{field_name}' (auto_id={auto_id}): {e}")


def fill_date_field(win, field_name, date_str):
    """
    Fills Delivery Date or Customer PO Date via UIA child_window lookup.
    These are Pane controls with a date title -- located by title_re pattern
    and found_index (0=Customer PO Date, 1=Delivery Date, confirmed live).
    date_str must be DD/MM/YYYY.
    """
    date_field_index = {
        "delivery_date":    1,
        "customer_po_date": 0,
    }
    if field_name not in date_field_index:
        raise FieldFillError(
            f"Unknown date field '{field_name}' -- must be 'delivery_date' or 'customer_po_date'"
        )

    found_index = date_field_index[field_name]
    try:
        date_pane = win.child_window(
            title_re=r"\d{2}/\d{2}/\d{4}",
            control_type="Pane",
            found_index=found_index
        )
        date_pane.click_input()
        time.sleep(0.3)
        win.type_keys("{HOME}")
        win.type_keys("+{END}")   # select all existing text
        time.sleep(0.1)
        win.type_keys(date_str, with_spaces=True)
        time.sleep(0.2)
        win.type_keys("{TAB}")
        time.sleep(0.3)
    except Exception as e:
        raise FieldFillError(f"Could not fill date field '{field_name}': {e}")


def fill_oc_dropdowns(win, grid_layout, oc_category, oc_type):
    """
    Fills OC Category and OC Type dropdowns.

    OC Category is owner-drawn, does NOT support first-letter selection.
    Navigate with UP arrow from default empty state:
      Registered    = 2x UP
      Un-Registered = 1x UP

    OC Type DOES support first-letter selection:
      A = Approved, C = Cancel, H = Hold, M = Material Order
    """
    _close_print_dialog_if_open(win)
    _safe_focus(win)

    # --- OC Category (UP arrow navigation) ---
    oc_category_up_counts = {
        "Registered":    2,
        "Un-Registered": 1,
    }
    if oc_category not in oc_category_up_counts:
        raise FieldFillError(
            f"Unknown oc_category '{oc_category}' -- must be 'Registered' or 'Un-Registered'"
        )

    coords = grid_layout["oc_dropdowns"]["oc_category"]
    try:
        win.set_focus()
        time.sleep(0.3)
        mouse.click(button="left", coords=(coords["x"], coords["y"]))
        time.sleep(0.5)
        for _ in range(oc_category_up_counts[oc_category]):
            win.type_keys("{UP}")
            time.sleep(0.2)
        win.type_keys("{ENTER}")
        time.sleep(0.5)
    except Exception as e:
        raise FieldFillError(f"Could not fill OC Category: {e}")

    # --- OC Type (first-letter selection) ---
    oc_type_letters = {
        "Approved":       "A",
        "Cancel":         "C",
        "Hold":           "H",
        "Material Order": "M",
    }
    if oc_type not in oc_type_letters:
        raise FieldFillError(
            f"Unknown oc_type '{oc_type}' -- must be one of {list(oc_type_letters.keys())}"
        )

    coords = grid_layout["oc_dropdowns"]["oc_type"]
    try:
        win.set_focus()
        time.sleep(0.3)
        mouse.click(button="left", coords=(coords["x"], coords["y"]))
        time.sleep(0.5)
        win.type_keys(oc_type_letters[oc_type])
        time.sleep(0.3)
        win.type_keys("{ENTER}")
        time.sleep(0.5)
    except Exception as e:
        raise FieldFillError(f"Could not fill OC Type: {e}")


def fill_top_section(win, field_map, grid_layout, order_data):
    """
    Fills every top-section field from order_data dict, e.g.:
    {
        "oc_category":        "Registered",
        "oc_type":            "Approved",
        "station_code":       "11",
        "customer_code":      "010200030047",
        "customer_po_number": "4500813090",
        "delivery_date":      "10/05/2026",    # DD/MM/YYYY
        "customer_po_date":   "02/04/2026"     # DD/MM/YYYY
    }
    Raises FieldFillError on first failure.
    """
    # OC Category + OC Type
    if "oc_category" in order_data:
        fill_oc_dropdowns(
            win, grid_layout,
            order_data["oc_category"],
            order_data.get("oc_type", "Approved")
        )

    # Station Code + Customer Code (Tab after each for name resolution)
    for key in ["station_code", "customer_code"]:
        if key in order_data:
            fill_editable_field(win, field_map, key, order_data[key], tab_after=True)

    # Customer PO# (no Tab needed)
    if "customer_po_number" in order_data:
        fill_editable_field(
            win, field_map, "customer_po_number", order_data["customer_po_number"]
        )

    # Dates (UIA-based, no coordinates needed)
    for key in ["delivery_date", "customer_po_date"]:
        if key in order_data:
            fill_date_field(win, key, order_data[key])