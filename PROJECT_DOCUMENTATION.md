# PT-1 Sales Order Automation — Project Documentation

**Last updated:** 2026-08-20
**Owner:** Yusra Faisal, AI Engineer, Printech Packages (Pvt.) Ltd.
**Purpose:** Complete handoff context for continuing this project in a new conversation or with a different AI assistant.

**Current stage:** Asian Food Industries (Mayfair) parser added (2026-08-20). Coca-Cola Excel order sheet support added (2026-08-20). ingest.py updated to handle both PDF and Excel inputs. GUI updated to show Excel files in To Do tree and accept Excel uploads.

---

## 1. What this project is

Printech Packages receives Purchase Orders (POs) from customers as PDFs. Every day, a person manually reads each PDF and re-types the order into Printech's internal ERP system (a legacy Windows desktop application called **PT-1_Sales**) as an "Order Confirmation."

**Goal:** automate this by:
1. Scanning folders for dropped PDF/Excel POs (organized by customer and Registered/Unregistered tax status)
2. Parsing each file (customer-specific parsing logic)
3. Appending orders to a persistent Excel file (one per server) with auto-incrementing IDs
4. A human reviews the Excel and it gets imported into the ERP via API (future step)
5. Run by a non-technical person via a simple GUI

---

## 2. Architecture pivot (2026-08-01)

The original approach of directly filling the ERP via pywinauto RPA was abandoned due to UI differences across different users' screen resolutions and RDP sessions making it fragile. The new approach:

```
Layer 1: Ingestion     — scan PO_Inbox/To Do folders (ingest.py)
Layer 2: Parsing       — PDF/Excel → structured data (parsers/)
Layer 3: Mapping       — client_code → ERP item code (item_master.xlsx)
                       — customer name → ERP customer code (customers.xlsx)
Layer 4: Excel Writer  — builds Registered/Unregistered Excel file (excel_writer.py)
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
│   ├── cocacola_excel.py               ✅ Handles informal Excel order sheets from Coca-Cola
│   ├── nationalfoods.py                ✅ Working, verified on real PDFs
│   └── asianfood.py                    ✅ Asian Food Industries Ltd. (Mayfair brand), verified
├── PO_Inbox/
│   ├── To Do/
│   │   ├── COCA COLA/
│   │   │   ├── Registered/             ← drop PDFs or Excel order sheets here
│   │   │   └── Unregistered/
│   │   ├── National Foods/
│   │   │   ├── Registered/
│   │   │   └── Unregistered/
│   │   └── ASIAN FOOD/
│   │       ├── Registered/             ← drop Asian Food Industries PDFs here
│   │       └── Unregistered/
│   ├── Completed/                      ← auto-created, files moved here after success
│   │   └── <customer>/<Registered|Unregistered>/
│   └── Failed/                         ← auto-created, files moved here after failure
│       └── <customer>/<Registered|Unregistered>/
├── Output/
│   ├── Registered.xlsx                 ← permanent append-only file, official server
│   └── Unregistered.xlsx               ← permanent append-only file, unofficial server
├── ingest.py                           ✅ Scans To Do/, resolves parser per customer/file type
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

Columns differ slightly between the two files:

### Official server (`Registered.xlsx`)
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
| Customer P.O.# | From file (blank for Coca-Cola Excel orders) |
| Customer PO Date. | From file (today's date for Coca-Cola Excel orders) |
| Remarks | Delivery location from PDF (National Foods) or blank |
| Client Code | Raw code from file (always shown even if no item match) |
| Item Code | From item_master.xlsx matched by Client_Code |
| Item | From item_master.xlsx |
| Rate Applied | "Pcs" for Coca-Cola, "Kgs" for National Foods / Asian Food |
| Quantity Kgs | Filled for Kgs items |
| Meters | Blank |
| Quantity (Pcs) | Filled for PC/PCS items |
| Rate | From file (blank for Coca-Cola Excel orders) |
| Amount | Qty × Rate (blank when Rate is blank) |

### Unofficial server (`Unregistered.xlsx`)
Same columns plus **Delivery Date** (between Customer P.O.# and Customer PO Date.)

**Missing item master matches** are flagged in red. Raw `Client Code` is always visible so user can manually fix.

---

## 6. Customer mapping logic

### All customers except Coca-Cola
Folder name → fuzzy match against `customers.xlsx` Title column → get Code.

### Coca-Cola (special case)
Coca-Cola has separate customer codes per city per server. Mapping is in `config/cocacola_location_map.json`:
- PDF parser extracts `location` field (e.g. "Karachi", "Multan", "KPGF")
- Excel parser maps Plant short code → full location name (GUJ→Gujranwala, FSD→Faisalabad, MUX→Multan, LHE→Lahore, KHI→Karachi)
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

### `parsers/cocacola_excel.py`
- Handles informal Excel order sheets sent by Coca-Cola before a formal PO is issued
- Expected columns: `PR#`, `Material`, `Description`, `UOM`, `QTY`, `Plant`
- Plant short codes mapped to full city names: GUJ→Gujranwala, FSD→Faisalabad, MUX→Multan, LHE→Lahore, KHI→Karachi
- No PO number, rate, or delivery date available — left blank in output
- `po_date` = today's date
- Returns: `po_number` (""), `po_date`, `client_code`, `description`, `quantity_value`, `delivery_date` (""), `rate_value` (None), `unit` ("PC"), `location`

### `parsers/nationalfoods.py`
- Single-page PDF with repeated header rows per line item
- pdfplumber table extraction; columns: `S.No(0) | Material(1) | Description(2) | DeliveryDate(3) | DeliveryLocation(4) | None(5) | Quantity(6) | UoM(7) | UnitPrice(8) | GrossPrice(9)`
- Number format: quantity period=decimal (`500.00`), price comma=thousands (`1,100`)
- Delivery location (row[4], e.g. "Port Qasim Plant") → goes into `remarks` field
- Returns: `po_number`, `po_date`, `client_code`, `description`, `quantity_value`, `delivery_date`, `rate_value`, `remarks`

### `parsers/asianfood.py`
- Asian Food Industries Ltd. (brand: Mayfair) — folder name must be `ASIAN FOOD`
- Multi-page PDF (typically 5-6 pages; pages 1-4 have line items, pages 5-6 are summary/T&Cs)
- pdfplumber table extraction — two tables per page: table[0]=header, table[1]=line items
- client_code = Material No (e.g. `4000010366`), matched against item_master.xlsx
- All items are KG; rate varies per item group
- Delivery date extracted from description text; fallback to PO-wide date if page-break truncates it
- No location field (single customer code, no city split)
- Returns: `po_number`, `po_date`, `client_code`, `description`, `quantity_value`, `delivery_date`, `rate_value`, `unit` ("KG"), `remarks` (""), `location` ("")

### Adding a new customer parser
1. Create `parsers/<customername>.py` with `parse(file_path) -> list[dict]`
2. Add to `CUSTOMER_PARSER_MAP` in `ingest.py` (and `CUSTOMER_EXCEL_PARSER_MAP` if it also handles Excel)
3. Create folder `PO_Inbox/To Do/<Customer Name>/Registered/` and/or `Unregistered/`
4. Test standalone: `C:\Python311\python.exe parsers\<name>.py "<path_to_file>"`

Required dict keys per line item:
```python
{
    "po_number": str,
    "po_date": str,          # DD/MM/YYYY
    "client_code": str,      # matched against item_master Client_Code column
    "description": str,
    "quantity_value": float,
    "delivery_date": str,    # DD/MM/YYYY (used on unofficial server); "" if unknown
    "rate_value": float|None, # None if not available (e.g. Coca-Cola Excel orders)
    "unit": str,             # "PC" or "KG" — determines which qty column fills
    "remarks": str,          # optional, goes to Remarks field
    "location": str,         # required for Coca-Cola customer resolution; "" otherwise
}
```

---

## 8. ingest.py — customer parser resolution

```python
# PDF parsers — all customers
CUSTOMER_PARSER_MAP = {
    "COCA COLA":      "cocacola",
    "NATIONAL FOODS": "nationalfoods",
    "ASIAN FOOD":     "asianfood",
}

# Excel parsers — only customers that send informal Excel orders
CUSTOMER_EXCEL_PARSER_MAP = {
    "COCA COLA": "cocacola_excel",
}
```

- Scans `PO_Inbox/To Do/<customer>/<Registered|Unregistered>/`
- `.pdf` files → routed via `CUSTOMER_PARSER_MAP`
- `.xlsx` files → routed via `CUSTOMER_EXCEL_PARSER_MAP` (silently skipped if customer not in map)
- Folder name matched to parser via exact then partial match
- Returns `file_path` key (previously `pdf_path` — updated 2026-08-20)

---

## 9. GUI

**File:** `gui.py`
**Run:** `C:\Python311\python.exe gui.py` or double-click `PT1_PO_Automation.exe`

### Features
- **Run Registered** button — processes all files in `To Do/*/Registered/` → appends to `Output/Registered.xlsx`
- **Run Unregistered** button — processes all files in `To Do/*/Unregistered/` → appends to `Output/Unregistered.xlsx`
- **Open Folder** buttons — To Do, Completed, Failed, Output — opens Windows Explorer
- **To Do file tree** — shows PDFs (📄) and Excel files (📊) waiting to be processed
- **Upload File** — picker with customer/tax destination dropdown, accepts PDF and Excel files
- **Delete** — removes selected file from To Do
- **Live log** — human-readable progress with color coding (green=ok, yellow=warning, red=error)

### Building the EXE
```powershell
cd C:\Users\erp_support\Desktop\PT1_PO_Automation

C:\Python311\python.exe -m PyInstaller --onedir --windowed --distpath . --name "PT1_PO_Automation" --paths "C:\Users\erp_support\Desktop\PT1_PO_Automation" --hidden-import parsers.cocacola --hidden-import parsers.cocacola_excel --hidden-import parsers.nationalfoods --hidden-import parsers.asianfood --hidden-import ingest --hidden-import orchestrator --hidden-import excel_writer gui.py
```

Or if the `.spec` file is already up to date (faster):
```powershell
C:\Python311\python.exe -m PyInstaller PT1_PO_Automation.spec
```

`--onedir` (not `--onefile`) is intentional — `--onefile` extracts everything to a temp folder on every launch, causing ~90 second startup. `--onedir` extracts once at build time, launching in a few seconds.

EXE is output to `PT1_PO_Automation\PT1_PO_Automation.exe` inside the project folder. The desktop shortcut should point to that path — do not move the folder out of the project root.

**Frozen path fix:** `gui.py` and `orchestrator.py` both use:
```python
if getattr(sys, 'frozen', False):
    BASE_DIR = os.path.dirname(os.path.dirname(sys.executable))
else:
    BASE_DIR = os.path.dirname(os.path.abspath(__file__))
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
C:\Python311\python.exe parsers\cocacola_excel.py "PO_Inbox\To Do\COCA COLA\Registered\order.xlsx"
C:\Python311\python.exe parsers\nationalfoods.py "PO_Inbox\To Do\National Foods\Registered\PO No. 4200008806.PDF"
C:\Python311\python.exe parsers\asianfood.py "PO_Inbox\To Do\ASIAN FOOD\Registered\Ptech_100960.pdf"

# Git
C:\MinGit\cmd\git.exe pull
C:\MinGit\cmd\git.exe add -A && C:\MinGit\cmd\git.exe commit -m "message" && C:\MinGit\cmd\git.exe push

# Build EXE (run this after adding new parsers — regenerates .spec)
C:\Python311\python.exe -m PyInstaller --onedir --windowed --distpath . --name "PT1_PO_Automation" --paths "C:\Users\erp_support\Desktop\PT1_PO_Automation" --hidden-import parsers.cocacola --hidden-import parsers.cocacola_excel --hidden-import parsers.nationalfoods --hidden-import parsers.asianfood --hidden-import ingest --hidden-import orchestrator --hidden-import excel_writer gui.py

# Rebuild EXE using existing spec (quicker, only if spec is up to date)
C:\Python311\python.exe -m PyInstaller PT1_PO_Automation.spec

# Check what's in To Do (PDFs and Excel files)
Get-ChildItem -Path "PO_Inbox\To Do" -Recurse -Include *.pdf,*.xlsx
```

---

## 11. Next steps

1. **ERP API integration** — connect the Excel output to the ERP via API to complete the automation loop (Layer 6). Excel column names already match ERP field labels exactly for this purpose.

2. **Add more customers** — each new customer needs: parser file + entry in `CUSTOMER_PARSER_MAP` + `To Do` subfolders. National Foods and Coca-Cola are the reference implementations.

3. **Item master coverage** — some `client_code` values from files have no match in `item_master.xlsx` (rows flagged red). These need to be added to the master file by the relevant team.

4. **Unofficial server Coca-Cola codes** — verify the unofficial server customer codes in `cocacola_location_map.json` match exactly against `Unofficial Server-excels/customers.xlsx` Code column (same leading-zero issue fixed for official server on 2026-08-01).

5. **Asian Food item master** — `asianfood.py` uses Material No as client_code (e.g. `4000010366`). These need to be added to `item_master.xlsx` Client_Code column so rows don't flag red.

---

## 12. Known issues / gotchas

- **cocacola_location_map.json codes must match customers.xlsx exactly** — no leading zeros. Official server fixed 2026-08-01. Unofficial not yet verified.
- **item_master.xlsx Client_Code column is sparse** — many items have no client code entry. Missing matches flagged red in Excel output.
- **Asian Food item master not yet populated** — all Asian Food rows will flag red until Material No codes are added to item_master.xlsx.
- **Coca-Cola Excel orders have no Rate or PO#** — Rate, Amount, and Customer P.O.# are intentionally blank. PO# is filled in manually later when the formal PO arrives.
- **National Foods pdfplumber column indices** — table has 10 columns with a `None` at index 5. Qty=index 6, UnitPrice=index 8. If PDF format changes this breaks.
- **EXE must stay in project root** — moving it breaks all relative paths even with frozen fix.
- **Re-runs** — running multiple times is safe; new rows are always appended with continuing IDs. No risk of overwriting previous data.
- **pandas required** — `cocacola_excel.py` uses pandas. Ensure it's installed: `C:\Python311\python.exe -m pip install pandas`