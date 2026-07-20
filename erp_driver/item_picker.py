"""
item_picker.py
Layer 4 (ERP Driver) - drives the "Quick Searching Window - Items
Information..." popup that appears when clicking a Code cell in the Item
Information grid.

Confirmed behavior:
  - Popup nested INSIDE main PT-1_Sales window (not top-level).
  - Filter dropdown (auto_id=5) click_input() lands on wrong control --
    use absolute coordinate click instead (measured 2026-07-20 at 1280x720).
  - First-letter selection works on filter dropdown: C = Client_Code.
  - Search box (auto_id=7) accepts set_edit_text() fine.
  - Find button located by title "Find", control_type Pane.
  - Results grid NOT addressable -- double-click fixed coordinate (first row).
  - Old MDI apps leave stale hidden child windows -- _get_popup() checks
    .is_visible() to avoid ghost popups.
"""

import time
from pywinauto import mouse


class ItemPickerError(Exception):
    pass


POPUP_TITLE_PATTERN = r".*Quick Searching Window.*"

# Absolute coordinate of the filter dropdown ("Item" box, bottom-left of popup)
# Measured 2026-07-20 at 1280x720 RDP resolution
FILTER_DROPDOWN_COORD = (233, 594)


def _get_popup(win, timeout=3.0):
    """
    Waits up to `timeout` seconds for the popup to appear AND be visible.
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
        f"Item picker popup did not appear or is not visible after {timeout}s. "
        "The Code cell click may not have triggered it, or a stale hidden popup "
        "is being matched instead of the real one."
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
    Re-fetches the popup, sets filter to Client_Code via coordinate click
    + first-letter selection (C = Client_Code), then types client code and
    clicks Find.
    """
    popup = _get_popup(win)
    popup_config = grid_layout["item_picker_popup"]

    try:
        # --- Filter dropdown: coordinate click to open, C + Enter to select ---
        win.set_focus()
        time.sleep(0.3)
        mouse.click(button="left", coords=FILTER_DROPDOWN_COORD)
        time.sleep(0.4)
        mouse.click(button="left", coords=FILTER_DROPDOWN_COORD)
        time.sleep(0.4)  # second click opens the dropdown list
        popup.type_keys("C")   # C = Client_Code
        time.sleep(0.2)
        popup.type_keys("{ENTER}")
        time.sleep(0.3)

        # --- Search box: click to focus, set value ---
        search_box = popup.child_window(
            auto_id=popup_config["search_box_auto_id"], control_type="Edit"
        )
        search_box.click_input()
        time.sleep(0.2)
        search_box.set_edit_text(client_code)
        time.sleep(0.2)

        # --- Find button ---
        find_btn = popup.child_window(
            title=popup_config["find_button_title"], control_type="Pane"
        )
        find_btn.click_input()
        time.sleep(0.8)

    except Exception as e:
        raise ItemPickerError(f"Search for client_code '{client_code}' failed: {e}")


def select_first_result(popup, grid_layout):
    """
    Double-clicks the first result row using absolute screen coordinates.
    Confirmed: Enter does NOT select, only double-click works.
    Coordinates in grid_layout["item_picker_popup"]["first_result_row_offset"].
    Must be measured at current RDP resolution with measure_mouse.py.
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
        raise ItemPickerError(
            f"Could not double-click first result row at "
            f"({offset['x']},{offset['y']}): {e}"
        )


def pick_item(win, grid_layout, row_number, client_code):
    """
    Full sequence: open picker, search by client_code, select result.
    Raises ItemPickerError on any failure.
    """
    open_item_picker(win, grid_layout, row_number)
    search_by_client_code(win, grid_layout, client_code)
    popup = _get_popup(win)
    select_first_result(popup, grid_layout)