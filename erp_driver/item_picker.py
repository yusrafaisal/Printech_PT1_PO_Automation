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
  - Results grid NOT addressable via UIA. After Find filters to one result:
    click the delivery_date coordinate (306, 257) which falls behind the popup
    -- popup intercepts this as a click on the results grid row -- then send
    ENTER to confirm. Confirmed working 2026-07-20.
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
FILTER_DROPDOWN_COORD = (263, 900)

# Coordinate that falls behind the popup over the delivery_date field.
# Clicking here is intercepted by the popup as a click on the results grid row.
# From grid_layout.json date_fields.delivery_date, confirmed 2026-07-20.
_RESULT_ROW_CLICK_COORD = (306, 257)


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


def select_first_result(win, grid_layout):
    """
    Selects the first (and only, after filtering) result row.

    Strategy: click the delivery_date coordinate (306, 257) which sits behind
    the popup. The popup intercepts this as a click on the results grid row,
    selecting it. Then send ENTER to confirm and populate Code/Name fields.

    Coordinate double-click on the grid itself is unreliable (custom-drawn
    control). DOWN+ENTER unreliable (focus not on grid after Find).
    This approach confirmed working 2026-07-20.
    """
    try:
        mouse.click(button="left", coords=_RESULT_ROW_CLICK_COORD)
        time.sleep(0.3)
        popup = _get_popup(win)
        popup.type_keys("{ENTER}")
        time.sleep(0.5)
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