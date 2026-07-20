"""
item_picker.py
Layer 4 (ERP Driver) - drives the "Quick Searching Window - Items
Information..." popup that appears when clicking a Code cell in the Item
Information grid.

Confirmed behavior (2026-07-21, win32 EnumChildWindows dump):
  - Popup is a TOP-LEVEL window (hwnd found via EnumWindows, not child of main).
  - Controls confirmed via win32:
      Filter dropdown : ThunderRT6ComboBox  center (382, 633)
      Search text box : ThunderRT6TextBox   center (645, 593)
      Find button     : PICSOCXButton32     center (258, 665)
      Results grid    : ThunderRT6UserControlDC rect (151,138,1138,563)
  - Results filter via Find button click (not auto-filter).
  - After Find, DOWN arrow + ENTER selects first row.
  - All input via win32api.PostMessage to child hwnds -- bypasses RDP
    focus/foreground issues that break pywinauto type_keys and mouse clicks.
  - hwnds are dynamic (change on app restart) so we find them fresh each call
    by class name via EnumChildWindows.
"""

import time
import win32api
import win32con
import win32gui
from pywinauto import mouse


class ItemPickerError(Exception):
    pass


POPUP_TITLE_PATTERN = r".*Quick Searching Window.*"


def _find_popup_hwnd(timeout=3.0):
    """Find the popup top-level hwnd by title."""
    deadline = time.time() + timeout
    while time.time() < deadline:
        result = []
        def cb(hwnd, _):
            if 'Quick Searching' in win32gui.GetWindowText(hwnd):
                result.append(hwnd)
        win32gui.EnumWindows(cb, None)
        if result:
            return result[0]
        time.sleep(0.2)
    raise ItemPickerError("Popup did not appear after {timeout}s.")


def _get_popup(win, timeout=3.0):
    """For compatibility -- returns pywinauto wrapper (used in open_item_picker)."""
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


def _get_child_hwnd_by_class(parent_hwnd, class_name):
    """Return first child hwnd matching class_name."""
    result = []
    def cb(hwnd, _):
        if win32gui.GetClassName(hwnd) == class_name:
            result.append(hwnd)
    win32gui.EnumChildWindows(parent_hwnd, cb, None)
    return result[0] if result else None


def _post_click(hwnd):
    """Send WM_LBUTTONDOWN/UP to a hwnd -- works regardless of focus."""
    win32api.PostMessage(hwnd, win32con.WM_LBUTTONDOWN, win32con.MK_LBUTTON, 0)
    time.sleep(0.05)
    win32api.PostMessage(hwnd, win32con.WM_LBUTTONUP, 0, 0)


def _post_key(hwnd, vk_code):
    """Send WM_KEYDOWN/UP to a hwnd."""
    win32api.PostMessage(hwnd, win32con.WM_KEYDOWN, vk_code, 0)
    time.sleep(0.05)
    win32api.PostMessage(hwnd, win32con.WM_KEYUP, vk_code, 0)


def _post_text(hwnd, text):
    """Send WM_SETTEXT to set value of a text control directly."""
    win32api.SendMessage(hwnd, win32con.WM_SETTEXT, 0, text)


def open_item_picker(win, grid_layout, row_number):
    """Clicks the Code cell for the given row, waits for popup to appear."""
    from erp_driver.grid_filler import _focus_code_row1
    _focus_code_row1(win, grid_layout)
    time.sleep(0.5)
    return _get_popup(win)


def search_by_client_code(win, grid_layout, client_code):
    """
    Sets filter to Client_Code, types client code, clicks Find.
    Uses PostMessage/SendMessage directly to child hwnds -- no focus needed.
    """
    popup_hwnd = _find_popup_hwnd()

    try:
        # --- Filter dropdown: select "Client_Code" option ---
        combo_hwnd = _get_child_hwnd_by_class(popup_hwnd, 'ThunderRT6ComboBox')
        if not combo_hwnd:
            raise ItemPickerError("Filter dropdown not found.")
        # Open dropdown and select Client_Code by sending CB_SELECTSTRING
        CLIENT_CODE_INDEX = 2  # 0-based index of Client_Code in dropdown
        win32api.SendMessage(combo_hwnd, win32con.CB_SETCURSEL, CLIENT_CODE_INDEX, 0)
        # Notify parent of selection change
        win32api.PostMessage(popup_hwnd, win32con.WM_COMMAND,
                             win32api.MAKELONG(0, win32con.CBN_SELCHANGE),
                             combo_hwnd)
        time.sleep(0.3)

        # --- Search box: set text directly via WM_SETTEXT ---
        textbox_hwnd = _get_child_hwnd_by_class(popup_hwnd, 'ThunderRT6TextBox')
        if not textbox_hwnd:
            raise ItemPickerError("Search text box not found.")
        _post_text(textbox_hwnd, client_code)
        time.sleep(0.2)

        # --- Find button: click via PostMessage ---
        find_hwnd = None
        def cb(hwnd, _):
            nonlocal find_hwnd
            if (win32gui.GetClassName(hwnd) == 'PICSOCXButton32' and
                    win32gui.GetWindowText(hwnd) == 'Find'):
                find_hwnd = hwnd
        win32gui.EnumChildWindows(popup_hwnd, cb, None)
        if not find_hwnd:
            raise ItemPickerError("Find button not found.")
        _post_click(find_hwnd)
        time.sleep(0.8)

    except ItemPickerError:
        raise
    except Exception as e:
        raise ItemPickerError(f"Search for client_code '{client_code}' failed: {e}")


def select_first_result(win, grid_layout):
    """
    Sends DOWN + ENTER to the results grid hwnd via PostMessage.
    No focus/foreground required.
    """
    try:
        popup_hwnd = _find_popup_hwnd()

        grid_hwnd = _get_child_hwnd_by_class(popup_hwnd, 'ThunderRT6UserControlDC')
        if not grid_hwnd:
            raise ItemPickerError("Results grid not found.")

        _post_key(grid_hwnd, win32con.VK_DOWN)
        time.sleep(0.5)
        _post_key(grid_hwnd, win32con.VK_RETURN)
        time.sleep(1.5)

    except ItemPickerError:
        raise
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