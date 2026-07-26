"""
window_control.py
Layer 4 (ERP Driver) - handles connecting to PT-1_Sales / PVT Sales and
getting it into a known, predictable state before any field-filling happens.

Two servers:
  unofficial : PT-1_Sales  (unregistered invoices)
  official   : PVT Sales   (registered invoices)
"""

import time
from pywinauto import Application


WINDOW_TITLE_PATTERNS = {
    "unofficial": ".*PT-1_Sales.*",
    "official":   ".*PVT Sales.*",
}


class ERPWindowError(Exception):
    pass


def connect(server="unofficial"):
    """
    Connects to the running ERP instance for the given server.
    Raises ERPWindowError if it can't be found.
    """
    pattern = WINDOW_TITLE_PATTERNS.get(server)
    if not pattern:
        raise ERPWindowError(f"Unknown server '{server}' -- must be 'unofficial' or 'official'")
    try:
        app = Application(backend="uia").connect(title_re=pattern)
        win = app.window(title_re=pattern)
        return app, win
    except Exception as e:
        raise ERPWindowError(f"Could not connect to ERP window ({server}): {e}")


def enforce_known_window_state(win):
    """Forces window to maximized state so all coordinates stay valid."""
    try:
        win.maximize()
        time.sleep(0.3)
    except Exception as e:
        raise ERPWindowError(f"Could not maximize window: {e}")


def focus_erp(win):
    """Bring ERP window to foreground. Always call before any clicks."""
    try:
        win.set_focus()
        time.sleep(0.5)
    except Exception:
        pass

def start_new_order(win, field_map):
    """Runs Clear -> New sequence to start a fresh Order Confirmation."""
    focus_erp(win)   # always grab focus before touching the ERP

    buttons = field_map["buttons"]

    clear_btn = win.child_window(title=buttons["clear"], control_type="Pane")
    clear_btn.click_input()
    time.sleep(0.3)

    new_btn = win.child_window(title=buttons["new"], control_type="Pane")
    new_btn.click_input()
    time.sleep(0.8)