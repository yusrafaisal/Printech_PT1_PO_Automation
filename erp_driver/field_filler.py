"""
field_filler.py
Layer 4 (ERP Driver) - fills the top-section fields of the Order Confirmation
screen (Station Code, Customer Code, Customer P.O.#, dates, etc.) using the
auto_id mapping confirmed via map_fields.py.

Key confirmed behaviors (2026-07-16):
  - Station Code and Customer Code require a TAB keypress after filling
    for the adjacent name field to populate. set_edit_text alone is not
    enough -- the ERP only fetches the name on focus-loss.
  - Delivery Date and Customer PO Date are Pane controls with dropdown
    arrows. They accept direct typing after a click, but we must click
    the text area (not the arrow). We select-all then type DD/MM/YYYY.
    found_index=0 is Delivery Date, found_index=1 is Customer PO Date.
"""

import time


class FieldFillError(Exception):
    pass


def fill_editable_field(win, field_map, field_name, value, tab_after=False):
    """
    Fills a single standard Edit field by its auto_id.
    tab_after=True triggers a TAB keypress after filling -- required for
    Station Code and Customer Code so the ERP resolves the name lookup.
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
            time.sleep(0.5)  # give ERP time to resolve the name lookup
    except Exception as e:
        raise FieldFillError(f"Could not fill '{field_name}' (auto_id={auto_id}): {e}")


def fill_date_field(win, field_map, field_name, date_str):
    """
    Fills Delivery Date (found_index=0) or Customer PO Date (found_index=1).
    These are Pane controls with a dropdown arrow -- click the pane to focus,
    select-all, type DD/MM/YYYY, then Tab out.

    date_str must be pre-formatted as DD/MM/YYYY (Layer 3's responsibility).
    """
    date_field_index = {"delivery_date": 0, "customer_po_date": 1}
    if field_name not in date_field_index:
        raise FieldFillError(f"Unknown date field '{field_name}' -- must be delivery_date or customer_po_date")

    found_index = date_field_index[field_name]
    try:
        # Locate by the current displayed date pattern and position index
        date_pane = win.child_window(
            title_re=r"\d{2}/\d{2}/\d{4}",
            control_type="Pane",
            found_index=found_index
        )
        date_pane.click_input()
        time.sleep(0.3)
        win.type_keys("^a")
        win.type_keys(date_str, with_spaces=True)
        time.sleep(0.2)
        win.type_keys("{TAB}")
        time.sleep(0.3)
    except Exception as e:
        raise FieldFillError(f"Could not fill date field '{field_name}': {e}")


def fill_top_section(win, field_map, order_data):
    """
    Fills every top-section field from order_data dict, e.g.:
    {
        "station_code":       "11",
        "customer_code":      "010200030047",
        "customer_po_number": "4500813090",
        "delivery_date":      "10/05/2026",    # DD/MM/YYYY
        "customer_po_date":   "02/04/2026"     # DD/MM/YYYY
    }
    client_code, remarks, pvt_so_number intentionally omitted -> left blank.
    Raises FieldFillError on first failure.
    """
    # Station Code and Customer Code need Tab after to trigger name resolution
    for key in ["station_code", "customer_code"]:
        if key in order_data:
            fill_editable_field(win, field_map, key, order_data[key], tab_after=True)

    # Customer PO# does not need Tab after
    if "customer_po_number" in order_data:
        fill_editable_field(win, field_map, "customer_po_number", order_data["customer_po_number"], tab_after=False)

    # Date fields
    for key in ["delivery_date", "customer_po_date"]:
        if key in order_data:
            fill_date_field(win, field_map, key, order_data[key])