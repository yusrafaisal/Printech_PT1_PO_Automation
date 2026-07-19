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
  - Old Delphi/VB6 MDI apps leave stale hidden child windows in memory --
    _get_popup() must check .is_visible() or it will match a ghost popup
    and report success when nothing is actually on screen.

NOTE ON COORDINATES:
  All coordinates measured at 1280x720 RDP session resolution. No scaling
  applied -- pywinauto.mouse uses the same coordinate space as the RDP session.
"""

import time
from pywinauto import mouse


class ItemPickerError(Exception):
    pass


POPUP_TITLE_PATTERN = r".*Quick Searching Window.*"


def _get_popup(win, timeout=3.0):
    """
    Waits up to `timeout` seconds for the popup to appear AND be visible.
    Raises ItemPickerError if it never becomes visible -- which means either
    the Code cell click didn't trigger it, or it's a stale hidden window.
    """
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            popup = win.child_window(title_re=POPUP_TITLE_PATTERN, control_type="Window")
            if popup.exists() and popup.is_visible():
                return popup
        except Exception:
            pass
        time.sleep(0.2)
    raise ItemPickerError(
        "Item picker popup did not appear or is not visible after "
        f"{timeout}s. The Code cell click may not have triggered it, "
        "or a stale hidden popup is being matched instead of the real one."
    )


def open_item_picker(win, grid_layout, row_number):
    """
    Clicks the Code cell for the given row, waits for popup to visibly appear.
    """
    from erp_driver.grid_filler import _focus_code_row1
    _focus_code_row1(win, grid_layout)
    time.sleep(0.5)
    return _get_popup(win)


def search_by_client_code(win, grid_layout, client_code):
    """
    Re-fetches the popup fresh (live reference), sets filter to Client_Code,
    types the search value, clicks Find.
    """
    popup = _get_popup(win)  # always re-fetch, never use a passed-in stale ref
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
    Double-clicks the first result row using absolute screen coordinates.
    Confirmed: Enter does NOT select, only double-click works.
    Coordinates stored in grid_layout["item_picker_popup"]["first_result_row_offset"].
    Must be measured at 1280x720 RDP resolution with measure_mouse.py.
    """
    offset = grid_layout["item_picker_popup"]["first_result_row_offset"]
    if offset["x"] is None or offset["y"] is None:
        raise ItemPickerError(
            "first_result_row_offset not yet measured -- hover over first "
            "result row with measure_mouse.py after a Find, update grid_layout.json"
        )

    try:
        popup.set_focus()
        time.sleep(0.2)
        mouse.double_click(button="left", coords=(offset["x"], offset["y"]))
        time.sleep(0.5)
    except Exception as e:
        raise ItemPickerError(f"Could not double-click first result row at ({offset['x']},{offset['y']}): {e}")


def pick_item(win, grid_layout, row_number, client_code):
    """
    Full sequence: open picker for a given grid row, search by client_code,
    select the single result. Raises ItemPickerError on any failure.
    """
    open_item_picker(win, grid_layout, row_number)
    search_by_client_code(win, grid_layout, client_code)
    popup = _get_popup(win)  # re-fetch after search, before double-click
    select_first_result(popup, grid_layout)