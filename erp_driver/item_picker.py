"""
item_picker.py
Layer 4 (ERP Driver) - drives the "Quick Searching Window - Items
Information..." popup that appears when clicking a Code cell in the Item
Information grid.

Confirmed behavior (2026-07-21):
  - Popup is top-level window.
  - Filter dropdown default is "Item" -- click twice + C + Enter = Client_Code.
  - Search box reachable via UIA auto_id=7 (confirmed working).
  - Results filter automatically as you type -- no Find button needed.
  - Selection: double_click result row coord from grid_layout.
  - All coords read from grid_layout["item_picker_popup"] -- differs per server.
"""

import time
import win32api
import win32con
import ctypes
from pywinauto import mouse


class ItemPickerError(Exception):
    pass


POPUP_TITLE_PATTERN = r".*Quick Searching Window.*"


def _get_popup(win, timeout=3.0):
    """Waits up to `timeout` seconds for the popup to appear AND be visible."""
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
        f"Item picker popup did not appear or is not visible after {timeout}s."
    )


def open_item_picker(win, grid_layout, row_number):
    """Clicks the Code cell for the given row, waits for popup to appear."""
    from erp_driver.grid_filler import _focus_code_row1
    _focus_code_row1(win, grid_layout)
    return _get_popup(win)


def search_by_client_code(win, grid_layout, client_code):
    """
    Sets filter to Client_Code, types client code into search box.
    Results filter automatically as you type -- no Find button needed.
    """
    popup = _get_popup(win)
    popup_config = grid_layout["item_picker_popup"]
    filter_coord = tuple(popup_config["filter_dropdown_coord"])

    try:
        # --- Filter dropdown: two clicks to open, C + Enter = Client_Code ---
        mouse.click(button="left", coords=filter_coord)
        time.sleep(0.2)
        mouse.click(button="left", coords=filter_coord)
        time.sleep(0.2)
        popup.type_keys("C")
        time.sleep(0.1)
        popup.type_keys("{ENTER}")
        time.sleep(0.2)

        # --- Search box: UIA lookup (confirmed working) ---
        search_box = popup.child_window(
            auto_id=popup_config["search_box_auto_id"], control_type="Edit"
        )
        search_box.click_input()
        time.sleep(0.1)
        search_box.set_edit_text(client_code)
        time.sleep(0.5)

    except Exception as e:
        raise ItemPickerError(f"Search for client_code '{client_code}' failed: {e}")


def select_first_result(win, grid_layout):
    """Double-clicks the first result row to select it."""
    try:
        result_coord = tuple(grid_layout["item_picker_popup"]["results_grid_coord"])
        mouse.double_click(button="left", coords=result_coord)
        time.sleep(1.0)
    except Exception as e:
        raise ItemPickerError(f"Could not select first result: {e}")


def pick_item(win, grid_layout, row_number, client_code):
    """
    Full sequence: open picker, search by client_code, select result.
    Raises ItemPickerError on any failure.
    """
    open_item_picker(win, grid_layout, row_number)
    search_by_client_code(win, grid_layout, client_code)
    select_first_result(win, grid_layout)