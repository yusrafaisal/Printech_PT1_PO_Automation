# PT-1 Sales Order Automation — Project Documentation

**Last updated:** 2026-07-22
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

**Two servers:**
- **Test server**: `PTP-ERP-DBX-Test`, Windows Server 2016, IP `192.168.40.28` — all development here
- **Production ERP server**: not yet touched — all coordinates must be re-measured before go-live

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
│   ├── erp_field_map.json              ✅ DONE
│   ├── grid_layout.json                ✅ DONE (coordinates confirmed 2026-07-21)
│   └── customers.json                  ✅ DONE
├── parsers/
│   ├── __init__.py                     ✅ DONE
│   └── cocacola.py                     ✅ DONE, verified against real PDF
├── erp_driver/
│   ├── __init__.py                     ✅ DONE
│   ├── window_control.py               ✅ DONE
│   ├── field_filler.py                 ✅ DONE
│   ├── grid_filler.py                  ✅ DONE, fully verified 2026-07-21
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

## 5. What is fully working (as of 2026-07-22)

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

1. **Test orchestrator end-to-end with a real PO** — run `orchestrator.py` with a real Coca-Cola PDF, verify all fields fill correctly, human clicks Save, confirm OC is saved in ERP

2. **Handle multi-item POs** — Coca-Cola POs can have multiple line items across pages. Current parser only reads page 1. Need to verify whether real multi-item POs have all items on page 1 or span pages. If pages, update `cocacola.py` to iterate `pdf.pages`

3. **Handle rows 2+ in ERP grid** — `grid_filler.py` currently only handles row 1 (coordinate click). Rows 2+ are reached via Tab after the previous row's Rate field. Need to verify the Tab flow correctly lands on the Code cell of row 2 and that `item_picker.pick_item` works for row 2 without a coordinate click

4. **Build GUI** — simple Tkinter or PySimpleGUI window with:
   - "Run" button → calls `orchestrator.run()`
   - Queue panel showing pending PDFs
   - Activity log (live output)
   - Packaged as PyInstaller exe so non-technical staff can run it

5. **Re-measure coordinates on production server** — all coordinates are test-server-only at 1280x720. Before go-live, re-run `measure_mouse.py` on the production server and update `grid_layout.json`

6. **Add auto-save** — currently stops before Save. Once trusted, add Save button click at end of `orchestrator.process_order()`

7. **Add more customers** — each new customer needs: folder in `PO_Inbox/`, entry in `customers.json`, parser file in `parsers/`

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

- **Production server**: coordinates not yet measured, deployment not designed
- **Multi-page PDFs**: parser reads page 1 only — needs verification with real multi-item POs
- **Row 2+ ERP filling**: Tab flow after row 1 Rate field needs live verification
- **GUI**: not yet built
- **Auto-save**: deferred until flow is trusted
- **Other customers**: architecture ready, just needs folder + JSON entry + parser file