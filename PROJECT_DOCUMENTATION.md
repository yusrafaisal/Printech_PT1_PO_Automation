# PT-1 Sales Order Automation — Project Documentation

**Last updated:** 2026-07-15
**Owner:** Yusra Faisal, AI Engineer, Printech Packages (Pvt.) Ltd.
**Purpose of this document:** complete handoff context for continuing this project in a new conversation or with a different AI assistant.

---

## 1. What this project is

Printech Packages receives Purchase Orders (POs) from customers as PDFs. Every day, a person manually reads each PDF and re-types the order into Printech's internal ERP system (a legacy Windows desktop application called **PT-1_Sales**, part of a "Sales Module") as an "Order Confirmation." This takes roughly 3 hours of manual work per day and is being done for multiple customers, each of whom sends POs in a different PDF format.

**Goal:** build an automation tool that:
1. Watches folders (organized by customer, and by Registered/Unregistered tax status) for dropped PDF POs
2. Parses each PDF (customer-specific parsing logic, since every customer's format differs)
3. Maps PDF data to the ERP's required fields and internal item codes
4. Automatically fills in a new Order Confirmation in the ERP
5. **Stops before saving** — a human reviews the filled-in order on screen and manually clicks Save
6. Is run by a **non-technical person** via a simple GUI with a "Run" button — not by Yusra herself day-to-day

**Explicitly NOT the goal (for now):** full auto-submission without human review. Every order must be staged for manual verification before saving, per the user's explicit decision.

**Scope right now:** get this working end-to-end for **one customer only — Coca-Cola Beverages Pakistan Ltd. — using one sample PO** as the proof of concept. Once that works, the same architecture is meant to extend to other customers cheaply (see Section 4, Scalability).

This is a sister project to an existing system Yusra built (the "PTP Agent," a LangGraph/FastAPI ERP intelligence chatbot) but is architecturally very different — see Section 3.

---

## 2. Critical constraint: why this is RPA, not an API integration

The ERP (PT-1_Sales) has **no exposed database or API**. The only way to interact with it is through its Windows desktop GUI, accessed via Remote Desktop (RDP) into a Windows Server. This means:

- The automation must be **UI Automation / RPA** (driving the actual on-screen application), not a clean backend integration.
- Windows UI Automation only works **within the same interactive desktop session** it's running in — it cannot reach across machines or across separate RDP sessions. This means the automation script **must run locally on the same server**, inside the same session where PT-1_Sales is open — not from Yusra's laptop, not from another server.
- Because it's a real GUI app being driven programmatically (not a headless service), the final deployment **cannot** be a standard Windows background service (NSSM-style, like the PTP Agent) — it needs to run as a normal interactive application inside a logged-in session. This is an open deployment question for later (see Section 7).

**Two servers are in play:**
- **Test/training server**: `PTP-ERP-DBX-Test`, Windows Server 2016 Standard, IP `192.168.40.28` — where all current development and testing is happening.
- **Production ERP server**: not yet touched. All coordinate-based measurements will need to be **redone** on this server before going live, since pixel positions are resolution/session-dependent (see Section 6).

---

## 3. Technical environment

- **Local dev machine**: Yusra's own machine, VS Code, has internet access, used for writing/editing all code and pushing to GitHub.
- **Test server**: reached via RDP. Restricted — **cannot install software via MSI/EXE installers** (blocked by Group Policy, confirmed via a failed Python MSI install: `0x80070659 - This installation is forbidden by system policy`). All tooling on this server had to be installed via **portable/zip-based alternatives**, not installers:
  - **Python**: portable/embeddable Python 3.11.9, extracted to `C:\PyPortable\`, NOT a normal install. Pip was bootstrapped manually via `get-pip.py` (required uncommenting `import site` in `python311._pth` first).
  - **Git**: normal Git-for-Windows installer also got blocked by policy. Using **MinGit** (zip-based, no installer) instead, extracted to `C:\MinGit\`.
  - **Accessibility Insights for Windows**: attempted as a GUI alternative to the old `Inspect.exe` tool, but blocked by a **.NET Framework 4.8 requirement** the server doesn't have (and we chose not to force an upgrade on a shared production-adjacent box). **Abandoned this path** — see Section 5.
- **Project repo**: private GitHub repo (`yusrafaisal/Printech_PT1_PO_Automation`), cloned onto the test server via MinGit. Standard workflow: edit locally → commit → push → `git pull` on server.
  - ⚠️ **Note**: a Personal Access Token was accidentally pasted in plaintext into this chat at one point during setup. Yusra was advised to revoke/rotate it — **confirm this was actually done** if picking this project back up.
- **Item master data**: Printech maintains an Excel export of all items (`ItemCode`, `Item`, `Client_Code`, `Item_Unit`, `CustomerCode`, etc.) from the ERP's own item search screen. This file should live at `item_master/item_master.xlsx` in the project **but is excluded from git** (`.gitignore`) since it's business data, not code — must be placed manually on each machine.

---

## 4. Architecture

Designed explicitly for **scalability** (adding new customers should be cheap) and **fault isolation** (a failure or UI change in one part shouldn't cascade into others). Layered design:

```
Layer 1: Ingestion       — finds PDFs in customer folders, knows nothing about parsing/ERP
Layer 2: Parsing          — PDF → structured data, customer-specific, knows nothing about ERP
Layer 3: Mapping          — structured data → ERP-ready values (item lookup, rate rules), knows nothing about UI
Layer 4: ERP Driver       — ERP-ready values → typed into screen, knows nothing about PDFs/customers
Layer 5: Orchestrator     — coordinates everything, owns error handling/logging/state, checkpointed
```

**Key scalability principle:** adding customer #2 should only require (a) a new folder, (b) a new entry in `customers.json`, (c) a new parser file. Layers 1, 3, 4, 5 are never touched. The expensive one-time work (figuring out how to reliably drive the ERP screen) is being paid once, now, and should not need to be repeated per customer.

**Key robustness principle (per explicit user requirement):** the system must not "stop working midway" or fail silently. The orchestrator (not yet built) is meant to be a **checkpointed state machine** — each PO goes through discrete checkpoints (parsed OK? item mapped OK? ERP fields filled OK? verified OK?) and a failure at any checkpoint stops *that PO only*, logs why, and moves it to a `Needs_Attention` folder — never silently continuing on bad state, and never stalling the whole batch.

### Folder structure (target)

```
PT1_PO_Automation/
├── config/
│   ├── erp_field_map.json      ✅ DONE
│   ├── grid_layout.json         ✅ DONE (but see Section 6 — mid-fix)
│   └── customers.json           ⏳ NOT STARTED
├── item_master/
│   └── item_master.xlsx         ⏳ user has exported this, needs to be placed on each machine
├── parsers/
│   ├── base_parser.py           ⏳ NOT STARTED
│   └── cocacola.py              ⏳ NOT STARTED — no PDF parsing code written yet at all
├── mapping/
│   └── item_lookup.py           ⏳ NOT STARTED (logic was discussed/agreed, not yet written as a file)
├── erp_driver/
│   ├── __init__.py              ✅ DONE
│   ├── window_control.py        ✅ DONE
│   ├── field_filler.py          ✅ DONE (date field handling still unverified live)
│   ├── grid_filler.py           ✅ DONE, recently bug-fixed (see Section 6)
│   ├── item_picker.py           ✅ DONE, recently bug-fixed (see Section 6)
│   └── verification.py          ⏳ NOT STARTED
├── orchestrator/                ⏳ NOT STARTED (whole folder — queue builder, state machine, file mover)
├── gui/                         ⏳ NOT STARTED (Tkinter app — Run button, queue view, activity log)
├── PO_Inbox/CocaCola/{Registered,Unregistered}/   ✅ structure agreed, folders created
├── Done/ , Needs_Attention/     ✅ structure agreed
├── test_manual.py               ✅ DONE — throwaway smoke-test script, NOT part of final product
├── measure_mouse.py             ✅ DONE — dev tool for measuring screen coordinates
└── main.py, requirements.txt    ⏳ NOT STARTED
```

---

## 5. Key technical discoveries about the ERP screen

Investigated via `pywinauto` (`backend="uia"`), using `print_control_identifiers()` to dump the control tree of the running PT-1_Sales window. This is the **only** viable inspection method that worked — `Inspect.exe` (Windows SDK) was never actually installed on the server (search turned up nothing), and Accessibility Insights was blocked by the .NET 4.8 requirement.

**Window title** (exact, needed for `Application(backend="uia").connect(title_re=...)`):
```
PT-1_Sales    PRINTECH PACKAGES (Pvt.) Ltd - [Order Confirmation Information ...]
```

**Top-section fields** (Station Code, Customer Code, etc.) — these ARE addressable via UI Automation as `Edit` controls with stable numeric `auto_id`s. Confirmed mapping (see `config/erp_field_map.json`):

| Field | auto_id | Notes |
|---|---|---|
| Station Code | 35 | |
| Customer Code | 33 | |
| Client Code | 30 | Left blank per business rule |
| Customer P.O.# | 23 | |
| Remarks | 36 | Left blank |
| Pvt SO No. | 22 | Left blank |
| (read-only display, auto-filled) | 31, 32, 34 | Don't write to these — they populate themselves once the corresponding code field above is set |

**Delivery Date / Customer PO Date**: NOT `Edit` controls — they render as `Pane` controls showing date text. Confirmed you CAN click + type directly into them (no forced calendar popup interaction needed), but this has **not yet been tested live** in code — `field_filler.py` has a placeholder locator pattern (`title_re=r"\d{2}/\d{2}/\d{4}"`) that is unverified and may need fixing, especially since there are two date fields that could both match that pattern.

**Item Information grid (bottom table — Code, Name, Rate Applied, Quantity Kgs, Meters, Quantity Pcs, Rate, Amount)**: Does **NOT** expose individual cells to UI Automation — confirmed via control dump, it's a custom-drawn/legacy grid control (common in old Delphi/VB6 apps) that only shows up as one opaque `Pane` with scrollbars. **This means cell-filling must be coordinate-based**, not ID-based. This is the single most fragile part of the system, and known/accepted as such.

**Top "Item" grid** (Schedule Date, Quantity, Pcs, Prod Line #, Station) — confirmed via business-logic conversation with the user: **this grid is NOT used at all for this workflow**. Skip it entirely.

**Item picker popup** ("Quick Searching Window - Items Information..."): Opens when clicking the Code cell. Confirmed to be **nested inside the main PT-1_Sales window** (not a separate top-level OS window) — this tripped up detection early on; must search via `win.child_window(...)`, not `Desktop().windows()`.
- Filter dropdown (choose "Client_Code" etc.) and search text box **ARE** addressable by `auto_id` (5 and 7 respectively) — confirmed in `config/grid_layout.json`.
- The results list itself is **NOT** addressable (same custom-grid problem). Confirmed behavior: typing a unique `Client_Code` + clicking Find narrows results to exactly one row. **Enter does NOT select it — must double-click.** Since Find narrows to one row, the click position is fixed/predictable (measured, not guessed).

**Rate Applied dropdown** (in the Item Information grid, per-row): a 3-option dropdown (Pcs / Kgs / Meters). Confirmed: click to open, then **typing the first letter + Enter selects the option** — no need to click the list item with the mouse.

---

## 6. Current bug / where we are actively stuck

### The bug (status updated)
During early live testing (`test_manual.py`) Steps 1–4 (connect, maximize, Clear+New, fill top fields) worked. Step 5 originally failed because the Code-cell click did not open the item picker popup in one session. That root cause has now been addressed and the popup-opening behaviour is working in the current test session.

### Root cause investigation (summary)
Two issues were identified and addressed:

1. **Coordinate conversion bug (fixed):** code was converting absolute screen coordinates into window-relative coordinates using `win.rectangle()` which includes an invisible resize border. This produced an offset that could miss thin grid rows. The conversion was removed and all clicks now use absolute screen coordinates via `pywinauto.mouse`.

2. **Ghost popup detection (fixed):** `_get_popup()` previously matched stale, hidden child windows. It now checks `.exists()` and `.is_visible()` to ensure the popup is actually on-screen before proceeding.

### Current verification status: PARTIALLY VERIFIED
- The item picker popup now opens and the search filters correctly to a single result in the current RDP session (user confirmed the popup shows `95000106410 / COCA-COLA 2L (RECYCLE ME)`).
- Remaining unverified item: the `first_result_row_offset` coordinate (absolute `(x,y)` to double-click the first result) is still `null` in `config/grid_layout.json` and must be measured in the same RDP session before automated selection will succeed end-to-end.

### Immediate next step (measure-only)
1. Use your local `measure_mouse` helper (you indicated you already have one in a different directory) while the popup is visible and filtered to one result. Hover over the first result row and capture the absolute `(x,y)` coordinate.
2. Provide the measured `(x,y)` here (format: `x=1234, y=567`). I will then update `config/grid_layout.json` (`item_picker_popup.first_result_row_offset`) and, if necessary, tweak `erp_driver/item_picker.py` and commit the change.

Note: all coordinates are resolution- and session-specific; measure inside the same RDP session (1280x720) used for testing.

---

## 7. Confirmed business rules (Coca-Cola specific)

These came from direct conversation with the user and should NOT be assumed to apply to future customers without re-confirming per-customer:

| Rule | Detail |
|---|---|
| OC No. | Auto-generated by ERP — never touch |
| OC Category | `Registered` or `Unregistered` — determined by which folder (not PDF content) the PO came from |
| OC Type | Always `Approved` |
| Station Code | Always `11` |
| Customer Code | Fixed per customer in config (Coca-Cola: `010200030047`) — not read from the PDF |
| Client Code (top field) | Always left blank |
| Customer P.O.# | Read from PDF field `Purch. Order` |
| Delivery Date | Read from PDF `DlvDate` column; if missing, use **today's date** |
| Customer PO Date | Read from PDF `Date:` field |
| Top "Item" grid | **Not used at all** — skip entirely |
| Item matching | PDF's `Material` code (e.g. `410-005-755`) maps to `Client_Code` column in the item master export — **not** the same as the ERP's internal `ItemCode`. Must look up `ItemCode` via `Client_Code` match (optionally also filtered by `CustomerCode`) |
| Rate Applied | Set to `Pcs` for Coca-Cola |
| Quantity | Goes into `Quantity (Pcs)` column for Coca-Cola |
| **Rate — IMPORTANT, Coca-Cola-specific quirk** | The PO's `Price Cr.` is quoted **per 1,000 units**, not per unit. Must enter `PO_price ÷ 1000` into the Rate field so the ERP's auto-calculated Amount comes out correct. This must be a **per-customer config flag** (e.g. `rate_divisor: 1000`), not hardcoded globally — other customers may quote per-unit normally. |
| Workflow order | Always: click **Clear** → click **New** (auto-generates OC No.) → fill fields. Never skip this sequence. |
| Save behavior | **Never auto-save.** Fill everything, leave the order open/unsaved, for a human to review and manually click Save. |

**Sample PO used for testing:** Coca-Cola Beverages Pakistan Ltd, Purchase Order #4500813090, dated 02.04.2026, one line item: material `410-005-755` (`LBL OPP COCACOLA 2.0L`), qty 3,000,000 PC, delivery to Multan by 10.05.2026, price 702.27 PKR (per 1000, per the rule above).

---

## 8. Explicitly deferred / not yet answered

- **Date field automation**: locator pattern is a guess, never tested live. Two date fields exist on screen; need to confirm the script can reliably distinguish and target each one individually.
- **Production server re-measurement**: ALL pixel-coordinate values in `grid_layout.json` were measured on the **test server only**. Before this touches the real production ERP, every coordinate must be re-measured there — different resolution/DPI is expected to shift them.
- **Deployment model**: since this must run inside an interactive desktop session (not a background service), how does it actually get triggered/run reliably every day without someone manually opening a session? Not yet designed.
- **GUI**: no code written yet. Requirements agreed: simple window, folder path + "Run" button (not auto-watching), a queue panel showing customer/file/status, an activity log, and it should auto-bring the ERP window to front once fields are filled for review. Packaged as a standalone `.exe` via PyInstaller (decision made, not yet built).
- **Parser for Coca-Cola PDFs**: zero code written. The PDF itself is clean, well-structured, extractable text (not scanned/image), multi-page item tables possible (PO shown was "Page 1/4" — need to handle PDFs where item lines could span multiple pages).
- **Item lookup module** (`mapping/item_lookup.py`): logic was discussed and a rough Python function was written in chat (using `pandas.read_excel`, matching on `Client_Code` + `CustomerCode`), but this was never actually saved as a real file in the repo — needs to be (re)written.
- **Orchestrator / state machine**: fully undesigned in code, only in high-level architecture discussion. This is what will tie parsing → mapping → ERP driver together with checkpointing and Needs_Attention routing.
- **customers.json**: not created yet, even though `window_control.py` etc. assume config-driven values exist somewhere.

---

## 9. Immediate next steps (in priority order)

1. **Verify the Step 5 fix** — push latest `grid_filler.py`/`item_picker.py` changes, pull on server, re-run `test_manual.py`, confirm the item picker popup now opens and item selection completes correctly end-to-end.
2. **Test date field filling live** — currently unverified placeholder code.
3. **Complete a full successful dry run** of Steps 1–5 filling in the real sample Coca-Cola PO's single line item, entirely by hand-entering the parsed values into `test_manual.py`'s prompts (parser doesn't exist yet, so this is still manual input for now).
4. **Write `mapping/item_lookup.py`** for real, using the actual `item_master.xlsx`.
5. **Write `parsers/cocacola.py`** to extract PO#, dates, and line items from the PDF automatically (pdfplumber or PyMuPDF recommended — PDF is clean extractable text).
6. **Write `config/customers.json`** to hold Coca-Cola's config values (Customer Code, Station Code, rate_divisor, etc.) instead of hardcoding them in test scripts.
7. Build the orchestrator (state machine + queue + file-moving) and the GUI.
8. Only after all of the above works reliably on the test server: re-measure all coordinates on the production server and repeat validation there before going live.

---

## 10. Useful reference commands (test server)

```powershell
# Run Python (portable install, must use full path unless cd'd into PyPortable)
C:\PyPortable\python.exe <script.py>

# Git (MinGit, portable, must use full path)
C:\MinGit\cmd\git.exe pull

# From inside the project folder:
cd C:\Users\erp_support\Desktop\PT1_PO_Automation
C:\PyPortable\python.exe test_manual.py

# Measure a screen coordinate (hold mouse still 5 sec over target point)
C:\PyPortable\python.exe measure_mouse.py

# List all open window titles (useful when a window/popup can't be found by title)
C:\PyPortable\python.exe list_windows.py

# Dump full control tree of a window (for finding auto_ids of new/unknown fields)
C:\PyPortable\python.exe inspect_erp.py
```

## 11. Recent actions and immediate next step (2026-07-20)

- **Progress:** small but important fixes were implemented in the ERP driver:
  - `erp_driver/grid_filler.py` now uses absolute screen coordinates for the initial Code-cell click and relies on `pywinauto.mouse` for clicks.
  - `erp_driver/item_picker.py` added an experimentally-determined filter dropdown coordinate `FILTER_DROPDOWN_COORD = (263, 900)` and improved popup detection by checking `.exists()` and `.is_visible()`.
  - These changes were coded and pushed locally but are **not yet verified** on the test server — `test_manual.py` must be re-run to confirm.

- **What happened in the last manual run:** Steps 1–4 (Connect, Maximize, Clear+New, Fill top-section) completed successfully. Step 5 (open item picker and select first result) did not complete because the `first_result_row_offset` in `config/grid_layout.json` was still `null` (not measured). The code now raises a clear error in that case.

- **Immediate next action (do this on the TEST RDP session at 1280x720):**
  1. Run `test_manual.py` and proceed through Step 5 up to and including the Find operation (stop after the popup has been filtered to one result).
 2. Run `measure_mouse.py` on the same RDP session and hover the mouse over the first result row in the popup for a few seconds; note the absolute `(x,y)` coordinates printed by the tool.
 3. Edit `config/grid_layout.json` and set `item_picker_popup.first_result_row_offset.x` and `.y` to the measured numbers.
  4. Commit & push the change, then on the test server `git pull` and re-run `test_manual.py` end-to-end. Confirm that the popup is opened, filtered, and that `item_picker.select_first_result()` double-clicks the correct row and the Code/Name fields populate.

- **Why this is required:** the popup results grid is a legacy custom-drawn control and does not expose cells via UIA; double-clicking the exact absolute coordinates is the only reliable method. These coordinates are resolution- and session-specific and must be measured inside the same RDP session where the ERP runs.

- **Quick commands:**
```powershell
C:\PyPortable\python.exe test_manual.py
C:\PyPortable\python.exe measure_mouse.py
# After editing config:
C:\MinGit\cmd\git.exe commit -am "Update first_result_row_offset" && C:\MinGit\cmd\git.exe push
```

- **Notes:**
  - `FILTER_DROPDOWN_COORD` = `(263, 900)` was found experimentally for the current test session and is stored in [erp_driver/item_picker.py](erp_driver/item_picker.py).
  - If the RDP resolution, DPI scaling, or the ERP window state changes, re-measure both the filter dropdown and the first result row.

### Quick verification update (2026-07-20, user-run)

- The item picker popup was opened and the search filtered correctly to a single result: **COCA-COLA 2L (RECYCLE ME)** with `Client_Code` **410-005-755**. The UI shows the first result row containing `95000106410 / COCA-COLA 2L (RECYCLE ME)`.
- Next step: you will run your local `measure_mouse` helper (in your other directory), hover over the first result row, and tell me the absolute `(x,y)` coordinate. Once you provide the numbers I will update both `config/grid_layout.json` (`item_picker_popup.first_result_row_offset`) and `erp_driver/item_picker.py` (if any dropdown coordinate tweaks are needed), and then commit the changes.


