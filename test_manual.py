"""
test_manual.py
Throwaway smoke test -- confirms every erp_driver module works against the
live PT-1_Sales screen before the parser/orchestrator is built on top.

Run from project root:
    C:\\PyPortable\\python.exe test_manual.py

Prerequisites:
  - PT-1_Sales open and logged in, on the Order Confirmation Information screen
  - No leftover popups from earlier testing
"""

import json
import sys
import os

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from erp_driver import window_control, field_filler, grid_filler, item_picker


def pause(msg):
    input(f"\n>>> {msg}\n>>> Press Enter to continue (or Ctrl+C to stop)...")


with open("config/erp_field_map.json") as f:
    field_map = json.load(f)

with open("config/grid_layout.json") as f:
    grid_layout = json.load(f)


# ── STEP 1: Connect ──────────────────────────────────────────────────────────
print("=== STEP 1: Connect to PT-1_Sales ===")
try:
    app, win = window_control.connect()
    print("Connected OK.")
except window_control.ERPWindowError as e:
    print(f"FAILED: {e}"); sys.exit(1)

# ── STEP 2: Maximize ─────────────────────────────────────────────────────────
print("\n=== STEP 2: Maximize window ===")
try:
    window_control.enforce_known_window_state(win)
    print("Window maximized.")
except window_control.ERPWindowError as e:
    print(f"FAILED: {e}"); sys.exit(1)
pause("Check: PT-1_Sales window maximized?")

# ── STEP 3: Clear + New ──────────────────────────────────────────────────────
print("\n=== STEP 3: Clear + New ===")
try:
    window_control.start_new_order(win, field_map)
    print("Clear + New clicked.")
except Exception as e:
    print(f"FAILED: {e}"); sys.exit(1)
pause("Check: OC No. auto-generated? Form otherwise empty?")

# ── STEP 4: Fill top section (including dates) ────────────────────────────────
print("\n=== STEP 4: Fill top-section fields (Station, Customer, PO#, Dates) ===")
test_order_data = {
    "station_code":       "11",
    "customer_code":      "010200030047",
    "customer_po_number": "TEST4500813090",
    "delivery_date":      "10/05/2026",
    "customer_po_date":   "02/04/2026",
}
try:
    field_filler.fill_top_section(win, field_map, test_order_data)
    print("Top fields filled.")
except field_filler.FieldFillError as e:
    print(f"FAILED: {e}"); sys.exit(1)
pause(
    "Check on screen:\n"
    "  Station Code = 11  (name 'PT1 - Dispatch' should appear beside it)\n"
    "  Customer Code = 010200030047  (name 'COCA'COLA (KARACHI)' beside it)\n"
    "  Customer P.O.# = TEST4500813090\n"
    "  Delivery Date = 10/05/2026\n"
    "  Customer PO Date = 02/04/2026\n"
    "All correct?"
)

# ── STEP 5: Item row 1 ───────────────────────────────────────────────────────
print("\n=== STEP 5: Fill item row 1 ===")

print("\nStep 5a: Clicking Code cell row 1 to focus the grid...")
try:
    grid_filler._focus_code_row1(win, grid_layout)
    print("Click sent.")
except grid_filler.GridFillError as e:
    print(f"FAILED: {e}"); sys.exit(1)

print("\nStep 5b: Locating item picker popup...")
try:
    popup = item_picker._get_popup(win)
    print("Popup found.")
except item_picker.ItemPickerError as e:
    print(f"FAILED: {e}")
    print("If popup was visually open but this failed -> title mismatch, different problem.")
    sys.exit(1)
pause("Check: did the Quick Searching Window popup open on screen?")

test_client_code = input("Enter a Client_Code to test with (e.g. 410-005-755): ").strip()
try:
    item_picker.search_by_client_code(win, grid_layout, test_client_code)
    print("Search + Find completed.")
except item_picker.ItemPickerError as e:
    print(f"FAILED: {e}"); sys.exit(1)
pause("Check: popup filtered to one matching item?")

try:
    item_picker.select_first_result(popup, grid_layout)
    print("Double-click on result sent.")
except item_picker.ItemPickerError as e:
    print(f"FAILED: {e}"); sys.exit(1)
pause("Check: Code + Name populated in row 1 of Item Information grid?")

print("\nStep 5c: Filling Rate Applied, Quantity, Rate for row 1...")
try:
    grid_filler.fill_item_row(
        win,
        grid_layout,
        row_number=1,
        rate_applied_option="Pcs",
        unit_column="Quantity (Pcs)",
        quantity_value=3000000,
        rate_value=0.70227,   # 702.27 / 1000 per Coca-Cola rate rule
    )
    print("Row 1 filled.")
except grid_filler.GridFillError as e:
    print(f"FAILED: {e}"); sys.exit(1)
pause(
    "Check row 1:\n"
    "  Rate Applied = Pcs\n"
    "  Quantity (Pcs) = 3000000\n"
    "  Rate = 0.70227\n"
    "  Amount = auto-calculated by ERP\n"
    "All correct?"
)

print("\n=== ALL STEPS COMPLETED ===")
print("If everything looked correct, the full driver layer is confirmed working.")
print("DO NOT click Save -- this was test data. Click Clear or close without saving.")