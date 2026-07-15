"""
test_manual.py
NOT part of the final system -- this is a throwaway smoke test to confirm
the erp_driver modules actually work against the live PT-1_Sales screen
before we build the parser/orchestrator on top of them.

Run this from the project root:
    C:\\PyPortable\\python.exe test_manual.py

Prerequisites:
    - PT-1_Sales is open and logged in
    - You are on the Order Confirmation Information screen
    - No leftover popups open from earlier testing

Each step pauses so you can visually confirm it worked before continuing.
If a step fails, the error message tells you which module/function broke --
report that back so we can fix the specific piece, not the whole thing.
"""

import json
import sys
import os

# Portable/embeddable Python doesn't always auto-add the running script's
# own folder to the import path the way a normal install does -- make it
# explicit so `from erp_driver import ...` below can find it regardless.
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from erp_driver import window_control, field_filler, item_picker

# --- Load config ---
with open("config/erp_field_map.json") as f:
    field_map = json.load(f)

with open("config/grid_layout.json") as f:
    grid_layout = json.load(f)


def pause(msg):
    input(f"\n>>> {msg}\n>>> Press Enter to continue (or Ctrl+C to stop)...")


print("=== STEP 1: Connect to PT-1_Sales ===")
try:
    app, win = window_control.connect()
    print("Connected OK.")
except window_control.ERPWindowError as e:
    print(f"FAILED: {e}")
    sys.exit(1)

print("\n=== STEP 2: Maximize window ===")
try:
    window_control.enforce_known_window_state(win)
    print("Window maximized.")
except window_control.ERPWindowError as e:
    print(f"FAILED: {e}")
    sys.exit(1)
pause("Check: is the PT-1_Sales window now maximized on screen?")

print("\n=== STEP 3: Clear + New ===")
try:
    window_control.start_new_order(win, field_map)
    print("Clear + New clicked.")
except Exception as e:
    print(f"FAILED: {e}")
    sys.exit(1)
pause("Check: did OC No. get auto-generated? Is the form otherwise empty?")

print("\n=== STEP 4: Fill top-section test values ===")
test_order_data = {
    "station_code": "11",
    "customer_code": "010200030047",
    "customer_po_number": "TEST4500813090",
}
try:
    field_filler.fill_top_section(win, field_map, test_order_data)
    print("Top fields filled (dates skipped in this test -- separate check).")
except field_filler.FieldFillError as e:
    print(f"FAILED: {e}")
    sys.exit(1)
pause("Check: Station Code=11, Customer Code=010200030047, Customer P.O.#=TEST4500813090 -- all correct on screen?")

print("\n=== STEP 5: Pick an item (row 1, using a known Client_Code from your export) ===")
test_client_code = input("Enter a Client_Code from your item master to test with (e.g. 410-003-490): ").strip()
try:
    item_picker.pick_item(win, grid_layout, row_number=1, client_code=test_client_code)
    print("Item picker sequence completed.")
except item_picker.ItemPickerError as e:
    print(f"FAILED: {e}")
    sys.exit(1)
pause("Check: did row 1's Code/Name populate correctly in the Item Information table?")

print("\n=== ALL STEPS COMPLETED ===")
print("If everything above looked correct on screen, the driver layer is confirmed working.")
print("DO NOT click Save -- this was test data. Click Clear or close without saving.")