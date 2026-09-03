"""
gui.py — PT-1 PO Automation GUI.
- Run Registered / Unregistered buttons with live log
- Folder shortcuts: To Do, Completed, Failed, Output
- Upload PDFs directly into To Do/<customer>/<tax_status>/
- Open/delete files from To Do via file manager panel
"""

import importlib
import os
import queue
import shutil
import subprocess
import sys
import threading
import traceback
import tkinter as tk
from tkinter import filedialog, messagebox, scrolledtext, ttk
from datetime import date

import sys
if getattr(sys, 'frozen', False):
    # --onedir: exe is at <project_root>/PT1_PO_Automation/PT1_PO_Automation.exe
    # go two levels up (exe -> inner folder -> project root)
    BASE_DIR = os.path.dirname(os.path.dirname(sys.executable))
else:
    BASE_DIR = os.path.dirname(os.path.abspath(__file__))

# Force working directory to project root so all relative paths resolve correctly
os.chdir(BASE_DIR)
PO_INBOX  = os.path.join(BASE_DIR, "PO_Inbox")
TODO_DIR  = os.path.join(PO_INBOX, "To Do")
COMP_DIR  = os.path.join(PO_INBOX, "Completed")
FAIL_DIR  = os.path.join(PO_INBOX, "Failed")
OUT_DIR   = os.path.join(BASE_DIR, "Output")

if BASE_DIR not in sys.path:
    sys.path.insert(0, BASE_DIR)

import orchestrator as orc


def _open_folder(path: str):
    os.makedirs(path, exist_ok=True)
    subprocess.Popen(f'explorer "{path}"')


class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("PT-1 PO Automation")
        self.geometry("860x640")
        self.resizable(True, True)
        self._running = False
        self._log_queue = queue.Queue()
        self._build_ui()
        self._refresh_tree()
        self._poll_log()

    # ── UI build ──────────────────────────────────────────────────────────

    def _build_ui(self):
        # ── title ────────────────────────────────────────────────────────
        tk.Label(self, text="PT-1 Sales Order Automation",
                 font=("Arial", 14, "bold")).pack(anchor="w", padx=16, pady=(10, 4))

        # ── run buttons ──────────────────────────────────────────────────
        run_frame = tk.Frame(self)
        run_frame.pack(fill=tk.X, padx=16, pady=2)

        self._btn_reg = tk.Button(
            run_frame, text="▶  Run Registered",
            bg="#2F6EBA", fg="white", font=("Arial", 11, "bold"),
            padx=12, pady=6, command=lambda: self._start_run("official"))
        self._btn_reg.pack(side=tk.LEFT, padx=(0, 8))

        self._btn_unreg = tk.Button(
            run_frame, text="▶  Run Unregistered",
            bg="#1A7A4A", fg="white", font=("Arial", 11, "bold"),
            padx=12, pady=6, command=lambda: self._start_run("unofficial"))
        self._btn_unreg.pack(side=tk.LEFT)

        # ── folder shortcut buttons ───────────────────────────────────────
        folder_frame = tk.LabelFrame(self, text="Open Folder", font=("Arial", 9))
        folder_frame.pack(fill=tk.X, padx=16, pady=(6, 2))

        for label, path in [
            ("📂 To Do",    TODO_DIR),
            ("✅ Completed", COMP_DIR),
            ("❌ Failed",    FAIL_DIR),
            ("📊 Output",   OUT_DIR),
        ]:
            tk.Button(folder_frame, text=label, font=("Arial", 9),
                      padx=8, pady=3,
                      command=lambda p=path: _open_folder(p)
                      ).pack(side=tk.LEFT, padx=4, pady=4)

        # ── main pane: left = file manager, right = log ───────────────────
        pane = tk.PanedWindow(self, orient=tk.HORIZONTAL, sashwidth=5)
        pane.pack(fill=tk.BOTH, expand=True, padx=16, pady=6)

        # left: To Do file manager
        left = tk.Frame(pane)
        pane.add(left, minsize=260)

        tk.Label(left, text="To Do — Files", font=("Arial", 10, "bold"),
                 anchor="w").pack(fill=tk.X)

        tree_frame = tk.Frame(left)
        tree_frame.pack(fill=tk.BOTH, expand=True)

        self._tree = ttk.Treeview(tree_frame, show="tree", selectmode="browse")
        vsb = ttk.Scrollbar(tree_frame, orient="vertical", command=self._tree.yview)
        self._tree.configure(yscrollcommand=vsb.set)
        vsb.pack(side=tk.RIGHT, fill=tk.Y)
        self._tree.pack(fill=tk.BOTH, expand=True)

        btn_row = tk.Frame(left)
        btn_row.pack(fill=tk.X, pady=2)

        tk.Button(btn_row, text="⬆ Upload File", font=("Arial", 9),
                  bg="#555", fg="white", padx=6,
                  command=self._upload_pdf).pack(side=tk.LEFT, padx=(0, 4))

        tk.Button(btn_row, text="🗑 Delete", font=("Arial", 9),
                  bg="#8B0000", fg="white", padx=6,
                  command=self._delete_selected).pack(side=tk.LEFT)

        tk.Button(btn_row, text="↻ Refresh", font=("Arial", 9),
                  padx=6, command=self._refresh_tree).pack(side=tk.RIGHT)

        # right: log
        right = tk.Frame(pane)
        pane.add(right, minsize=380)

        tk.Label(right, text="Log", font=("Arial", 10, "bold"),
                 anchor="w").pack(fill=tk.X)

        self._log = scrolledtext.ScrolledText(
            right, state="disabled", font=("Consolas", 9),
            bg="#1e1e1e", fg="#d4d4d4")
        self._log.pack(fill=tk.BOTH, expand=True)
        self._log.tag_config("err",  foreground="#f48771")
        self._log.tag_config("ok",   foreground="#89d185")
        self._log.tag_config("warn", foreground="#e5c07b")

        # ── status bar ────────────────────────────────────────────────────
        self._status_var = tk.StringVar(value="Ready.")
        tk.Label(self, textvariable=self._status_var, font=("Arial", 9),
                 anchor="w", relief=tk.SUNKEN).pack(fill=tk.X, padx=0, pady=0)

    # ── tree (To Do file manager) ─────────────────────────────────────────

    def _refresh_tree(self):
        self._tree.delete(*self._tree.get_children())
        if not os.path.isdir(TODO_DIR):
            return
        for customer in sorted(os.listdir(TODO_DIR)):
            cust_path = os.path.join(TODO_DIR, customer)
            if not os.path.isdir(cust_path):
                continue
            cust_node = self._tree.insert("", "end", text=f"📁 {customer}",
                                          values=[cust_path], open=True)
            for tax in sorted(os.listdir(cust_path)):
                tax_path = os.path.join(cust_path, tax)
                if not os.path.isdir(tax_path):
                    continue
                tax_node = self._tree.insert(cust_node, "end",
                                             text=f"  📂 {tax}",
                                             values=[tax_path], open=True)
                for fname in sorted(os.listdir(tax_path)):
                    flower = fname.lower()
                    if flower.endswith(".pdf"):
                        icon = "📄"
                    elif flower.endswith(".xlsx"):
                        icon = "📊"
                    elif any(flower.endswith(e) for e in (".jpg", ".jpeg", ".png")):
                        icon = "🖼️"
                    else:
                        continue
                    fpath = os.path.join(tax_path, fname)
                    self._tree.insert(tax_node, "end",
                                      text=f"    {icon} {fname}",
                                      values=[fpath])

    def _selected_path(self) -> str | None:
        sel = self._tree.selection()
        if not sel:
            return None
        return self._tree.item(sel[0], "values")[0]

    def _upload_pdf(self):
        """Let user pick customer + tax status, then copy PDFs in."""
        # collect available customer/tax combos
        combos = []
        if os.path.isdir(TODO_DIR):
            for customer in sorted(os.listdir(TODO_DIR)):
                cust_path = os.path.join(TODO_DIR, customer)
                if not os.path.isdir(cust_path):
                    continue
                for tax in sorted(os.listdir(cust_path)):
                    tax_path = os.path.join(cust_path, tax)
                    if os.path.isdir(tax_path):
                        combos.append((f"{customer} / {tax}", tax_path))

        if not combos:
            messagebox.showinfo("No folders",
                "No customer folders found in To Do.\n"
                "Create them first (e.g. To Do/COCA COLA/Registered/).")
            return

        # picker dialog
        dlg = tk.Toplevel(self)
        dlg.title("Upload File — Select Destination")
        dlg.geometry("360x200")
        dlg.grab_set()

        tk.Label(dlg, text="Select destination folder:",
                 font=("Arial", 10)).pack(pady=(12, 4))

        var = tk.StringVar(value=combos[0][0])
        combo_map = {label: path for label, path in combos}

        cb = ttk.Combobox(dlg, textvariable=var, state="readonly",
                          values=[c[0] for c in combos], width=40)
        cb.pack(pady=4)

        def _do_upload():
            dest_dir = combo_map[var.get()]
            files = filedialog.askopenfilenames(
                title="Select PDF(s)", initialdir=dest_dir,
                filetypes=[("PO files", "*.pdf *.PDF *.xlsx *.XLSX *.jpg *.jpeg *.png"), ("PDF files", "*.pdf *.PDF"), ("Excel files", "*.xlsx *.XLSX"), ("Image files", "*.jpg *.jpeg *.png")])
            if files:
                for f in files:
                    shutil.copy2(f, os.path.join(dest_dir, os.path.basename(f)))
                self._refresh_tree()
                self._log_write(f"Uploaded {len(files)} file(s) → {var.get()}\n", "ok")
            dlg.destroy()

        tk.Button(dlg, text="Browse & Upload", bg="#2F6EBA", fg="white",
                  font=("Arial", 10), command=_do_upload).pack(pady=10)

    def _delete_selected(self):
        path = self._selected_path()
        if not path or not os.path.isfile(path):
            messagebox.showinfo("Select a file", "Please select a PDF file to delete.")
            return
        if messagebox.askyesno("Confirm Delete",
                               f"Delete {os.path.basename(path)}?"):
            os.remove(path)
            self._refresh_tree()
            self._log_write(f"Deleted: {os.path.basename(path)}\n", "warn")

    # ── run logic ─────────────────────────────────────────────────────────

    def _start_run(self, server: str):
        if self._running:
            messagebox.showwarning("Busy", "A run is already in progress.")
            return
        self._running = True
        self._set_buttons(False)
        label = "Registered" if server == "official" else "Unregistered"
        self._status_var.set(f"Running {label}…")
        self._log_write(f"\n{'─'*50}\n  {label} Run  |  {date.today()}\n{'─'*50}\n", "ok")
        threading.Thread(target=self._run_thread, args=(server,), daemon=True).start()

    def _run_thread(self, server: str):
        try:
            import excel_writer
            importlib.reload(excel_writer)
            importlib.reload(orc)
        except Exception:
            self._log_queue.put(("err", traceback.format_exc()))

        orig_stdout = sys.stdout
        sys.stdout = _QueueWriter(self._log_queue)
        try:
            ok, fail = orc.run(server)
            tag = "ok" if fail == 0 else "warn"
            summary = f"Completed: {ok} PO(s) processed successfully" + (f", {fail} failed." if fail else ".")
            self._log_queue.put((tag, f"\n{summary}\n"))
            label = "Registered" if server == "official" else "Unregistered"
            self._log_queue.put(("status", f"Done — {ok} PO(s) processed  |  Output/{label}.xlsx  |  {fail} failed"))
        except Exception:
            self._log_queue.put(("err", traceback.format_exc()))
            self._log_queue.put(("status", "Run failed — see log above."))
        finally:
            sys.stdout = orig_stdout
            self._log_queue.put(("done", ""))

    # ── log / poll ────────────────────────────────────────────────────────

    def _poll_log(self):
        try:
            while True:
                tag, text = self._log_queue.get_nowait()
                if tag == "done":
                    self._running = False
                    self._set_buttons(True)
                    self._refresh_tree()
                elif tag == "status":
                    self._status_var.set(text)
                else:
                    self._log_write(text, tag)
        except queue.Empty:
            pass
        self.after(100, self._poll_log)

    def _log_write(self, text: str, tag: str = ""):
        self._log.configure(state="normal")
        if tag in ("err", "ok", "warn"):
            self._log.insert(tk.END, text, tag)
        else:
            self._log.insert(tk.END, text)
        self._log.configure(state="disabled")
        self._log.see(tk.END)

    def _set_buttons(self, enabled: bool):
        state = "normal" if enabled else "disabled"
        self._btn_reg.configure(state=state)
        self._btn_unreg.configure(state=state)


class _QueueWriter:
    def __init__(self, q): self._q = q

    def write(self, text):
        text = text.strip()
        if not text:
            return
        tag, friendly = self._translate(text)
        if friendly:
            self._q.put((tag, friendly + "\n"))

    def flush(self): pass

    @staticmethod
    def _translate(text):
        import os
        if "[orchestrator] Starting" in text:
            if "official" in text:
                return "ok", "Starting run for Registered customers (Official Server)..."
            return "ok", "Starting run for Unregistered customers (Unofficial Server)..."
        if "Found" in text and "PDF(s)" in text:
            try: n = text.split("Found")[1].split("PDF")[0].strip()
            except: n = "?"
            return "", f"Found {n} PO PDF(s) to process."
        if "[OK] Parsed" in text:
            try:
                fname = os.path.basename(text.split("Parsed")[1].split("->")[0].strip().split(chr(8594))[0].strip())
                items = text.split(chr(8594))[-1].strip().replace("item(s)", "line item(s)")
            except: fname, items = text, ""
            return "ok", f"Parsed:  {fname}  ->  {items}"
        if "[move]" in text and "Completed" in text:
            try: fname = text.split("[move]")[1].split("->")[0].strip().split(chr(8594))[0].strip()
            except: fname = ""
            return "", f"Moved to Completed:  {fname}"
        if "[move]" in text and "Failed" in text:
            try: fname = text.split("[move]")[1].split("->")[0].strip().split(chr(8594))[0].strip()
            except: fname = ""
            return "err", f"Moved to Failed:  {fname}"
        if "[WARN]" in text and "client_code" in text:
            try: codes = text.split("{")[1].split("}")[0]
            except: codes = ""
            return "warn", f"Warning: Some items had no match in item master (marked red in Excel).\n  Unmatched codes: {codes}"
        if "[OK] Written" in text:
            try:
                fname = os.path.basename(text.split("Written:")[1].split("(")[0].strip())
                rows  = text.split("(")[1].split("rows")[0].strip()
                return "ok", f"Excel file saved:  {fname}  ({rows} rows)"
            except: return "ok", "Excel file saved."
        if "[orchestrator] Excel written" in text:
            return "", ""
        if "No PDFs found" in text:
            return "warn", "No PDF files found in To Do folder for this server."
        if "[FAIL]" in text:
            try: fname = text.split("[FAIL]")[1].split("\n")[0].strip()
            except: fname = ""
            return "err", f"Failed to parse: {fname}. File moved to Failed folder."
        if "No orders parsed" in text:
            return "warn", "No orders were parsed successfully."
        if "Done. Success=" in text or "[orchestrator] Starting" in text:
            return "", ""
        return "", text


if __name__ == "__main__":
    App().mainloop()