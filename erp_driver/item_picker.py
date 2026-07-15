"""
item_picker.py
Layer 4 (ERP Driver) - drives the "Quick Searching Window - Items
Information..." popup that appears when clicking a Code cell in the Item
Information grid.

Confirmed behavior:
  - Popup is nested INSIDE the main PT-1_Sales window, not a separate
    top-level window (found via popup_dump.txt).
  - Filter dropdown and search box ARE addressable by auto_id.
  - The results grid itself is NOT addressable -- same custom-grid problem
    as the main Item Information table. Since Find always narrows to
    exactly one matching row, we double-click a FIXED position (first
    result row) rather than searching for it.

STILL NEEDED: the first_result_row_offset in grid_layout.json is a
placeholder. Measure it the same way we measured the main grid (hover with
measure_mouse.py over the first result row after a Find that returns one
match) before this module will work correctly.
"""

import time


class ItemPickerError(Exception):
    pass


POPUP_TITLE_PATTERN = r".*Quick Searching Window.*"


def _get_popup(win):
    try:
        popup = win.child_window(title_re=POPUP_TITLE_PATTERN, control_type="Window")
        return popup
    except Exception as e:
        raise ItemPickerError(f"Could not find item picker popup: {e}")


def open_item_picker(win, grid_layout, row_number):
    """
    Clicks the Code cell for the given row, which triggers the popup to open.
    """
    from erp_driver.grid_filler import click_cell
    click_cell(win, grid_layout, "Code", row_number)
    time.sleep(0.5)
    return _get_popup(win)


def search_by_client_code(popup, grid_layout, client_code):
    """
    Sets the filter dropdown to "Client_Code" and types the search value,
    then clicks Find. Confirmed: Find narrows to exactly one matching row
    when the client_code is unique (expected case).
    """
    popup_config = grid_layout["item_picker_popup"]

    try:
        filter_dropdown = popup.child_window(
            auto_id=popup_config["filter_dropdown_auto_id"], control_type="ComboBox"
        )
        filter_dropdown.select("Client_Code")

        search_box = popup.child_window(
            auto_id=popup_config["search_box_auto_id"], control_type="Edit"
        )
        search_box.set_focus()
        search_box.set_edit_text(client_code)

        find_btn = popup.child_window(title=popup_config["find_button_title"], control_type="Pane")
        find_btn.click_input()
        time.sleep(0.5)
    except Exception as e:
        raise ItemPickerError(f"Search for client_code '{client_code}' failed: {e}")


def select_first_result(popup, grid_layout):
    """
    Double-clicks the first result row. Confirmed: Enter does NOT work here,
    only double-click. Position is fixed since Find always narrows to one
    row, landing in the same spot every time.

    first_result_row_offset in grid_layout.json is stored as an ABSOLUTE
    screen coordinate (as measured by measure_mouse.py) -- converted here
    to popup-relative, same reasoning as grid_filler.py's _to_window_relative.
    """
    offset = grid_layout["item_picker_popup"]["first_result_row_offset"]
    if offset["x"] is None or offset["y"] is None:
        raise ItemPickerError(
            "first_result_row_offset not yet measured -- see item_picker.py docstring"
        )

    try:
        popup_rect = popup.rectangle()
        rel_x = offset["x"] - popup_rect.left
        rel_y = offset["y"] - popup_rect.top
        popup.double_click_input(coords=(rel_x, rel_y))
        time.sleep(0.3)
    except Exception as e:
        raise ItemPickerError(f"Could not double-click first result row: {e}")


def pick_item(win, grid_layout, row_number, client_code):
    """
    Full sequence: open picker for a given grid row, search by client_code,
    select the (single) result. Raises ItemPickerError on any failure --
    caller should treat this as 'flag this PO line, do not continue.'
    """
    popup = open_item_picker(win, grid_layout, row_number)
    search_by_client_code(popup, grid_layout, client_code)
    select_first_result(popup, grid_layout)
