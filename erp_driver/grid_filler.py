"""
grid_filler.py
Layer 4 (ERP Driver) - fills the Item Information grid using keyboard
navigation. The grid does not expose individual cells to UI Automation,
but Tab navigation works reliably between cells (confirmed live 2026-07-16).

Strategy:
  - ONE coordinate click to focus Code cell row 1 (unavoidable -- no other
    way to enter the grid from outside it).
  - ALL subsequent navigation is Tab-driven. No coordinates for any other
    cell, any other row.

Confirmed Tab sequence per row (2026-07-21):
  Code -> Tab -> Name (auto-fills, ~0.3s)
       -> Tab -> Rate Applied (ERP takes ~4s to land focus)
       -> F2 to activate -> type letter -> Tab
       -> Quantity Kgs -> F2 -> type -> Tab -> Tab (2 tabs to move to Rate)
       -> Meters -> Tab -> Tab
       -> Quantity (Pcs) -> F2 -> type -> Tab (save) -> Tab (move to Rate)
       -> Rate -> F2 -> type -> Tab -> Tab -> Amount auto-calculates

Schedule Date box (top right, confirmed 2026-07-22):
  - Quantity Kgs cell in item grid row 1: coordinate (900, 535) -- read via Ctrl+C
  - Schedule Date Quantity field row 1:   coordinate (1100, 300)
  - Schedule Date auto-fills -- do not touch it
  - Quantity field: F2 -> type kgs_value -> Tab -> Tab -> F2 -> type pcs_value -> Tab

NOTE:
  - ENTER shifts to next cell in this grid -- use TAB only.
  - F2 activates cell for editing (required for dropdown + quantity + rate).
  - Quantity cells need 2 Tabs: first saves value, second moves to next cell.
  - row1_reference_point y=535 confirmed correct 2026-07-21.
"""

import time
import win32clipboard
from pywinauto import mouse


class GridFillError(Exception):
    pass


# Coordinates confirmed 2026-07-22 at 1280x720 RDP, maximized
QUANTITY_KGS_CELL_COORD   = (900, 535)   # item grid row 1, Quantity Kgs cell
SCHEDULE_QUANTITY_COORD   = (1100, 300)  # Schedule Date box row 1, Quantity field


def _focus_code_row1(win, grid_layout):
    """
    Single click on Code cell row 1 to open the item picker popup.
    Only ever called once per order (for row 1). Rows 2+ are reached via Tab.
    Single click confirmed to open popup (double-click opens two popups -- avoid).
    """
    ref = grid_layout["item_information_grid"]["row1_reference_point"]
    x, y = ref["x"], ref["y"]
    try:
        win.set_focus()
        time.sleep(0.5)
        mouse.click(button="left", coords=(x, y))
        time.sleep(0.8)  # give popup time to appear
    except Exception as e:
        raise GridFillError(f"Could not click Code cell row 1 at ({x},{y}): {e}")


def _tab(win, count=1):
    for _ in range(count):
        win.type_keys("{TAB}")
        time.sleep(0.15)


def _read_clipboard():
    """Read current clipboard text content."""
    win32clipboard.OpenClipboard()
    try:
        data = win32clipboard.GetClipboardData(win32clipboard.CF_UNICODETEXT)
    except Exception:
        data = ""
    finally:
        win32clipboard.CloseClipboard()
    return data.strip()


def fill_schedule_date_row1(win, quantity_pcs):
    """
    Fills the Schedule Date box row 1 after item grid row 1 is complete.

    Sequence:
      1. Click Quantity Kgs cell in item grid row 1 → Ctrl+A, Ctrl+C to read value
      2. Click Schedule Date Quantity field → F2 → paste kgs value → Tab → Tab
      3. F2 → type quantity_pcs → Tab

    Args:
        quantity_pcs : int/float from parser (e.g. 3000000)
    """
    try:
        # --- Read Quantity Kgs from item grid (retry up to 3 times) ---
        quantity_kgs = ""
        for attempt in range(3):
            mouse.click(button="left", coords=QUANTITY_KGS_CELL_COORD)
            time.sleep(0.5)
            win.type_keys("{F2}")   # enter edit mode
            time.sleep(0.5)         # wait for edit mode to activate
            win.type_keys("^a")
            time.sleep(0.2)
            win.type_keys("^c")
            time.sleep(0.5)         # wait for clipboard to be written
            quantity_kgs = _read_clipboard()
            win.type_keys("{ESC}")  # exit edit mode without changing value
            time.sleep(0.3)
            if quantity_kgs:
                break
            print(f"  Clipboard empty on attempt {attempt + 1}, retrying...")
            time.sleep(0.5)
        if not quantity_kgs:
            raise GridFillError("Clipboard empty after 3 attempts reading Quantity Kgs cell.")

        # --- Fill Schedule Date Quantity field ---
        mouse.click(button="left", coords=SCHEDULE_QUANTITY_COORD)
        time.sleep(0.3)
        win.type_keys("{F2}")
        time.sleep(0.2)
        win.type_keys("^a")
        win.type_keys(quantity_kgs)
        _tab(win, 1)    # save
        time.sleep(0.3)
        _tab(win, 1)    # move to Pcs
        time.sleep(0.3)

        # --- Fill Schedule Date Pcs field ---
        win.type_keys("{F2}")
        time.sleep(0.2)
        win.type_keys("^a")
        win.type_keys(str(quantity_pcs))
        _tab(win, 1)    # confirm
        time.sleep(0.3)

    except GridFillError:
        raise
    except Exception as e:
        raise GridFillError(f"fill_schedule_date_row1 failed: {e}")


def fill_item_row(win, grid_layout, row_number, rate_applied_option, unit_column, quantity_value, rate_value):
    """
    Fills Rate Applied, the correct quantity column, and Rate for one row.

    IMPORTANT -- cursor must already be on the Code cell for this row when
    called. For row 1: call _focus_code_row1() first, then item_picker,
    then this. For rows 2+: after the previous row's Rate Tab, cursor is
    already on next Code -- just call item_picker then this again.

    Args:
        rate_applied_option : "Pcs", "Kgs", or "Meters"
        unit_column         : "Quantity (Pcs)", "Quantity Kgs", or "Meters"
        quantity_value      : numeric
        rate_value          : numeric (already adjusted, e.g. PO price / 1000)
    """
    letter_map = {"Pcs": "P", "Kgs": "K", "Meters": "M"}
    if rate_applied_option not in letter_map:
        raise GridFillError(
            f"Unknown rate_applied_option '{rate_applied_option}' -- must be Pcs, Kgs, or Meters"
        )

    column_order = ["Quantity Kgs", "Meters", "Quantity (Pcs)"]
    if unit_column not in column_order:
        raise GridFillError(
            f"Unknown unit_column '{unit_column}' -- must be one of {column_order}"
        )

    # Tab sequence: Code -> Name (auto-fills) -> Rate Applied (ERP slow ~4s)
    _tab(win, 1)        # Code -> Name
    time.sleep(0.3)     # let Name auto-fill
    _tab(win, 1)        # Name -> Rate Applied
    time.sleep(4.0)     # wait for ERP to land focus on Rate Applied

    # --- Rate Applied: F2 to activate dropdown, type letter, Tab to move on ---
    try:
        win.type_keys("{F2}")
        time.sleep(0.3)
        win.type_keys(letter_map[rate_applied_option])
        time.sleep(0.2)
        _tab(win, 1)    # move to Quantity Kgs
        time.sleep(0.5)
    except Exception as e:
        raise GridFillError(f"Rate Applied failed row {row_number}: {e}")

    # --- Quantity columns (Kgs -> Meters -> Pcs): fill target, Tab through rest ---
    target_idx = column_order.index(unit_column)
    for i, col in enumerate(column_order):
        if i == target_idx:
            try:
                win.type_keys("{F2}")
                time.sleep(0.2)
                win.type_keys("^a")
                win.type_keys(str(quantity_value))
                _tab(win, 1)    # first Tab -- saves value, stays on cell
                time.sleep(0.5)
                _tab(win, 1)    # second Tab -- moves to Rate
                time.sleep(1.0)
            except Exception as e:
                raise GridFillError(f"Quantity fill failed row {row_number} col '{col}': {e}")
        else:
            _tab(win, 1)  # skip this column

    # --- Rate: F2 to activate, select all, type value, Tab to next row ---
    try:
        win.type_keys("{F2}")
        time.sleep(0.2)
        win.type_keys("^a")
        win.type_keys(str(rate_value))
        _tab(win, 1)    # first Tab after Rate
        time.sleep(0.5)
        _tab(win, 1)    # second Tab -- triggers Amount auto-calculation
    except Exception as e:
        raise GridFillError(f"Rate fill failed row {row_number}: {e}")