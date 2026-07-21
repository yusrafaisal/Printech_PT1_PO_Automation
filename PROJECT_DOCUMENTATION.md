# PT-1 Sales Order Automation — Project Documentation

**Last updated:** 2026-07-21
**Owner:** Yusra Faisal, AI Engineer, Printech Packages (Pvt.) Ltd.
**Purpose:** complete handoff context for continuing this project in a new conversation or with a different AI assistant.

---

## 1. What this project is

Printech Packages receives Purchase Orders (POs) from customers as PDFs. Every day, a person manually reads each PDF and re-types the order into Printech's internal ERP system (a legacy Windows desktop application called **PT-1_Sales**) as an "Order Confirmation." This takes ~3 hours of manual work per day.

**Goal:** build an automation tool that:
1. Watches folders (organized by customer and Registered/Unregistered tax status) for dropped PDF POs
2. Parses each PDF (customer-specific parsing logic)
3. Maps PDF data to ERP-required fields and internal item codes
4. Automatically fills a new Order Confirmation in the ERP
5. **Stops before saving** — a human reviews and manually clicks Save
6. Is run by a non-technical person via a simple GUI "Run" button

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
- **Repo**: private GitHub (`yusrafaisal/Printech_PT1_PO_Automation`)
- **Item master**: `item_master/item_master.xlsx` — excluded from git, must be placed manually

---

## 4. Architecture

```
Layer 1: Ingestion    — finds PDFs in customer folders
Layer 2: Parsing      — PDF → structured data (customer-specific)
Layer 3: Mapping      — structured data → ERP-ready values (item lookup, rate rules)
Layer 4: ERP Driver   — ERP-ready values → typed into screen
Layer 5: Orchestrator — coordinates everything, checkpointing, error handling
```

**Scalability:** adding customer #2 requires only a new folder + customers.json entry + new parser file. Layers 1, 3, 4, 5 never change.

### Folder structure

```
PT1_PO_Automation/
├── config/
│   ├── erp_field_map.json       ✅ DONE
│   ├── grid_layout.json          ✅ DONE (coordinates confirmed 2026-07-21)
│   └── customers.json            ⏳ NOT STARTED
├── item_master/
│   └── item_master.xlsx          ⏳ must be placed manually (excluded from git)
├── parsers/
│   ├── base_parser.py            ⏳ NOT STARTED
│   └── cocacola.py               🔜 NEXT — see Section 9
├── mapping/
│   └── item_lookup.py            ⏳ NOT STARTED
├── erp_driver/
│   ├── __init__.py               ✅ DONE
│   ├── window_control.py         ✅ DONE
│   ├── field_filler.py           ✅ DONE
│   ├── grid_filler.py            ✅ DONE, fully verified 2026-07-21
│   └── item_picker.py            ✅ DONE, fully verified 2026-07-21
├── PO_Inbox/
│   └── COCA COLA MULTAN - 010200030159/
│       └── Registered/
│           └── 4500813090.pdf    (sample PO, used for testing)
├── test_manual.py                ✅ DONE — runs full flow with no pauses
└── PROJECT_DOCUMENTATION.md
```

**PO_Inbox folder naming convention:**
```
PO_Inbox/<Customer Name> - <Customer Code>/<Registered|Unregistered>/<PO_number>.pdf
```
Customer name and code are parsed directly from the folder name (split on ` - `).
Tax status (Registered/Unregistered) is inferred from the subfolder name.

---

## 5. What is fully working (as of 2026-07-21)

All of Layer 4 (ERP Driver) is complete and verified end-to-end on the test server:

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

**`test_manual.py` runs completely unattended in one shot** — no pauses, no manual input required.

---

## 6. Key implementation details and gotchas

### Item picker popup
- Popup is a **top-level window** (`ThunderRT6FormDC`), not a UIA child of the main window
- Its interior controls are **NOT exposed via UIA** (`popup.children()` returns nothing)
- Filter dropdown and search box found via `win32gui.EnumChildWindows` by class name
- Filter dropdown clicked via coordinate `(263, 900)` — confirmed working despite y=900 appearing off-screen (dropdown opens upward)
- Search box reached via UIA `auto_id=7` + `set_edit_text()` — confirmed working
- Results grid is `ThunderRT6UserControlDC` — custom-drawn, not addressable via UIA
- Selection via `mouse.double_click(537, 290)` — works because `row1_reference_point y=535` ensures the Code cell is properly active when popup opens (y=530 was wrong — 5px too high, popup closed without writing to grid)

### Grid tab sequence (confirmed 2026-07-21)
```
Code cell click → popup opens → item selected → Code filled
→ Tab → Name (auto-fills, wait 0.3s)
→ Tab → Rate Applied (ERP takes ~4s to land focus here)
→ F2 + letter + Tab → Quantity Kgs
→ [skip or fill] → Meters → [skip or fill] → Quantity (Pcs)
→ F2 + value + Tab (save) + Tab (move) → Rate
→ F2 + value + Tab + Tab → Amount auto-calculates
```

### RDP input behavior
- `pywinauto.mouse` clicks work reliably for all coordinate-based clicks
- `pywinauto.type_keys` works for popup keyboard input
- `win32api.mouse_event` / `PostMessage` / `SendInput` are **unreliable in RDP** — avoid
- `win32gui.EnumChildWindows` works fine for inspection
- `mouse.double_click` works for result row selection

### Coordinates (1280x720, test server, maximized)
- `row1_reference_point`: `(111, 535)` — **y=535 is critical**, y=530 breaks item writeback
- `FILTER_DROPDOWN_COORD`: `(263, 900)` — confirmed working
- `RESULT_ROW_COORD`: `(537, 290)` — first result row after filtering

---

## 7. Coca-Cola PO structure (for parser)

**Sample PO:** #4500813090, dated 02.04.2026
**Folder path:** `PO_Inbox/COCA COLA MULTAN - 010200030159/Registered/4500813090.pdf`

**Fields to extract from PDF:**

| ERP Field | Where in PDF | Notes |
|-----------|-------------|-------|
| customer_po_number | PO number on header | e.g. `4500813090` |
| customer_po_date | PO date on header | e.g. `02.04.2026` → reformat to `DD/MM/YYYY` |
| delivery_date | Delivery date per line item | e.g. `10.05.2026` → reformat |
| client_code | Material number per line item | e.g. `410-005-755` |
| quantity_value | Quantity per line item | e.g. `3,000,000` → strip commas |
| rate_value | Price per line item | e.g. `702.27` → divide by 1000 (price is per 1000 units) |
| rate_applied_option | Always `"Pcs"` for Coca-Cola | hardcoded per customer config |
| unit_column | Always `"Quantity (Pcs)"` for Coca-Cola | hardcoded per customer config |

**Fields derived from folder path (not PDF):**

| ERP Field | Source |
|-----------|--------|
| customer_code | Folder name after ` - ` → e.g. `010200030159` |
| oc_category | Subfolder name → `"Registered"` or `"Unregistered"` |
| station_code | From `customers.json` → e.g. `"11"` |
| oc_type | From `customers.json` → e.g. `"Approved"` |

**PDF characteristics:**
- Clean extractable text (not scanned/image) — pdfplumber or PyMuPDF work fine
- Multi-page possible (sample was "Page 1/4") — parser must handle item tables spanning pages
- Recommended library: `pdfplumber` (already available or easy to install)

---

## 8. customers.json (to be created)

```json
{
  "COCA COLA MULTAN": {
    "customer_code": "010200030159",
    "station_code": "11",
    "oc_type": "Approved",
    "rate_applied_option": "Pcs",
    "unit_column": "Quantity (Pcs)",
    "rate_divisor": 1000,
    "parser": "cocacola"
  }
}
```

Key is the customer name part of the folder name (before ` - `).

---

## 9. Immediate next steps (in priority order)

1. **Upload `4500813090.pdf`** — share the actual Coca-Cola PO PDF so the parser can be written against the real format
2. **Write `parsers/cocacola.py`** — extract PO#, dates, line items from PDF using pdfplumber
3. **Write `config/customers.json`** — customer config (station code, rate rules, parser name)
4. **Write `mapping/item_lookup.py`** — match client_code from PDF to ERP item code via item_master.xlsx
5. **Write `parsers/base_parser.py`** — abstract base class all parsers inherit from
6. **Wire up Layer 1 (ingestion)** — scan PO_Inbox folders, parse customer/tax status from path
7. **Build orchestrator** — state machine: ingest → parse → map → fill ERP → move PDF to Done/Needs_Attention
8. **Build GUI** — PyInstaller exe, Run button, queue panel, activity log
9. **Re-measure coordinates on production server** before go-live

---

## 10. Useful reference commands (test server)

```powershell
cd C:\Users\erp_support\Desktop\PT1_PO_Automation

# Run full automation flow
C:\PyPortable\python.exe test_manual.py

# Measure a screen coordinate (hover mouse 5sec over target)
C:\PyPortable\python.exe measure_mouse.py

# List all open window titles
C:\PyPortable\python.exe list_windows.py

# Dump control tree of a window
C:\PyPortable\python.exe inspect_erp.py

# Git
C:\MinGit\cmd\git.exe pull
C:\MinGit\cmd\git.exe commit -am "message" && C:\MinGit\cmd\git.exe push
```

---

## 11. Deferred / open questions

- **Production server re-measurement**: all coordinates are test-server-only
- **Deployment model**: must run inside an interactive desktop session (not background service) — how it gets triggered daily is undesigned
- **GUI**: no code written yet — PyInstaller exe, Run button, queue panel, activity log
- **Multi-page PDF handling**: parser must handle item tables spanning pages
- **Other customers**: architecture supports them cheaply once Coca-Cola works