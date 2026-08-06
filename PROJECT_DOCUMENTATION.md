# PT-1 Sales Order Automation — Project Documentation

**Last updated:** 2026-08-06
**Owner:** Yusra Faisal, AI Engineer, Printech Packages (Pvt.) Ltd.
**Purpose:** Complete handoff context for continuing this project in a new conversation or with a different AI assistant.

**Current stage:** Architecture pivot complete (2026-08-01). System now generates Excel files instead of directly filling the ERP. Both Coca-Cola and National Foods parsers working. GUI working on RDP server via Python 3.11 (copied manually). EXE build working via PyInstaller. Output switched to two permanent append-only files (2026-08-06).

---

## 1. What this project is

Printech Packages receives Purchase Orders (POs) from customers as PDFs. Every day, a person manually reads each PDF and re-types the order into Printech's internal ERP system (a legacy Windows desktop application called **PT-1_Sales**) as an "Order Confirmation."

**Goal:** automate this by:
1. Scanning folders for dropped PDF POs (organized by customer and Registered/Unregistered tax status)
2. Parsing each PDF (customer-specific parsing logic)
3. Appending orders to a persistent Excel file (one per server) with auto-incrementing IDs
4. A human reviews the Excel and it gets imported into the ERP via API (future step)
5. Run by a non-technical person via a simple GUI

---

## 2. Architecture pivot (2026-08-01)

The original approach of directly filling the ERP via pywinauto RPA was abandoned due to UI differences across different users' screen resolutions and RDP sessions making it fragile. The new approach:

```
Layer 1: Ingestion     — scan PO_Inbox/To Do folders (ingest.py)
Layer 2: Parsing       — PDF → structured data (parsers/)
Layer 3: Mapping       — client_code → ERP item code (item_master.xlsx)
                       — customer name → ERP customer code (customers.xlsx)
Layer 4: Excel Writer  — builds daily Registered/Unregistered Excel file (excel_writer.py)
Layer 5: Orchestrator  — coordinates everything (orchestrator.py)
Layer 6: ERP API       — FUTURE: reads Excel, pushes to ERP via API
```

**Old ERP driver code** (`erp_driver/`) is preserved in the repo but no longer used.

---

## 3. Technical environment

### Development machine (Yusra's laptop)
- VS Code, Python 3.x, GitHub push/pull workflow
- Repo: `github.com/yusrafaisal/Printech_PT1_PO_Automation`

### Production RDP server (192.168.40.28, user: erp_support)
- Windows Server 2016
- **Python**: 3.11 copied manually from Yusra's machine to `C:\Python311\`
- **Git**: MinGit at `C:\MinGit\`
- Pull updates: `C:\MinGit\cmd\git.exe pull`
- Run GUI: `C:\Python311\python.exe gui.py`
- Run via shortcut: `PT1_PO_Automation.exe` in project root (built with PyInstaller)

### Installed packages (C:\Python311)
```
pdfplumber, pandas, openpyxl, pyinstaller
```

---

## 4. Folder structure

```
PT1_PO_Automation/
├── config/
│   └── cocacola_location_map.json      ✅ Maps Coca-Cola location → customer_code per server
├── Official Server-excels/
│   ├── customers.xlsx                  Master: Code, Title (Registered customers)
│   ├── item_master.xlsx                Master: ItemCode, Item, Client_Code
│   └── area_codes.xlsx                 Master: AreaCode, Area
├── Unofficial Server-excels/
│   ├── customers.xlsx                  Master: Code, Title (Unregistered customers)
│   ├── item_master.xlsx                Master: ItemCode, Item, Client_Code
│   └── area_codes.xlsx                 Master: AreaCode, Area
├── parsers/
│   ├── __init__.py
│   ├── cocacola.py                     ✅ Working, verified on real PDFs
│   └── nationalfoods.py                ✅ Working, verified on real PDFs
├── PO_Inbox/
│   ├── To Do/
│   │   ├── COCA COLA/
│   │   │   ├── Registered/             ← drop official server PDFs here
│   │   │   └── Unregistered/           ← drop unofficial server PDFs here
│   │   └── National Foods/
│   │       ├── Registered/
│   │       └── Unregistered/
│   ├── Completed/                      ← auto-created, PDFs moved here after success
│   │   └── <customer>/<Registered|Unregistered>/
│   └── Failed/                         ← auto-created, PDFs moved here after failure
│       └── <customer>/<Registered|Unregistered>/
├── Output/
│   ├── Registered_YYYY-MM-DD.xlsx      ← daily output for official server
│   └── Unregistered_YYYY-MM-DD.xlsx    ← daily output for unofficial server
├── ingest.py                           ✅ Scans To Do/, resolves parser per customer
├── orchestrator.py                     ✅ scan → parse → excel_writer
├── excel_writer.py                     ✅ Maps data, writes Excel
├── gui.py                              ✅ tkinter GUI (run via Python or EXE)
├── PT1_PO_Automation.exe               ✅ PyInstaller build, place in project root
├── PT1_PO_Automation.spec              PyInstaller spec file
└── PROJECT_DOCUMENTATION.md
```

---

## 5. Excel output format

Two **permanent** files, one per server — located in `Output/`. Every run **appends** new rows to the same file. IDs are continuous: if the last row was ID 44, the next run starts at 45. If the file doesn't exist yet, it's created fresh starting at ID 1.

```
Output/Registered.xlsx      ← official server (all time)
Output/Unregistered.xlsx    ← unofficial server (all time)
```

> **Note (2026-08-06):** Previously, a new dated file was created each run (e.g. `Registered_2026-08-01.xlsx`), and same-day re-runs would overwrite it. Old dated files in `Output/` can be deleted manually.

Columns differ slightly between the two files:

### Official server (`Registered_YYYY-MM-DD.xlsx`)
| Column | Source |
|--------|--------|
| ID | Running number (1, 2, 3…) |
| Date | Today's date (auto) |
| OC Category | Always "Registered" |
| OC Type | Always "Approved" |
| Station Code | Always 11 |
| Station Name | Looked up from area_codes.xlsx |
| Customer Code | From customers.xlsx (fuzzy match by folder name; Coca-Cola resolved by location) |
| Customer Title | From customers.xlsx (reverse lookup by code) |
| Customer P.O.# | From PDF |
| Customer PO Date. | From PDF |
| Remarks | Delivery location from PDF (National Foods) or blank |
| Client Code | Raw code from PDF (always shown even if no item match) |
| Item Code | From item_master.xlsx matched by Client_Code |
| Item | From item_master.xlsx |
| Rate Applied | "Pcs" for Coca-Cola, "Kgs" for National Foods |
| Quantity Kgs | Filled for Kgs items |
| Meters | Blank |
| Quantity (Pcs) | Filled for PC/PCS items |
| Rate | From PDF |
| Amount | Qty × Rate (auto-calculated) |

### Unofficial server (`Unregistered_YYYY-MM-DD.xlsx`)
Same columns plus **Delivery Date** (between Customer P.O.# and Customer PO Date.)

**Missing item master matches** are flagged in red. Raw `Client Code` is always visible so user can manually fix.

---

## 6. Customer mapping logic

### All customers except Coca-Cola
Folder name → fuzzy match against `customers.xlsx` Title column → get Code.

### Coca-Cola (special case)
Coca-Cola has separate customer codes per city per server. Mapping is in `config/cocacola_location_map.json`:
- Parser extracts `location` field from PDF (e.g. "Karachi", "Multan", "KPGF")
- `excel_writer.py` looks up `location` in the JSON to get the correct `customer_code`
- Partial match handles "Rahim" → "Rahim Yar Khan" etc.

```json
{
  "official": {
    "Karachi":    { "customer_code": "10200050566", "station_code": "11" },
    "Multan":     { "customer_code": "10200050339", "station_code": "11" },
    ...
  },
  "unofficial": { ... }
}
```

**Important:** customer codes in `cocacola_location_map.json` must exactly match the `Code` column in `customers.xlsx` (no leading zeros).

---

## 7. Parser details

### `parsers/cocacola.py`
- Multi-page PDF, 9 pages typical
- Regex-based (no table extraction — PDF uses free text layout)
- Number format: quantity comma=thousands (`3,000,000`), price comma=decimal (`702,27`), unit qty period=thousands (`1.000`)
- Rate = Price ÷ Unit Qty
- Returns: `po_number`, `po_date`, `client_code`, `description`, `quantity_value`, `delivery_date`, `rate_value`, `unit` ("PC"), `location`

### `parsers/nationalfoods.py`
- Single-page PDF with repeated header rows per line item
- pdfplumber table extraction; columns: `S.No(0) | Material(1) | Description(2) | DeliveryDate(3) | DeliveryLocation(4) | None(5) | Quantity(6) | UoM(7) | UnitPrice(8) | GrossPrice(9)`
- Number format: quantity period=decimal (`500.00`), price comma=thousands (`1,100`)
- Delivery location (row[4], e.g. "Port Qasim Plant") → goes into `remarks` field
- Returns: `po_number`, `po_date`, `client_code`, `description`, `quantity_value`, `delivery_date`, `rate_value`, `remarks`

### Adding a new customer parser
1. Create `parsers/<customername>.py` with `parse(pdf_path) -> list[dict]`
2. Add to `CUSTOMER_PARSER_MAP` in `ingest.py`
3. Create folder `PO_Inbox/To Do/<Customer Name>/Registered/` and/or `Unregistered/`
4. Test standalone: `C:\Python311\python.exe parsers\<name>.py "<path_to_pdf>"`

Required dict keys per line item:
```python
{
    "po_number": str,
    "po_date": str,          # DD/MM/YYYY
    "client_code": str,      # matched against item_master Client_Code column
    "description": str,
    "quantity_value": float,
    "delivery_date": str,    # DD/MM/YYYY (used on unofficial server)
    "rate_value": float,
    "unit": str,             # "PC" or "KG" — determines which qty column fills
    "remarks": str,          # optional, goes to Remarks field
    "location": str,         # required for Coca-Cola customer resolution
}
```

---

## 8. ingest.py — customer parser resolution

```python
CUSTOMER_PARSER_MAP = {
    "COCA COLA": "cocacola",
    "NATIONAL FOODS": "nationalfoods",
    # add more here
}
```

- Scans `PO_Inbox/To Do/<customer>/<Registered|Unregistered>/`
- Folder name matched to parser via exact then partial match
- Customer folder name does NOT need ` - <code>` suffix anymore (code comes from customers.xlsx lookup)

---

## 9. GUI

**File:** `gui.py`  
**Run:** `C:\Python311\python.exe gui.py` or double-click `PT1_PO_Automation.exe`

### Features
- **Run Registered** button — processes all PDFs in `To Do/*/Registered/` → writes `Output/Registered_YYYY-MM-DD.xlsx`
- **Run Unregistered** button — processes all PDFs in `To Do/*/Unregistered/` → writes `Output/Unregistered_YYYY-MM-DD.xlsx`
- **Open Folder** buttons — To Do, Completed, Failed, Output — opens Windows Explorer
- **To Do file tree** — shows all PDFs waiting to be processed
- **Upload PDF** — picker with customer/tax destination dropdown, copies file directly into correct folder
- **Delete** — removes selected PDF from To Do
- **Live log** — human-readable progress with color coding (green=ok, yellow=warning, red=error)

### Building the EXE
```powershell
cd C:\Users\erp_support\Desktop\PT1_PO_Automation
C:\Python311\python.exe -m PyInstaller --onefile --windowed --distpath . --name "PT1_PO_Automation" --paths "C:\Users\erp_support\Desktop\PT1_PO_Automation" --hidden-import parsers.cocacola --hidden-import parsers.nationalfoods --hidden-import ingest --hidden-import orchestrator --hidden-import excel_writer gui.py
```

EXE is output to project root. Create a desktop **shortcut** pointing to it — do not move the EXE out of the project folder.

**Frozen path fix:** `gui.py` and `orchestrator.py` both use:
```python
if getattr(sys, 'frozen', False):
    BASE_DIR = os.path.dirname(sys.executable)
else:
    BASE_DIR = os.path.dirname(os.path.abspath(__file__))
os.chdir(BASE_DIR)  # critical — ensures all relative paths resolve correctly
```

---

## 10. Useful commands

```powershell
cd C:\Users\erp_support\Desktop\PT1_PO_Automation

# Run via Python directly
C:\Python311\python.exe gui.py

# Run orchestrator from terminal (no GUI)
C:\Python311\python.exe orchestrator.py --server official
C:\Python311\python.exe orchestrator.py --server unofficial

# Test a parser standalone
C:\Python311\python.exe parsers\cocacola.py "PO_Inbox\To Do\COCA COLA\Registered\4500802609.pdf"
C:\Python311\python.exe parsers\nationalfoods.py "PO_Inbox\To Do\National Foods\Registered\PO No. 4200008806.PDF"

# Git
C:\MinGit\cmd\git.exe pull
C:\MinGit\cmd\git.exe add -A && C:\MinGit\cmd\git.exe commit -m "message" && C:\MinGit\cmd\git.exe push

# Build EXE
C:\Python311\python.exe -m PyInstaller --onefile --windowed --distpath . --name "PT1_PO_Automation" --paths "C:\Users\erp_support\Desktop\PT1_PO_Automation" --hidden-import parsers.cocacola --hidden-import parsers.nationalfoods --hidden-import ingest --hidden-import orchestrator --hidden-import excel_writer gui.py

# Check what's in To Do
Get-ChildItem -Path "PO_Inbox\To Do" -Recurse -Filter *.pdf
```

---

## 11. Next steps

1. **ERP API integration** — connect the Excel output to the ERP via API to complete the automation loop (Layer 6). Excel column names already match ERP field labels exactly for this purpose.

2. **Add more customers** — each new customer needs: parser file + entry in `CUSTOMER_PARSER_MAP` + `To Do` subfolders. National Foods and Coca-Cola are the reference implementations.

3. **Item master coverage** — some `client_code` values from PDFs have no match in `item_master.xlsx` (rows flagged red). These need to be added to the master file by the relevant team.

4. **Unofficial server Coca-Cola codes** — verify the unofficial server customer codes in `cocacola_location_map.json` match exactly against `Unofficial Server-excels/customers.xlsx` Code column (same leading-zero issue fixed for official server on 2026-08-01).

---

## 12. Known issues / gotchas

- **cocacola_location_map.json codes must match customers.xlsx exactly** — no leading zeros. Official server fixed 2026-08-01. Unofficial not yet verified.
- **item_master.xlsx Client_Code column is sparse** — many items have no client code entry. Missing matches flagged red in Excel output.
- **National Foods pdfplumber column indices** — table has 10 columns with a `None` at index 5. Qty=index 6, UnitPrice=index 8. If PDF format changes this breaks.
- **EXE must stay in project root** — moving it breaks all relative paths even with frozen fix.
- **Re-runs** — running multiple times is safe; new rows are always appended with continuing IDs. No risk of overwriting previous data.