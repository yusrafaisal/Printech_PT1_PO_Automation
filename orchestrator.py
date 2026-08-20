"""
orchestrator.py — Layer 5.
Scans PO_Inbox, parses PDFs and Excel order sheets, writes Excel output.
No ERP interaction in this version.

Usage:
    python orchestrator.py --server official
    python orchestrator.py --server unofficial
"""

import argparse
import importlib
import os
import shutil
import traceback
from datetime import date

import ingest
from excel_writer import write_excel

import sys
if getattr(sys, 'frozen', False):
    # --onedir: exe is at <project_root>/PT1_PO_Automation/PT1_PO_Automation.exe
    # go two levels up (exe -> inner folder -> project root)
    BASE_DIR = os.path.dirname(os.path.dirname(sys.executable))
else:
    BASE_DIR = os.path.dirname(os.path.abspath(__file__))


def _check_pause():
    """No-op for terminal runs. GUI monkey-patches this after reload."""
    pass


def run(server: str, pause_check=None) -> tuple[int, int]:
    """
    Main entry point.
    Returns (success_count, fail_count).
    """
    global _check_pause
    if pause_check:
        _check_pause = pause_check

    assert server in ("official", "unofficial"), f"Unknown server: {server}"

    # determine which tax status folder to scan
    tax_status = "Registered" if server == "official" else "Unregistered"

    print(f"[orchestrator] Starting — server={server}, tax_status={tax_status}")

    # ── ingest ───────────────────────────────────────────────────────────────
    po_inbox = os.path.join(BASE_DIR, "PO_Inbox")
    file_list = ingest.scan(po_inbox, tax_status=tax_status)

    if not file_list:
        print("[orchestrator] No files found.")
        return 0, 0

    print(f"[orchestrator] Found {len(file_list)} file(s).")

    # ── parse ────────────────────────────────────────────────────────────────
    all_orders = []
    failed_pdfs = []

    for entry in file_list:
        _check_pause()
        file_path     = entry["file_path"]
        customer_name = entry["customer_name"]
        parser_name   = entry["parser"]

        try:
            parser_mod = importlib.import_module(f"parsers.{parser_name}")
            line_items = parser_mod.parse(file_path)

            for item in line_items:
                item["customer_name"] = customer_name   # inject for customer lookup

            all_orders.extend(line_items)
            print(f"[OK] Parsed {os.path.basename(file_path)} → {len(line_items)} item(s)")

        except Exception:
            print(f"[FAIL] {os.path.basename(file_path)}\n{traceback.format_exc()}")
            failed_pdfs.append(file_path)
            _move_file(file_path, "Failed")
            continue

        _move_file(file_path, "Completed")

    if not all_orders:
        print("[orchestrator] No orders parsed successfully.")
        return 0, len(failed_pdfs)

    # ── write excel ──────────────────────────────────────────────────────────
    _check_pause()
    try:
        out_path = write_excel(all_orders, server=server, base_dir=BASE_DIR)
        print(f"[orchestrator] Excel written: {out_path}")
    except Exception:
        print(f"[FAIL] Excel write failed:\n{traceback.format_exc()}")
        return len(all_orders), len(failed_pdfs)

    success = len(file_list) - len(failed_pdfs)
    return success, len(failed_pdfs)


def _move_file(file_path: str, subfolder: str):
    """
    Move file from PO_Inbox/To Do/<customer>/<tax_status>/file.pdf
                to PO_Inbox/Completed/<customer>/<tax_status>/file.pdf  (or Failed/)
    """
    # file_path: .../PO_Inbox/To Do/<customer>/<tax_status>/file.pdf
    tax_dir      = os.path.dirname(file_path)          # .../To Do/<customer>/<tax_status>
    customer_dir = os.path.dirname(tax_dir)            # .../To Do/<customer>
    customer_name = os.path.basename(customer_dir)
    tax_status    = os.path.basename(tax_dir)
    po_inbox      = os.path.dirname(os.path.dirname(customer_dir))  # .../PO_Inbox

    dest_dir = os.path.join(po_inbox, subfolder, customer_name, tax_status)
    os.makedirs(dest_dir, exist_ok=True)
    dest = os.path.join(dest_dir, os.path.basename(file_path))
    if os.path.exists(dest):
        base, ext = os.path.splitext(os.path.basename(file_path))
        dest = os.path.join(dest_dir, f"{base}_{date.today().isoformat()}{ext}")
    shutil.move(file_path, dest)
    print(f"[move] {os.path.basename(file_path)} → {subfolder}/{customer_name}/{tax_status}/")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--server", required=True, choices=["official", "unofficial"])
    args = parser.parse_args()
    ok, fail = run(args.server)
    print(f"\nDone. Success={ok}  Failed={fail}")