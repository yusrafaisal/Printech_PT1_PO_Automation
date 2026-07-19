"""
field_filler.py
Layer 4 (ERP Driver) - fills the top-section fields of the Order Confirmation
screen using auto_id mapping plus coordinate-based clicks for controls
invisible to UIA (date panes, OC dropdowns).

Confirmed behaviors (2026-07-16):
  - Station Code + Customer Code need TAB after filling for name to populate.
  - Delivery Date and Customer PO Date: coordinate click + type DD/MM/YYYY.
  - OC Category and OC Type: coordinate click + first letter + Enter.
  - After Clear + New, focus lands on Print button -- must close any stray
    Print dialog and establish safe focus before sending any keypresses.
  All coordinates measured at 1280x720 RDP session resolution.
"""

import time
from pywinauto import mouse


class FieldFillError(Exception):
    pass


def _safe_focus(win):
    """
    Clicks the OC No. field area to establish safe neutral focus before
    any coordinate-based dropdown clicks. Prevents stray keypresses from
    hitting the Print button which gets focus after Clear + New.
    """
    try:
        win.set_focus()
        time.sleep(0.3)
        mouse.click(button="left", coords=(190, 205))  # OC No. field area
        time.sleep(0.4)
    except Exception:
        pass  # best-effort, not fatal


def _close_print_dialog_if_open(win):
    """
    After Clear + New, a stray keypress can trigger the Print dialog.
    Detect and close it before proceeding.
    """
    try:
        print_dialog = win.child_window(title="Printing Options...", control_type="Window")
        if print_dialog.exists() and print_dialog.is_visible():
            exit_btn = print_dialog.child_window(title="Exit", control_type="Button")
            exit_btn.click_input()
            time.sleep(0.4)
            print("[WARNING] Print dialog was open -- closed it. "
                  "Consider increasing sleep after start_new_order().")
    except Exception:
        pass  # no dialog open, fine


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


def fill_date_field(win, grid_layout, field_name, date_str):
    """
    Fills Delivery Date or Customer PO Date by coordinate click.
    These are Pane controls invisible to UIA -- click the text area,
    select-all, type DD/MM/YYYY, Tab out.
    Coordinates stored in grid_layout["date_fields"].
    """
    if field_name not in grid_layout["date_fields"]:
        raise FieldFillError(f"Unknown date field '{field_name}' -- not in grid_layout.json date_fields")

    coords = grid_layout["date_fields"][field_name]
    try:
        win.set_focus()
        time.sleep(0.3)
        mouse.click(button="left", coords=(coords["x"], coords["y"]))
        time.sleep(0.3)
        win.type_keys("^a")
        win.type_keys(date_str, with_spaces=True)
        time.sleep(0.2)
        win.type_keys("{TAB}")
        time.sleep(0.3)
    except Exception as e:
        raise FieldFillError(f"Could not fill date field '{field_name}': {e}")


def fill_oc_dropdowns(win, grid_layout, oc_category, oc_type):
    """
    Fills OC Category and OC Type dropdowns by coordinate click.
    These are owner-drawn controls invisible to UIA.
    Click to open dropdown, type first letter to select option, Enter to confirm.

    oc_category: "Registered" or "Unregistered"
    oc_type:     "Approved" (always, for Coca-Cola)
    """
    # Close any stray Print dialog first
    _close_print_dialog_if_open(win)

    # Establish safe neutral focus before sending any keypresses
    _safe_focus(win)

    for field_key, value in [("oc_category", oc_category), ("oc_type", oc_type)]:
        coords = grid_layout["oc_dropdowns"][field_key]
        try:
            win.set_focus()
            time.sleep(0.3)
            mouse.click(button="left", coords=(coords["x"], coords["y"]))
            time.sleep(0.5)  # wait for dropdown to open
            win.type_keys(value[0].upper())  # R/U for category, A for type
            time.sleep(0.3)
            win.type_keys("{ENTER}")
            time.sleep(0.5)  # wait for selection to register
        except Exception as e:
            raise FieldFillError(f"Could not fill OC dropdown '{field_key}': {e}")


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
    # OC Category and OC Type (coordinate-based dropdowns)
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
        fill_editable_field(win, field_map, "customer_po_number", order_data["customer_po_number"])

    # Dates (coordinate-based clicks)
    for key in ["delivery_date", "customer_po_date"]:
        if key in order_data:
            fill_date_field(win, grid_layout, key, order_data[key])