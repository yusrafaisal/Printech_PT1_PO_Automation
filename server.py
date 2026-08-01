"""
server.py — FastAPI web interface for PT-1 PO Automation.
Run: C:\PyPortable\python.exe server.py
Open: http://localhost:8000
"""

import asyncio
import importlib
import json
import os
import shutil
import subprocess
import sys
import threading
import traceback
from datetime import date
from pathlib import Path

from fastapi import FastAPI, File, Form, UploadFile, HTTPException
from fastapi.responses import HTMLResponse, StreamingResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

BASE_DIR = Path(__file__).parent.resolve()
PO_INBOX = BASE_DIR / "PO_Inbox"
TODO_DIR  = PO_INBOX / "To Do"
COMP_DIR  = PO_INBOX / "Completed"
FAIL_DIR  = PO_INBOX / "Failed"
OUT_DIR   = BASE_DIR / "Output"

sys.path.insert(0, str(BASE_DIR))

app = FastAPI()

# ── SSE log queue (one global run at a time) ─────────────────────────────────
_log_queue: asyncio.Queue | None = None
_running = False


# ── HTML ─────────────────────────────────────────────────────────────────────

@app.get("/", response_class=HTMLResponse)
async def index():
    html_path = BASE_DIR / "templates" / "index.html"
    return HTMLResponse(html_path.read_text(encoding="utf-8"))


# ── folder tree ──────────────────────────────────────────────────────────────

@app.get("/api/tree")
async def get_tree():
    tree = []
    if not TODO_DIR.is_dir():
        return []
    for customer in sorted(TODO_DIR.iterdir()):
        if not customer.is_dir():
            continue
        c = {"name": customer.name, "children": []}
        for tax in sorted(customer.iterdir()):
            if not tax.is_dir():
                continue
            t = {"name": tax.name, "children": []}
            for f in sorted(tax.iterdir()):
                if f.suffix.lower() == ".pdf":
                    t["children"].append({"name": f.name, "path": str(f)})
            c["children"].append(t)
        tree.append(c)
    return tree


# ── upload ────────────────────────────────────────────────────────────────────

@app.get("/api/destinations")
async def get_destinations():
    combos = []
    if TODO_DIR.is_dir():
        for customer in sorted(TODO_DIR.iterdir()):
            if not customer.is_dir(): continue
            for tax in sorted(customer.iterdir()):
                if tax.is_dir():
                    combos.append({
                        "label": f"{customer.name} / {tax.name}",
                        "path": str(tax)
                    })
    return combos


@app.post("/api/upload")
async def upload(dest: str = Form(...), files: list[UploadFile] = File(...)):
    dest_path = Path(dest)
    if not dest_path.is_dir():
        raise HTTPException(400, "Destination folder not found")
    saved = []
    for f in files:
        out = dest_path / f.filename
        out.write_bytes(await f.read())
        saved.append(f.filename)
    return {"saved": saved}


# ── delete ────────────────────────────────────────────────────────────────────

@app.delete("/api/file")
async def delete_file(path: str):
    p = Path(path)
    if not p.is_file() or p.suffix.lower() != ".pdf":
        raise HTTPException(400, "Invalid file")
    # must be inside To Do
    try:
        p.relative_to(TODO_DIR)
    except ValueError:
        raise HTTPException(403, "Can only delete files in To Do folder")
    p.unlink()
    return {"deleted": p.name}


# ── open folder in explorer ───────────────────────────────────────────────────

@app.get("/api/open-folder")
async def open_folder(name: str):
    folders = {
        "todo":      TODO_DIR,
        "completed": COMP_DIR,
        "failed":    FAIL_DIR,
        "output":    OUT_DIR,
    }
    path = folders.get(name)
    if not path:
        raise HTTPException(400, "Unknown folder")
    path.mkdir(parents=True, exist_ok=True)
    subprocess.Popen(f'explorer "{path}"')
    return {"opened": str(path)}


# ── run (SSE streaming) ───────────────────────────────────────────────────────

@app.get("/api/run/{server}")
async def run_server(server: str):
    global _running, _log_queue
    if server not in ("official", "unofficial"):
        raise HTTPException(400, "Invalid server")
    if _running:
        raise HTTPException(409, "A run is already in progress")

    _running = True
    _log_queue = asyncio.Queue()
    loop = asyncio.get_event_loop()

    def _worker():
        import orchestrator as orc
        import excel_writer
        importlib.reload(excel_writer)
        importlib.reload(orc)

        class Writer:
            def write(self, text):
                text = text.strip()
                if text:
                    msg = _friendly(text)
                    if msg:
                        loop.call_soon_threadsafe(_log_queue.put_nowait, msg)
            def flush(self): pass

        orig = sys.stdout
        sys.stdout = Writer()
        try:
            ok, fail = orc.run(server)
            summary = f"Completed: {ok} PO(s) processed" + (f", {fail} failed." if fail else ".")
            loop.call_soon_threadsafe(_log_queue.put_nowait,
                json.dumps({"tag": "ok" if fail == 0 else "warn", "text": summary}))
        except Exception:
            loop.call_soon_threadsafe(_log_queue.put_nowait,
                json.dumps({"tag": "err", "text": traceback.format_exc()}))
        finally:
            sys.stdout = orig
            loop.call_soon_threadsafe(_log_queue.put_nowait, "__DONE__")

    threading.Thread(target=_worker, daemon=True).start()

    async def stream():
        global _running
        try:
            while True:
                msg = await _log_queue.get()
                if msg == "__DONE__":
                    _running = False
                    yield "data: __DONE__\n\n"
                    break
                yield f"data: {msg}\n\n"
        except asyncio.CancelledError:
            _running = False

    return StreamingResponse(stream(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache",
                                      "X-Accel-Buffering": "no"})


def _friendly(text: str) -> str:
    import os
    if "[orchestrator] Starting" in text:
        srv = "Official (Registered)" if "official" in text else "Unofficial (Unregistered)"
        return json.dumps({"tag": "ok", "text": f"Starting run — {srv} server..."})
    if "Found" in text and "PDF(s)" in text:
        try: n = text.split("Found")[1].split("PDF")[0].strip()
        except: n = "?"
        return json.dumps({"tag": "", "text": f"Found {n} PO PDF(s) to process."})
    if "[OK] Parsed" in text:
        try:
            fname = os.path.basename(text.split("Parsed")[1].split("\u2192")[0].strip())
            items = text.split("\u2192")[-1].strip().replace("item(s)", "line item(s)")
        except: fname, items = text, ""
        return json.dumps({"tag": "ok", "text": f"Parsed: {fname}  \u2192  {items}"})
    if "[move]" in text and "Completed" in text:
        try: fname = text.split("[move]")[1].split("\u2192")[0].strip()
        except: fname = ""
        return json.dumps({"tag": "", "text": f"Moved to Completed: {fname}"})
    if "[move]" in text and "Failed" in text:
        try: fname = text.split("[move]")[1].split("\u2192")[0].strip()
        except: fname = ""
        return json.dumps({"tag": "err", "text": f"Moved to Failed: {fname}"})
    if "[WARN]" in text and "client_code" in text:
        try: codes = text.split("{")[1].split("}")[0]
        except: codes = ""
        return json.dumps({"tag": "warn", "text": f"Some items had no match in item master (marked red in Excel).\nUnmatched codes: {codes}"})
    if "[OK] Written" in text:
        try:
            fname = os.path.basename(text.split("Written:")[1].split("(")[0].strip())
            rows  = text.split("(")[1].split("rows")[0].strip()
            return json.dumps({"tag": "ok", "text": f"Excel saved: {fname}  ({rows} rows)"})
        except: return json.dumps({"tag": "ok", "text": "Excel file saved."})
    if "[orchestrator] Excel written" in text or "Done. Success=" in text:
        return ""
    if "No PDFs found" in text:
        return json.dumps({"tag": "warn", "text": "No PDF files found in To Do folder for this server."})
    if "[FAIL]" in text:
        try: fname = text.split("[FAIL]")[1].split("\n")[0].strip()
        except: fname = ""
        return json.dumps({"tag": "err", "text": f"Failed to parse: {fname}"})
    if "No orders parsed" in text:
        return json.dumps({"tag": "warn", "text": "No orders were parsed successfully."})
    return json.dumps({"tag": "", "text": text})


# ── run status ────────────────────────────────────────────────────────────────

@app.get("/api/status")
async def status():
    return {"running": _running}


if __name__ == "__main__":
    import uvicorn
    print("Starting PT-1 PO Automation server...")
    print("Open http://localhost:8000 in Chrome")
    uvicorn.run(app, host="127.0.0.1", port=8000)
