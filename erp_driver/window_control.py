"""
window_control.py
Layer 4 (ERP Driver) - handles connecting to PT-1_Sales / PVT Sales and
getting it into a known, predictable state before any field-filling happens.

Two servers:
  unofficial : PT-1_Sales  (unregistered invoices)
  official   : PVT Sales   (registered invoices)
"""

import time
from pywinauto import Application, Desktop


WINDOW_TITLE_PATTERNS = {
    "unofficial": ".*PT-1_Sales.*",
    "official":   ".*PVT Sales.*",
}


class ERPWindowError(Exception):
    pass


def connect(server="unofficial", timeout=60):
    """
    Connects to the running ERP instance for the given server.
    Retries for up to `timeout` seconds so the user has time to switch to
    the ERP window. Prints a countdown so the log shows what is happening.
    Raises ERPWindowError if still not found after timeout.
    """
    pattern = WINDOW_TITLE_PATTERNS.get(server)
    if not pattern:
        raise ERPWindowError(f"Unknown server '{server}' -- must be 'unofficial' or 'official'")

    label = "PVT Sales" if server == "official" else "PT-1_Sales"
    print(f"  Please switch to the {label} window...")
    deadline = time.time() + timeout
    attempt  = 0
    while time.time() < deadline:
        try:
            desktop = Desktop(backend="uia")
            matches = desktop.windows(title_re=pattern, visible_only=False)
            if matches:
                win = matches[0]
                try:
                    app = win.app()
                except Exception:
                    app = Application(backend="uia").connect(handle=win.handle)
                print(f"  ERP window found.")
                return app, win

            app = Application(backend="uia").connect(title_re=pattern, visible_only=False)
            win = app.window(title_re=pattern)
            print(f"  ERP window found.")
            return app, win
        except Exception:
            attempt += 1
            remaining = int(deadline - time.time())
            if remaining > 0 and attempt % 4 == 1:
                print(f"  Please switch to the {label} window... ({remaining}s remaining)")
            time.sleep(3)
    raise ERPWindowError(
        f"Could not connect to ERP window ({server}) after {timeout}s. "
        f"Make sure {label} is open and try again. If it is open, the UIA title may not match the expected pattern."
    )


def enforce_known_window_state(win):
    """Forces window to maximized state so all coordinates stay valid."""
    try:
        win.maximize()
        time.sleep(0.3)
    except Exception as e:
        print(f"  Warning: could not maximize window ({e}) -- continuing anyway")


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