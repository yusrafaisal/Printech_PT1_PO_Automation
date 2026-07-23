# PT-1 Sales Order Automation — Project Documentation

**Last updated:** 2026-07-23
**Owner:** Yusra Faisal, AI Engineer, Printech Packages (Pvt.) Ltd.
**Purpose:** complete handoff context for continuing this project in a new conversation or with a different AI assistant.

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
- **Unofficial server**: handles **Unregistered** invoices. This is where all development happened (`PTP-ERP-DBX-Test`, Windows Server 2016, IP `192.168.40.28`). Fully working end-to-end as of 2026-07-22.
- **Official server**: handles **Registered** invoices. New GUI window, almost identical layout to the unofficial server but with different control `auto_id`s (confirmed at least for Station Code). Work just starting as of 2026-07-23 — see §8.

`orchestrator.py` now takes a `--server` flag (`--server official` / `--server unofficial`) to target the right ERP instance and (once built) the right field map.

**Production go-live note:** coordinates/auto_ids for whichever server(s) go to production still need final re-verification before go-live.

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
│   │                                    ⏳ TODO: separate map needed for official server (auto_ids differ)
│   ├── grid_layout.json                ✅ DONE (coordinates confirmed 2026-07-21, unofficial server only)
│   └── customers.json                  ✅ DONE
├── parsers/
│   ├── __init__.py                     ✅ DONE
│   └── cocacola.py                     ✅ DONE, verified against real PDF
├── erp_driver/
│   ├── __init__.py                     ✅ DONE
│   ├── window_control.py               ✅ DONE
│   ├── field_filler.py                 ✅ DONE
│   ├── grid_filler.py                  ✅ DONE, fully verified 2026-07-21; patched 2026-07-23 (clipboard validation, see §6)
│   └── item_picker.py                  ✅ DONE, fully verified 2026-07-21
├── PO_Inbox/
│   └── COCA COLA   MULTAN) - 010200030159/
│       └── Registered/
│           └── Done/                   (processed PDFs moved here automatically)
│           └── Failed/                 (failed PDFs moved here automatically)
├── ingest.py                           ✅ DONE
├── orchestrator.py                     ✅ DONE, end-to-end verified 2026-07-22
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

## 5. What is fully working (as of 2026-07-22, unofficial server)

### Layer 4: ERP Driver — fully complete and verified

| Step | What happens | Status |
|------|-------------|--------|
| Connect | pywinauto connects to running PT-1_Sales | ✅ |
| Maximize | Window forced to maximized state | ✅ |
| Clear + New | Clears form, generates new OC No. | ✅ |
| Fill top section | OC Category, OC Type, Station Code, Customer Code, PO#, Delivery Date, Customer PO Date | ✅ |
| Open item picker | Click Code cell row 1 → popup opens | ✅ |
| Filter by client code | Set dropdown to Client_Code, type code, auto-filter to 1 result | ✅ |
| Select item | double_click result row → Code + Name populate in grid | ✅ |
| Fill Rate Applied | F2 to activate, type letter (P/K/M), Tab | ✅ |
| Fill Quantity | F2, type value, Tab x2 | ✅ |
| Fill Rate | F2, type value, Tab x2 (triggers Amount auto-calc) | ✅ |

### Layer 2: Parser — complete for Coca-Cola

| Field | Source | Status |
|-------|--------|--------|
| po_number | `Purch. Order: XXXXXXXXXX` in header | ✅ |
| po_date | `Date: DD.MM.YYYY` in header → DD/MM/YYYY | ✅ |
| client_code | Material column per line item | ✅ |
| description | Description column | ✅ |
| quantity_value | Qty column, comma=thousands separator | ✅ |
| delivery_date | DlvDate column → DD/MM/YYYY | ✅ |
| rate_value | Price column ÷ Unit Qty (702.27 ÷ 1000 = 0.70227) | ✅ |

### Layer 1: Ingestion — complete
- Scans `PO_Inbox` recursively
- Parses customer name + code from folder name
- Looks up customer config from `customers.json`
- Returns list of order dicts ready for processing

### Layer 5: Orchestrator — complete
- End-to-end flow: scan → parse → ERP fill → move PDF
- Pauses after each item row for human review
- Stops before Save (human clicks Save manually)
- Failed PDFs moved to `Failed/`, successful to `Done/`
- Run with: `C:\PyPortable\python.exe orchestrator.py`

---

## 6. Key implementation details and gotchas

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
- `row1_reference_point`: `(111, 535)` — y=535 is critical
- `FILTER_DROPDOWN_COORD`: `(263, 900)` — confirmed working
- `RESULT_ROW_COORD`: `(537, 290)` — first result row after filtering

### Number format in Coca-Cola PDFs
- Quantity: comma = thousands separator → `"3,000,000"` → `3000000`
- Price: comma = decimal separator → `"702,27"` → `702.27`
- Unit qty: period = thousands separator → `"1.000"` → `1000`
- Rate = Price ÷ Unit Qty → `702.27 ÷ 1000 = 0.70227`

### Clipboard-read validation for quantity_kgs (fixed 2026-07-23)
- Symptom: intermittent pywinauto error `Unknown code: inbox_dir` when `grid_filler.py` called `win.type_keys(quantity_kgs)`
- Root cause: `quantity_kgs` is read via clipboard (Ctrl+C); if focus was on the wrong control, the clipboard held garbage (e.g. an internal string like `inbox_dir`) instead of the number, and that garbage got typed straight into the ERP
- Fix applied in `grid_filler.py`: after reading the clipboard, validate it parses as a float before using it; if it doesn't, treat as empty and retry (up to 3x) instead of typing garbage
- Status: ✅ patched and pulled to server 2026-07-23, not yet re-tested against a live run that previously triggered it

### Official server: control auto_ids differ from unofficial server (open, 2026-07-23)
- Running `orchestrator.py --server official` on a real order reached "Fill top section" but failed:
  `ERP ERROR: Could not fill 'station_code' (auto_id=35): (-2146233079, None, (None, None, None, 0, None))`
- The GUI is visually almost identical, but `auto_id=35` (Station Code's id on the unofficial server) does not resolve on the official server — after failing to fill Station Code, focus fell through to the next Tab stop instead of erroring out visibly
- **auto_id values are not guaranteed to match between the two ERP installations** — Customer Code and Customer PO# are also suspect and need to be re-checked, not just Station Code
- Next diagnostic step (not yet run): with the official server ERP window open, enumerate its Edit controls via pywinauto to read back the real auto_ids:
  ```powershell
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
  ```
- Once the output is captured, map the correct auto_ids for Station Code, Customer Code, and Customer PO# and create an official-server variant of `erp_field_map.json`

### customers.json key matching
- Key must match **exactly** the customer name portion of the folder name (left of ` - `)
- `ingest.py` splits on `re.split(r'\s*-\s*', folder_name, maxsplit=1)` so spacing around hyphen is flexible
- Current key: `"COCA COLA   MULTAN)"` matching folder `COCA COLA   MULTAN) - 010200030159`

---

## 7. customers.json schema

```json
{
  "COCA COLA   MULTAN)": {
    "customer_code": "010200030159",
    "station_code": "11",
    "oc_type": "Approved",
    "rate_applied_option": "Pcs",
    "unit_column": "Quantity (Pcs)",
    "parser": "cocacola"
  }
}
```

`parser` value must match filename in `parsers/` without `.py` extension.

---

## 8. Next steps (in priority order)

**Currently on: setting up the official server (Registered invoices).** Unofficial server (Unregistered) is done end-to-end. Immediate blocker is the `station_code` auto_id mismatch on the official server (§6).

1. **[IN PROGRESS] Get official-server control auto_ids** — run the pywinauto Edit-control enumeration script in §6 on the official server, paste the output back, identify correct auto_ids for Station Code, Customer Code, and Customer PO#

2. **Create official-server field map** — once auto_ids are known, add an official-server variant of `erp_field_map.json` (e.g. `erp_field_map_official.json`) and wire it up via the `--server` flag so `orchestrator.py --server official` uses the right map

3. **Re-measure coordinates for the official server** — grid/item-picker coordinates (`row1_reference_point`, `FILTER_DROPDOWN_COORD`, `RESULT_ROW_COORD`) are unofficial-server-only; confirm whether the official server's GUI is pixel-identical or needs its own `grid_layout.json` entry

4. **Re-run orchestrator against official server** — once field map + coordinates are fixed, retest `orchestrator.py --server official` end-to-end on a real Registered-invoice PO

5. **Re-test the clipboard validation fix** — confirm the `quantity_kgs` retry logic (§6) actually resolves the intermittent `Unknown code: inbox_dir` error on a live run

6. **Handle multi-item POs** — Coca-Cola POs can have multiple line items across pages. Current parser only reads page 1. Need to verify whether real multi-item POs have all items on page 1 or span pages. If pages, update `cocacola.py` to iterate `pdf.pages`

7. **Handle rows 2+ in ERP grid** — `grid_filler.py` currently only handles row 1 (coordinate click). Rows 2+ are reached via Tab after the previous row's Rate field. Need to verify the Tab flow correctly lands on the Code cell of row 2 and that `item_picker.pick_item` works for row 2 without a coordinate click

8. **Build GUI** — simple Tkinter or PySimpleGUI window with:
   - "Run" button → calls `orchestrator.run()`
   - Queue panel showing pending PDFs
   - Activity log (live output)
   - Packaged as PyInstaller exe so non-technical staff can run it

9. **Add auto-save** — currently stops before Save. Once trusted, add Save button click at end of `orchestrator.process_order()`

10. **Add more customers** — each new customer needs: folder in `PO_Inbox/`, entry in `customers.json`, parser file in `parsers/`

---

## 9. Useful reference commands (test server)

```powershell
cd C:\Users\erp_support\Desktop\PT1_PO_Automation

# Run full automation (main entry point)
C:\PyPortable\python.exe orchestrator.py

# Test ERP driver only (no PDF parsing)
C:\PyPortable\python.exe test_manual.py

# Test parser only
C:\PyPortable\python.exe parsers\cocacola.py PO_Inbox\...\4500813090.pdf

# Measure a screen coordinate
C:\PyPortable\python.exe measure_mouse.py

# Git
C:\MinGit\cmd\git.exe pull
C:\MinGit\cmd\git.exe commit -am "message" && C:\MinGit\cmd\git.exe push
```

---

## 10. Deferred / open questions

- **Official server field map**: auto_ids for Station Code (confirmed wrong), Customer Code, Customer PO# not yet re-mapped — active blocker, see §6/§8
- **Official server coordinates**: not yet confirmed identical to unofficial server's `grid_layout.json`
- **Clipboard validation fix**: patched but not yet re-verified on a live run
- **Multi-page PDFs**: parser reads page 1 only — needs verification with real multi-item POs
- **Row 2+ ERP filling**: Tab flow after row 1 Rate field needs live verification
- **GUI**: not yet built
- **Auto-save**: deferred until flow is trusted
- **Other customers**: architecture ready, just needs folder + JSON entry + parser file