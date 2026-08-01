# PT-1 Sales Order Automation — Project Documentation

**Last updated:** 2026-07-28
**Owner:** Yusra Faisal, AI Engineer, Printech Packages (Pvt.) Ltd.
**Purpose:** complete handoff context for continuing this project in a new conversation or with a different AI assistant.

**Current stage:** GUI bug fixes and stabilization. The core automation path is built and working on both servers. Two critical GUI bugs have been identified and fixed (2026-07-28): `_check_pause` NameError on second run, and pywinauto stale UIA cache causing ERP connection failure on second run without restarting the browser. The Pause button has been removed from the GUI as it was not needed. The system is now ready for operator use.

---

## 1. What this project is

Printech Packages receives Purchase Orders (POs) from customers as PDFs. Every day, a person manually reads each PDF and re-types the order into Printech's internal ERP system (a legacy Windows desktop application called **PT-1_Sales**) as an "Order Confirmation." This takes ~3 hours of manual work per day.

**Goal:** build an automation tool that:
1. Watches folders (organized by customer and Registered/Unregistered tax status) for dropped PDF POs
2. Parses each PDF (customer-specific parsing logic)
3. Automatically fills a new Order Confirmation in the ERP
4. **Stops before saving** — a human reviews and manually clicks Save
5. Is run by a non-technical person via a simple GUI "Run" button

**Scope right now:** end-to-end for **Coca-Cola Beverages Pakistan Ltd. only** as proof of concept.

---

## 2. Critical constraint: why this is RPA

The ERP has **no exposed database or API** — automation must drive the actual on-screen GUI via Windows UI Automation (pywinauto), running **on the same server** inside the same interactive RDP session where PT-1_Sales is open.

**Two ERP servers (by invoice registration status):**
- **Unofficial server**: handles **Unregistered** invoices. Fully working end-to-end as of 2026-07-22.
- **Official server**: handles **Registered** invoices. Fully working end-to-end as of 2026-07-23.

Both servers use the same codebase. `orchestrator.py` takes a `--server` flag (`--server official` / `--server unofficial`) to load the correct field map, grid layout, and skip fields that don't exist on that server.

**Key differences between servers (all handled in code):**
- `auto_id` values for all Edit controls are +1 on official vs unofficial — handled via separate `erp_field_map_official.json`
- Official server has **no Delivery Date field** — skipped automatically when `--server official`
- Official server Customer PO Date is `found_index=1` (only date field); unofficial is `found_index=2` — handled in `fill_date_field` via server param
- `_safe_focus` click after date fields only runs on unofficial server — on official it was hitting the wrong area

**Production go-live note:** coordinates/auto_ids still need final re-verification before go-live.

---

## 3. Technical environment

- **Dev machine**: Yusra's local machine, VS Code, GitHub push/pull workflow
- **Test server**: reached via RDP at 1280x720 resolution. Group Policy blocks MSI/EXE installers.
  - **Python**: portable/embeddable 3.11.9 at `C:\PyPortable\`
  - **Git**: MinGit (zip-based) at `C:\MinGit\`
  - **pdfplumber**: installed via `C:\PyPortable\python.exe -m pip install pdfplumber`
- **Repo**: private GitHub (`yusrafaisal/Printech_PT1_PO_Automation`)

---

## 4. Architecture

```
Layer 1: Ingestion    — finds PDFs in customer folders (ingest.py)
Layer 2: Parsing      — PDF → structured data (parsers/cocacola.py)
Layer 3: Mapping      — NOT YET NEEDED (client_code from PDF goes directly to ERP picker)
Layer 4: ERP Driver   — structured data → typed into screen (erp_driver/)
Layer 5: Orchestrator — coordinates everything (orchestrator.py)
```

**Scalability:** adding a new customer requires only a new folder + `customers.json` entry + new parser file. All other layers stay unchanged.

### Folder structure

```
PT1_PO_Automation/
├── config/
│   ├── erp_field_map.json              ✅ DONE (unofficial server — verified 2026-07-21)
│   ├── erp_field_map_official.json     ✅ DONE (official server — mapped 2026-07-23, all IDs are +1 vs unofficial)
│   ├── grid_layout_unofficial.json     ✅ DONE (coordinates confirmed 2026-07-21)
│   ├── grid_layout_official.json       ✅ DONE (coordinates confirmed 2026-07-23)
│   └── customers.json                  ✅ DONE (see §7 for schema and multi-server customer code handling)
├── parsers/
│   ├── __init__.py                     ✅ DONE
│   └── cocacola.py                     ✅ DONE, verified against real PDF
├── erp_driver/
│   ├── __init__.py                     ✅ DONE
│   ├── window_control.py               ✅ DONE
│   ├── field_filler.py                 ✅ DONE (server-aware: delivery_date, date found_index, safe_focus all conditional)
│   ├── grid_filler.py                  ✅ DONE, fully verified 2026-07-21; patched 2026-07-23 (clipboard validation, see §6)
│   └── item_picker.py                  ✅ DONE, fully verified 2026-07-21
├── PO_Inbox/
│   └── <Customer Name> - <Customer Code>/
│       └── Registered/     ← official server PDFs go here
│       └── Unregistered/   ← unofficial server PDFs go here
│           └── Done/       (processed PDFs moved here automatically)
│           └── Failed/     (failed PDFs moved here automatically)
├── ingest.py                           ✅ DONE
├── orchestrator.py                     ✅ DONE, end-to-end verified on both servers 2026-07-23
├── gui.py                              ✅ DONE, GUI for running official/unofficial flows
├── test_manual.py                      ✅ DONE (kept for debugging ERP driver only)
└── PROJECT_DOCUMENTATION.md
```

**PO_Inbox folder naming convention:**
```
PO_Inbox/<Customer Name> - <Customer Code>/<Registered|Unregistered>/<PO_number>.pdf
```
- Customer name and code parsed from folder name by splitting on ` - ` (with spaces)
- `ingest.py` uses `re.split(r'\s*-\s*', ...)` so spacing around hyphen is flexible
- Tax status inferred from subfolder name (`Registered` or `Unregistered`)
- Processed PDFs automatically moved to `Done/` or `Failed/` subfolders

---

## 5. What is fully working (as of 2026-07-23, both servers)

### Layer 4: ERP Driver — fully complete and verified on both servers

| Step | What happens | Unofficial | Official |
|------|-------------|------------|---------|
| Connect | pywinauto connects to running PT-1_Sales | ✅ | ✅ |
| Maximize | Window forced to maximized state | ✅ | ✅ |
| Clear + New | Clears form, generates new OC No. | ✅ | ✅ |
| OC Category / OC Type | Dropdown fill via coordinates | ✅ | ✅ |
| Station Code | auto_id=35 (unofficial) / 36 (official) | ✅ | ✅ |
| Customer Code | auto_id=33 (unofficial) / 34 (official) | ✅ | ✅ |
| Customer PO# | auto_id=23 (unofficial) / 24 (official) | ✅ | ✅ |
| Delivery Date | found_index=1, filled | ✅ | skipped (field absent) |
| Customer PO Date | found_index=2 (unofficial) / 1 (official) | ✅ | ✅ |
| Open item picker | Click Code cell row 1 → popup opens | ✅ | ✅ |
| Filter by client code | Set dropdown to Client_Code, type code | ✅ | ✅ |
| Select item | double_click result row → Code + Name populate | ✅ | ✅ |
| Fill Rate Applied | F2 + letter + Tab | ✅ | ✅ |
| Fill Quantity | F2 + value + Tab x2 | ✅ | ✅ |
| Fill Rate | F2 + value + Tab x2 (triggers Amount auto-calc) | ✅ | ✅ |

### Layer 2: Parser — complete for Coca-Cola

| Field | Source | Status |
|-------|--------|--------|
| po_number | `Purch. Order: XXXXXXXXXX` in header | ✅ |
| po_date | `Date: DD.MM.YYYY` in header → DD/MM/YYYY | ✅ |
| client_code | Material column per line item | ✅ |
| description | Description column | ✅ |
| quantity_value | Qty column, comma=thousands separator | ✅ |
| delivery_date | DlvDate column → DD/MM/YYYY | ✅ (used on unofficial only) |
| rate_value | Price column ÷ Unit Qty (702.27 ÷ 1000 = 0.70227) | ✅ |

### Layer 1: Ingestion — complete
- Scans `PO_Inbox` recursively
- Parses customer name + code from folder name
- Looks up customer config from `customers.json`
- Returns list of order dicts ready for processing

### Layer 5: Orchestrator — complete
- End-to-end flow: scan → parse → ERP fill → move PDF
- `--server` flag selects field map, grid layout, and server-specific behavior
- Pauses after each item row for human review
- Stops before Save (human clicks Save manually)
- Failed PDFs moved to `Failed/`, successful to `Done/`

### GUI — complete and stabilized (2026-07-28)
- `gui.py` runs the orchestrator in-thread so the Next control can block the live run at each save point
- Run buttons for `official` (Registered) and `unofficial` (Unregistered) server flows are wired up
- Live log panel and **Next / Discard** workflow are working
- Pause button removed — not needed in operator workflow
- Two bugs fixed in this session (see §6 for details):
  1. `_check_pause` NameError crashing second run
  2. Stale pywinauto UIA cache preventing ERP connection on second run
- `window_control.py` rewritten to use `find_windows(handle=hwnd)` instead of `Application.connect(title_re=...)` to bypass UIA cache on every run

---

## 6. Key implementation details and gotchas

### Official vs unofficial server differences (all resolved)

| Difference | How handled |
|---|---|
| All Edit control auto_ids are +1 on official | Separate `erp_field_map_official.json` |
| No Delivery Date field on official | `fill_top_section` skips it when `server=="official"` |
| Customer PO Date is found_index=1 on official (only date field) | `fill_date_field` takes `server` param, uses correct index |
| `_safe_focus` click after dates breaks on official | Only called when `server=="unofficial"` |

### Item picker popup
- Popup is a **top-level window** (`ThunderRT6FormDC`), NOT a UIA child of the main window
- Its interior controls are **NOT exposed via UIA** (`popup.children()` returns nothing)
- Filter dropdown clicked via coordinate `(263, 900)` — confirmed working despite y=900 appearing off-screen (dropdown opens upward into visible area)
- Search box reached via UIA `auto_id=7` + `set_edit_text()` — confirmed working
- Results grid is `ThunderRT6UserControlDC` — custom-drawn, not addressable via UIA
- Selection via `mouse.double_click(537, 290)`
- **Critical**: `row1_reference_point y=535` — y=530 was 5px too high, caused popup to close without writing code to grid. This was the hardest bug to find.

### Grid tab sequence (confirmed 2026-07-21)
```
Code cell click → popup opens → item selected → Code filled
→ Tab → Name (auto-fills, wait 0.3s)
→ Tab → Rate Applied (ERP takes ~4s to land focus here)
→ F2 + letter + Tab
→ Quantity Kgs → [skip] → Meters → [skip] → Quantity (Pcs)
→ F2 + value + Tab (save) + Tab (move to Rate)
→ F2 + value + Tab + Tab → Amount auto-calculates
```

### RDP input behavior — what works and what doesn't
- `pywinauto.mouse.click/double_click` ✅ works
- `pywinauto.type_keys` ✅ works
- `win32api.mouse_event` / `PostMessage` / `SendInput` ❌ unreliable in RDP — avoid
- `win32gui.EnumChildWindows` ✅ works for inspection

### Coordinates (1280x720, test server, maximized)
- `row1_reference_point`: `(111, 535)` — y=535 is critical (same on both servers)
- `FILTER_DROPDOWN_COORD`: `(263, 900)` — confirmed working on both servers
- `RESULT_ROW_COORD`: `(537, 290)` — first result row after filtering

### Number format in Coca-Cola PDFs
- Quantity: comma = thousands separator → `"3,000,000"` → `3000000`
- Price: comma = decimal separator → `"702,27"` → `702.27`
- Unit qty: period = thousands separator → `"1.000"` → `1000`
- Rate = Price ÷ Unit Qty → `702.27 ÷ 1000 = 0.70227`

### GUI second-run failures (fixed 2026-07-28)

Two bugs caused the GUI to fail on any run after the first, requiring the operator to close Chrome and relaunch the VBS file each time:

**Bug 1: `_check_pause` NameError**
- `orchestrator.py` called `_check_pause()` inside `process_order_location_map()` but never defined it at module level
- `gui.py` monkey-patched `orc._check_pause = gui_check_pause` after `importlib.reload(orc)`, but on second run the reload wiped the patch and left `_check_pause` undefined
- Fix: added `_check_pause()` as a no-op at module level in `orchestrator.py`. GUI still patches it after reload; terminal runs use the no-op.

**Bug 2: Stale pywinauto UIA cache on second `connect()` call**
- `window_control.connect()` used `Application(backend="uia").connect(title_re=pattern)` — this relies on pywinauto's UIA enumeration cache which becomes stale after the first run in the same process
- Even with the ERP window fully visible, the second call would time out after 60s and raise `ERPWindowError`
- Fix: rewrote `connect()` to use `find_windows(title_re=pattern)` (Win32 `EnumWindows`, no UIA cache) to get the `hwnd`, then `Application(backend="uia").connect(handle=hwnd)` — completely bypasses the cache, works on every run

**Also fixed in `gui.py`:**
- Cleaned up the module reload loop (was trying both `mod_name` and `erp_driver.mod_name`, sometimes reloading wrong module)
- Added `traceback.format_exc()` to error handler so full stack traces appear in the log panel
- Removed Pause / Resume button and all related state (`_paused`, `_pause_event`, `/pause`, `/resume` endpoints still present in backend for potential future use but button removed from UI)

### Clipboard-read validation for quantity_kgs (fixed 2026-07-23)
- Symptom: intermittent pywinauto error `Unknown code: inbox_dir` when `grid_filler.py` called `win.type_keys(quantity_kgs)`
- Root cause: clipboard held garbage instead of the number if focus was on the wrong control
- Fix: validate clipboard value parses as float before using; retry up to 3x
- Status: ✅ patched 2026-07-23

---

## 7. customers.json schema and multi-server customer codes

Same customer (e.g. Coca-Cola Multan) has **different customer codes and station codes on official vs unofficial server**. Unregistered POs → unofficial server. Registered POs → official server.

**Recommended approach — separate folder entries per server:**

```
PO_Inbox/
├── COCA COLA MULTAN UNREG - 010200030159/   ← unofficial server customer code
│   └── Unregistered/
└── COCA COLA MULTAN REG - 010200050339/     ← official server customer code
    └── Registered/
```

Each folder maps to its own `customers.json` entry with the correct `customer_code`, `station_code`, and `oc_category` for that server. The operator drops the PDF into the right folder depending on whether it's a Registered or Unregistered PO. `ingest.py` picks up the customer code from the folder name — no code changes needed.

```json
{
  "COCA COLA MULTAN UNREG": {
    "customer_name": "COCA COLA MULTAN UNREG",
    "customer_code": "010200030159",
    "station_code": "11",
    "oc_category": "Un-Registered",
    "oc_type": "Approved",
    "rate_applied_option": "Pcs",
    "unit_column": "Quantity (Pcs)",
    "parser": "cocacola"
  },
  "COCA COLA MULTAN REG": {
    "customer_name": "COCA COLA MULTAN REG",
    "customer_code": "010200050339",
    "station_code": "12",
    "oc_category": "Registered",
    "oc_type": "Approved",
    "rate_applied_option": "Pcs",
    "unit_column": "Quantity (Pcs)",
    "parser": "cocacola"
  }
}
```

The `--server` flag is still passed manually by the operator when running the script, or through the GUI run buttons.

---

## 8. Adding a new customer — checklist

1. **Create folder** in `PO_Inbox/`: `<Customer Name> - <Customer Code>/Registered/` and/or `Unregistered/`
2. **Add entry to `customers.json`** with correct `customer_code`, `station_code`, `oc_category`, `parser`
3. **Write parser** in `parsers/<parsername>.py` — must implement `parse(pdf_path) -> list[dict]` returning one dict per line item with keys: `po_number`, `po_date`, `client_code`, `description`, `quantity_value`, `delivery_date`, `rate_value`
4. **Test parser** standalone: `C:\PyPortable\python.exe parsers\<parsername>.py <path_to_pdf>`
5. **Test end-to-end** with `orchestrator.py --server <official|unofficial>` or the GUI `gui.py` run buttons

Each customer's PDF format is different — the only thing that changes per customer is the parser. Everything else (ERP driver, grid filler, item picker, orchestrator) is reused as-is.

---

## 9. Next steps (in priority order)

1. **Validate GUI end-to-end on both servers** — run a full Registered and Unregistered batch in one GUI session (without restarting Chrome) to confirm the second-run fixes hold in production.

2. **Build parsers for remaining customers** — each new customer needs a parser file. Use `cocacola.py` as the reference implementation. Handle edge cases per customer (multi-page PDFs, different number formats, missing fields).

3. **Verify `customers.json` entries for official server** — confirm correct customer codes and station codes for Registered versions of each customer. Update folder structure and JSON accordingly (see §7).

4. **Add auto-save when ready** — currently the flow stops before Save so a human can review the OC. Once the process is trusted, automate the Save step.

5. **Expand beyond Coca-Cola** — the architecture is ready for new customers; each new customer still needs its own parser and `customers.json` entry.

---

## 10. Useful reference commands (test server)

```powershell
cd C:\Users\erp_support\Desktop\PT1_PO_Automation

# Run full automation — unofficial server (Unregistered invoices)
C:\PyPortable\python.exe orchestrator.py --server unofficial

# Run full automation — official server (Registered invoices)
C:\PyPortable\python.exe orchestrator.py --server official

# Test ERP driver only (no PDF parsing)
C:\PyPortable\python.exe test_manual.py

# Test parser only
C:\PyPortable\python.exe parsers\cocacola.py PO_Inbox\...\4500813090.pdf

# Measure a screen coordinate
C:\PyPortable\python.exe measure_mouse.py

# Enumerate Edit controls on official server (for auto_id mapping)
C:\PyPortable\python.exe -c "
from pywinauto import Application
app = Application(backend='uia').connect(title_re='.*PVT Sales.*')
win = app.top_window()
for ctrl in win.descendants(control_type='Edit'):
    try:
        print(f'auto_id={ctrl.automation_id()!r:10} title={ctrl.window_text()!r:20} rect={ctrl.rectangle()}')
    except:
        pass
"

# Git
C:\MinGit\cmd\git.exe pull
C:\MinGit\cmd\git.exe commit -am "message" && C:\MinGit\cmd\git.exe push
```

---

## 11. Deferred / open questions

- **GUI**: built, two critical bugs fixed 2026-07-28, awaiting final validation on production server
- **Auto-save**: deferred until flow is trusted
- **Other customers**: architecture ready, just needs folder + JSON entry + parser file per customer
- **Pause button**: removed from GUI as not needed; backend endpoints `/pause` and `/resume` still exist if needed in future