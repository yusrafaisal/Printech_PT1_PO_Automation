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
       -> Rate -> F2 -> type -> Tab -> [next row Code]

NOTE:
  - ENTER shifts to next cell in this grid -- use TAB only.
  - F2 activates cell for editing (required for dropdown + quantity + rate).
  - Quantity cells need 2 Tabs: first saves value, second moves to next cell.
  - row1_reference_point y=535 confirmed correct 2026-07-21.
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