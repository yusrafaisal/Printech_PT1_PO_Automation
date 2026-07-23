"""
field_filler.py
Layer 4 (ERP Driver) - fills the top-section fields of the Order Confirmation
screen using auto_id mapping plus coordinate-based clicks for controls
invisible to UIA (OC dropdowns).

Confirmed behaviors (2026-07-19):
  - Station Code + Customer Code need TAB after filling for name to populate.
  - Delivery Date (found_index=1) and Customer PO Date (found_index=2):
    located via UIA title_re pattern -- no coordinates needed.
  - OC Category: dropdown closes after each UP keypress, so Registered needs
    two separate click+UP sequences. Un-Registered needs one click+UP.
  - OC Type: coordinate click + first letter (A=Approved, C=Cancel,
    H=Hold, M=Material Order) -- first-letter selection confirmed working.
  - safe_focus coordinate read from grid_layout["safe_focus"] -- differs
    per server.
"""

import time
from pywinauto import mouse


class FieldFillError(Exception):
    pass


def _safe_focus(win, grid_layout):
    """Clicks a safe neutral area to move focus away from the Print button."""
    try:
        coords = grid_layout["safe_focus"]
        win.set_focus()
        time.sleep(0.3)
        mouse.click(button="left", coords=(coords["x"], coords["y"]))
        time.sleep(0.4)
    except Exception:
        pass


def _close_print_dialog_if_open(win):
    """Detect and close stray Print dialog that appears after Clear + New."""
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
    """Fills a single Edit field by auto_id."""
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


def fill_date_field(win, field_name, date_str, server="unofficial"):
    """
    Fills Delivery Date or Customer PO Date via UIA child_window lookup.
    Unofficial: delivery_date=found_index 1, customer_po_date=found_index 2.
    Official: only customer_po_date exists, found_index=1.
    date_str must be DD/MM/YYYY.
    """
    date_field_index = {
        "unofficial": {
            "delivery_date":    1,
            "customer_po_date": 2,
        },
        "official": {
            "customer_po_date": 1,
        },
    }
    if field_name not in date_field_index[server]:
        raise FieldFillError(
            f"Date field '{field_name}' not available on {server} server"
        )

    found_index = date_field_index[server][field_name]
    try:
        date_pane = win.child_window(
            title_re=r"\d{2}/\d{2}/\d{4}",
            control_type="Pane",
            found_index=found_index
        )
        date_pane.click_input()
        time.sleep(0.3)
        win.type_keys("{HOME}")
        win.type_keys("+{END}")
        time.sleep(0.1)
        win.type_keys(date_str, with_spaces=True)
        time.sleep(0.2)
        win.type_keys("{TAB}")
        time.sleep(0.3)
    except Exception as e:
        raise FieldFillError(f"Could not fill date field '{field_name}': {e}")


def fill_oc_dropdowns(win, grid_layout, oc_category, oc_type):
    """
    Fills OC Category and OC Type dropdowns using coordinates from grid_layout.
    """
    _close_print_dialog_if_open(win)
    _safe_focus(win, grid_layout)

    if oc_category not in ("Registered", "Un-Registered"):
        raise FieldFillError(
            f"Unknown oc_category '{oc_category}' -- must be 'Registered' or 'Un-Registered'"
        )

    coords = grid_layout["oc_dropdowns"]["oc_category"]
    try:
        if oc_category == "Registered":
            win.set_focus()
            time.sleep(0.3)
            mouse.click(button="left", coords=(coords["x"], coords["y"]))
            time.sleep(0.5)
            win.type_keys("{UP}")
            time.sleep(0.5)
            mouse.click(button="left", coords=(coords["x"], coords["y"]))
            time.sleep(0.5)
            win.type_keys("{UP}")
            time.sleep(0.5)
        else:  # Un-Registered
            win.set_focus()
            time.sleep(0.3)
            mouse.click(button="left", coords=(coords["x"], coords["y"]))
            time.sleep(0.5)
            win.type_keys("{UP}")
            time.sleep(0.5)
    except Exception as e:
        raise FieldFillError(f"Could not fill OC Category: {e}")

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


def fill_top_section(win, field_map, grid_layout, order_data, server="unofficial"):
    """
    Fills every top-section field from order_data dict.
    server: "unofficial" or "official" -- delivery_date field does not exist
            on the official server so it is skipped when server="official".
    """
    if "oc_category" in order_data:
        fill_oc_dropdowns(
            win, grid_layout,
            order_data["oc_category"],
            order_data.get("oc_type", "Approved")
        )

    for key in ["station_code", "customer_code"]:
        if key in order_data:
            fill_editable_field(win, field_map, key, order_data[key], tab_after=True)

    if "customer_po_number" in order_data:
        fill_editable_field(
            win, field_map, "customer_po_number", order_data["customer_po_number"]
        )

    for key in ["delivery_date", "customer_po_date"]:
        if key in order_data:
            if key == "delivery_date" and server == "official":
                continue  # no delivery date field on official server
            fill_date_field(win, key, order_data[key], server)

    # Reset focus after date fields -- the trailing TAB in fill_date_field
    # leaves focus on Remarks (one more TAB would enter the grid). Clicking
    # safe_focus neutralizes this before item_picker calls _focus_code_row1.
    # On official server this click lands on a different area and causes issues
    # so it is skipped there.
    if server == "unofficial":
        _safe_focus(win, grid_layout)