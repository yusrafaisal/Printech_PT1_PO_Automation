"""
field_filler.py
Layer 4 (ERP Driver) - fills the top-section fields of the Order Confirmation
screen (Station Code, Customer Code, Customer P.O.#, dates, etc.) using the
auto_id mapping we confirmed via map_fields.py.

This module has no idea what a "PO" or "customer" is -- it just takes a
plain dict of field_name -> value and types them in. Layer 3 (mapping) is
responsible for handing it clean, ready-to-type values.
"""

import time


class FieldFillError(Exception):
    """Raised when a specific field couldn't be filled -- caller should
    treat this as 'flag this PO for Needs_Attention', not retry silently."""
    pass


def fill_editable_field(win, field_map, field_name, value):
    """
    Fills a single standard Edit field by its auto_id, looked up from
    field_map['editable_fields'].
    """
    if field_name not in field_map["editable_fields"]:
        raise FieldFillError(f"Unknown field '{field_name}' -- not in erp_field_map.json")

    auto_id = field_map["editable_fields"][field_name]
    try:
        field = win.child_window(auto_id=auto_id, control_type="Edit")
        field.set_focus()
        field.set_edit_text(str(value))
    except Exception as e:
        raise FieldFillError(f"Could not fill '{field_name}' (auto_id={auto_id}): {e}")


def fill_date_field(win, field_map, field_name, date_str):
    """
    Fills a date field (Delivery Date / Customer PO Date). These are Pane
    controls, not Edit boxes -- confirmed that click + direct typing works,
    so we click to focus, select-all, then type the new value.

    date_str should already be formatted as DD/MM/YYYY (Layer 3's job to
    format it correctly before calling this).
    """
    if field_name not in field_map["date_fields"]:
        raise FieldFillError(f"Unknown date field '{field_name}' -- not in erp_field_map.json")

    try:
        # NOTE: date panes don't have a stable auto_id in our current dump --
        # this needs the actual control reference passed in or located by
        # position/title once we test it live. Placeholder pattern below.
        date_pane = win.child_window(title_re=r"\d{2}/\d{2}/\d{4}", control_type="Pane", found_index=0)
        date_pane.click_input()
        time.sleep(0.2)
        date_pane.type_keys("^a")  # select all
        date_pane.type_keys(date_str, with_spaces=True)
        date_pane.type_keys("{TAB}")
    except Exception as e:
        raise FieldFillError(f"Could not fill date field '{field_name}': {e}")


def fill_top_section(win, field_map, order_data):
    """
    Fills every top-section field from a clean order_data dict, e.g.:
    {
        "station_code": "11",
        "customer_code": "010200030047",
        "customer_po_number": "4500813090",
        "delivery_date": "10/05/2026",
        "customer_po_date": "02/04/2026"
        # client_code, remarks, pvt_so_number intentionally omitted -> left blank
    }
    Raises FieldFillError on the first failure -- caller (orchestrator)
    decides what happens next (flag PO, stop run, etc.).
    """
    editable_keys = ["station_code", "customer_code", "customer_po_number"]
    for key in editable_keys:
        if key in order_data:
            fill_editable_field(win, field_map, key, order_data[key])

    date_keys = ["delivery_date", "customer_po_date"]
    for key in date_keys:
        if key in order_data:
            fill_date_field(win, field_map, key, order_data[key])
