"""
window_control.py
Layer 4 (ERP Driver) - handles connecting to PT-1_Sales and getting it into a
known, predictable state before any field-filling happens. Nothing in here
knows anything about PDFs, customers, or item mapping -- it only knows how
to control this one window.
"""

import time
from pywinauto import Application

WINDOW_TITLE_PATTERN = ".*PT-1_Sales.*"

# All grid/popup coordinates were measured with the window MAXIMIZED
# (confirmed 2026-07-14) -- so we enforce maximized state, not a fixed
# custom size, to keep those measurements valid.


class ERPWindowError(Exception):
    """Raised when we can't connect to or control the ERP window reliably."""
    pass


def connect():
    """
    Connects to the running PT-1_Sales instance.
    Raises ERPWindowError if it can't be found -- caller should treat this
    as a hard stop, not something to retry blindly.
    """
    try:
        app = Application(backend="uia").connect(title_re=WINDOW_TITLE_PATTERN)
        win = app.window(title_re=WINDOW_TITLE_PATTERN)
        return app, win
    except Exception as e:
        raise ERPWindowError(f"Could not connect to PT-1_Sales window: {e}")


def enforce_known_window_state(win):
    """
    Forces the window to MAXIMIZED state so every measured coordinate in
    grid_layout.json stays valid (all measurements were taken maximized).
    Call this at the START of every run, before touching any fields.
    """
    try:
        win.maximize()
        time.sleep(0.3)  # let the UI settle
    except Exception as e:
        raise ERPWindowError(f"Could not maximize window: {e}")


def start_new_order(win, field_map):
    """
    Runs the required Clear -> New sequence before filling any fields.
    Confirmed sequence per user: always Clear, then New, which auto-generates
    a fresh OC No.
    """
    buttons = field_map["buttons"]

    clear_btn = win.child_window(title=buttons["clear"], control_type="Pane")
    clear_btn.click_input()
    time.sleep(0.5)

    new_btn = win.child_window(title=buttons["new"], control_type="Pane")
    new_btn.click_input()
    time.sleep(0.5)

    # Caller should verify OC No. field is now populated before proceeding --
    # see verification.py once written.
