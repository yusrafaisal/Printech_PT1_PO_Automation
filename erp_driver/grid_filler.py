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

Confirmed Tab sequence per row:
  Code -> [Name auto-filled, Tab skips it] -> Rate Applied
       -> Quantity Kgs -> Meters -> Quantity (Pcs) -> Rate -> [next row Code]

Rate Applied: type first letter (P/K/M) + Enter to select, then Tab out.
After Rate in row N, Tab automatically moves to Code of row N+1 -- so
rows 2, 3, ... need zero clicks, just item_picker + fill_item_row again.

NOTE ON COORDINATES:
  All coordinates are measured at the ACTUAL RDP session resolution in use
  (currently 1280x720 RDP client). DO NOT apply any scaling -- pywinauto.mouse
  uses the same coordinate space as the RDP session. Re-measure if RDP
  resolution changes.
"""

import time
from pywinauto import mouse


class GridFillError(Exception):
    pass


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

    # After item picker selects item, cursor is on Code cell (item filled).
    # Tab once to move toward Rate Applied.
    # ERP takes 3-4 seconds after Tab to finish moving focus to Rate Applied.
    _tab(win, 1)
    time.sleep(3.5)  # wait for ERP to fully land focus on Rate Applied

    # --- Rate Applied ---
    try:
        win.type_keys(letter_map[rate_applied_option])
        win.type_keys("{ENTER}")
        time.sleep(0.2)
        _tab(win, 1)  # move to Quantity Kgs
    except Exception as e:
        raise GridFillError(f"Rate Applied failed row {row_number}: {e}")

    # --- Quantity columns (Kgs -> Meters -> Pcs): fill target, Tab through rest ---
    target_idx = column_order.index(unit_column)
    for i, col in enumerate(column_order):
        if i == target_idx:
            try:
                win.type_keys("^a")
                win.type_keys(str(quantity_value))
                _tab(win, 1)
            except Exception as e:
                raise GridFillError(f"Quantity fill failed row {row_number} col '{col}': {e}")
        else:
            _tab(win, 1)  # skip this column

    # --- Rate ---
    try:
        win.type_keys("^a")
        win.type_keys(str(rate_value))
        _tab(win, 1)  # moves cursor to Code cell of next row
    except Exception as e:
        raise GridFillError(f"Rate fill failed row {row_number}: {e}")