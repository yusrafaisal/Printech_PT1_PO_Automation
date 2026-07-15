"""
grid_filler.py
Layer 4 (ERP Driver) - fills the Item Information grid. This grid does not
expose individual cells to UI Automation (confirmed via control_dump.txt),
so this is the one part of the system that's coordinate-based rather than
auto_id-based. All fragility from that tradeoff is isolated to this single
file plus config/grid_layout.json -- nothing else in the system needs to
know or care that this part works differently.
"""

import time


class GridFillError(Exception):
    pass


def _to_window_relative(win, abs_x, abs_y):
    """
    Converts an absolute screen coordinate (what measure_mouse.py reports)
    into a coordinate relative to the window's own top-left corner (what
    pywinauto's click_input(coords=...) actually expects).

    This is necessary regardless of enforce_known_window_state() -- window
    decorations (title bar, borders) mean the window's rect top-left is
    never exactly the same as its client area origin, and we shouldn't
    assume the window sits at screen (0,0) even when "maximized."
    """
    rect = win.rectangle()
    return abs_x - rect.left, abs_y - rect.top


def _cell_position(win, grid_layout, column_name, row_number):
    """
    Calculates the window-relative coordinate for a given column/row in the
    Item Information grid, based on the measured reference point + offsets.
    The reference point in grid_layout.json is stored as an ABSOLUTE screen
    coordinate (as measured by measure_mouse.py) and converted here.
    """
    grid = grid_layout["item_information_grid"]
    ref = grid["row1_reference_point"]
    row_height = grid["row_height_px"]

    if column_name not in grid["columns_offset_from_code"]:
        raise GridFillError(f"Unknown column '{column_name}' -- not in grid_layout.json")

    col_offset = grid["columns_offset_from_code"][column_name]
    row_offset = (row_number - 1) * row_height

    abs_x = ref["x"] + col_offset
    abs_y = ref["y"] + row_offset
    return _to_window_relative(win, abs_x, abs_y)


def click_cell(win, grid_layout, column_name, row_number):
    x, y = _cell_position(win, grid_layout, column_name, row_number)
    try:
        win.click_input(coords=(x, y))
        time.sleep(0.2)
    except Exception as e:
        raise GridFillError(f"Could not click {column_name} row {row_number} at ({x},{y}): {e}")


def set_rate_applied(win, grid_layout, row_number, unit_option):
    """
    unit_option should be one of: "Pcs", "Kgs", "Meters"
    Confirmed working pattern: click to open dropdown, type first letter, Enter.
    """
    options = grid_layout["rate_applied_dropdown"]["options"]
    if unit_option not in options:
        raise GridFillError(f"Unknown unit option '{unit_option}' for Rate Applied")

    first_letter = options[unit_option]
    click_cell(win, grid_layout, "Rate Applied", row_number)
    try:
        win.type_keys(first_letter)
        win.type_keys("{ENTER}")
    except Exception as e:
        raise GridFillError(f"Could not set Rate Applied to '{unit_option}': {e}")


def set_quantity(win, grid_layout, row_number, unit_column, quantity_value):
    """
    unit_column must match the Rate Applied selection: "Quantity (Pcs)",
    "Quantity Kgs", or "Meters" -- caller (Layer 3/orchestrator) is
    responsible for picking the right column based on the item's unit.
    """
    click_cell(win, grid_layout, unit_column, row_number)
    try:
        win.type_keys("^a")  # select any existing value first
        win.type_keys(str(quantity_value))
        win.type_keys("{TAB}")
    except Exception as e:
        raise GridFillError(f"Could not set quantity in '{unit_column}' row {row_number}: {e}")


def set_rate(win, grid_layout, row_number, rate_value):
    """
    rate_value should already be adjusted per customer rules (e.g. Coca-Cola
    PO price / 1000) -- that adjustment happens in Layer 3, not here.
    """
    click_cell(win, grid_layout, "Rate", row_number)
    try:
        win.type_keys("^a")
        win.type_keys(str(rate_value))
        win.type_keys("{TAB}")
    except Exception as e:
        raise GridFillError(f"Could not set rate in row {row_number}: {e}")


def fill_item_row(win, grid_layout, row_number, unit_column, quantity, rate, rate_applied_option):
    """
    High-level convenience function: fills Rate Applied, Quantity, and Rate
    for a given row. Does NOT handle the item_code selection (Code cell) --
    that goes through item_picker.py first, since it opens a popup.
    """
    set_rate_applied(win, grid_layout, row_number, rate_applied_option)
    set_quantity(win, grid_layout, row_number, unit_column, quantity)
    set_rate(win, grid_layout, row_number, rate)
