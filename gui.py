"""
gui.py
Simple launcher GUI for PT-1 Sales Order Automation.

Two buttons:
  - Run Registered   → orchestrator.py --server official
  - Run Unregistered → orchestrator.py --server unofficial

Live log output streams into the text area while the process runs.
Buttons are disabled while a run is in progress.

Usage:
    C:\\PyPortable\\python.exe gui.py
"""

import tkinter as tk
from tkinter import scrolledtext
import subprocess
import threading
import sys
import os

PYTHON = sys.executable  # same Python that launched this script
SCRIPT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "orchestrator.py")

# ── Colours ──────────────────────────────────────────────────────────────────
BG          = "#1e1e2e"   # dark background
PANEL       = "#2a2a3d"   # log panel background
BTN_REG     = "#2ecc71"   # green  → Registered / official
BTN_UNREG   = "#3498db"   # blue   → Unregistered / unofficial
BTN_FG      = "#ffffff"
BTN_DISABLE = "#555566"
TEXT_FG     = "#d4d4d8"
TEXT_OK     = "#2ecc71"
TEXT_ERR    = "#e74c3c"
TEXT_INFO   = "#94a3b8"
TITLE_FG    = "#ffffff"


class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("PT-1 Sales Order Automation")
        self.configure(bg=BG)
        self.resizable(True, True)
        self.minsize(680, 480)
        self._running = False
        self._build_ui()
        # Centre window
        self.update_idletasks()
        w, h = 780, 560
        x = (self.winfo_screenwidth()  - w) // 2
        y = (self.winfo_screenheight() - h) // 2
        self.geometry(f"{w}x{h}+{x}+{y}")

    # ── UI construction ───────────────────────────────────────────────────────

    def _build_ui(self):
        # Title bar
        header = tk.Frame(self, bg=BG, pady=18)
        header.pack(fill="x", padx=24)
        tk.Label(header, text="PT-1  Sales Order Automation",
                 font=("Segoe UI", 15, "bold"), bg=BG, fg=TITLE_FG).pack(side="left")

        self._status_lbl = tk.Label(header, text="Idle",
                                    font=("Segoe UI", 10), bg=BG, fg=TEXT_INFO)
        self._status_lbl.pack(side="right", padx=4)

        # Button row
        btn_row = tk.Frame(self, bg=BG)
        btn_row.pack(fill="x", padx=24, pady=(0, 14))

        self._btn_reg = self._make_button(
            btn_row, "▶  Run Registered", BTN_REG,
            lambda: self._start("official", "Registered")
        )
        self._btn_reg.pack(side="left", padx=(0, 12), ipady=8, ipadx=16)

        self._btn_unreg = self._make_button(
            btn_row, "▶  Run Unregistered", BTN_UNREG,
            lambda: self._start("unofficial", "Unregistered")
        )
        self._btn_unreg.pack(side="left", ipady=8, ipadx=16)

        self._btn_clear = tk.Button(
            btn_row, text="Clear log",
            font=("Segoe UI", 9), bg=PANEL, fg=TEXT_INFO,
            activebackground=BG, activeforeground=TEXT_FG,
            relief="flat", bd=0, cursor="hand2",
            command=self._clear_log
        )
        self._btn_clear.pack(side="right")

        # Log area
        log_frame = tk.Frame(self, bg=PANEL, bd=0)
        log_frame.pack(fill="both", expand=True, padx=24, pady=(0, 20))

        self._log = scrolledtext.ScrolledText(
            log_frame,
            font=("Consolas", 9),
            bg=PANEL, fg=TEXT_FG,
            insertbackground=TEXT_FG,
            relief="flat", bd=8,
            state="disabled",
            wrap="word",
        )
        self._log.pack(fill="both", expand=True)

        # Tag colours for log lines
        self._log.tag_config("ok",   foreground=TEXT_OK)
        self._log.tag_config("err",  foreground=TEXT_ERR)
        self._log.tag_config("info", foreground=TEXT_INFO)
        self._log.tag_config("head", foreground=TITLE_FG, font=("Consolas", 9, "bold"))

    def _make_button(self, parent, text, colour, command):
        return tk.Button(
            parent, text=text,
            font=("Segoe UI", 10, "bold"),
            bg=colour, fg=BTN_FG,
            activebackground=colour, activeforeground=BTN_FG,
            relief="flat", bd=0, cursor="hand2",
            command=command,
        )

    # ── Log helpers ───────────────────────────────────────────────────────────

    def _append(self, line, tag=""):
        self._log.configure(state="normal")
        self._log.insert("end", line + "\n", tag)
        self._log.see("end")
        self._log.configure(state="disabled")

    def _clear_log(self):
        self._log.configure(state="normal")
        self._log.delete("1.0", "end")
        self._log.configure(state="disabled")

    def _classify(self, line):
        """Return a log tag based on line content."""
        low = line.lower()
        if any(k in low for k in ("error", "failed", "skip", "warn")):
            return "err"
        if any(k in low for k in ("done", "parsed", "connected", "moved to done")):
            return "ok"
        if line.startswith("===") or line.startswith("---"):
            return "head"
        return ""

    # ── Run logic ─────────────────────────────────────────────────────────────

    def _start(self, server, label):
        if self._running:
            return
        self._running = True
        self._set_buttons(disabled=True)
        self._status_lbl.config(text=f"Running — {label}…", fg=BTN_REG if server == "official" else BTN_UNREG)
        self._append(f"{'='*60}", "head")
        self._append(f"  Starting {label} run  ({server} server)", "head")
        self._append(f"{'='*60}", "head")

        thread = threading.Thread(
            target=self._run_orchestrator,
            args=(server,),
            daemon=True,
        )
        thread.start()

    def _run_orchestrator(self, server):
        cmd = [PYTHON, SCRIPT, "--server", server]
        try:
            proc = subprocess.Popen(
                cmd,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                bufsize=1,
                cwd=os.path.dirname(SCRIPT),
            )
            for line in proc.stdout:
                line = line.rstrip()
                tag = self._classify(line)
                self.after(0, self._append, line, tag)
            proc.wait()
            rc = proc.returncode
            if rc == 0:
                self.after(0, self._append, "\n  ✓ Run complete.", "ok")
            else:
                self.after(0, self._append, f"\n  ✗ Process exited with code {rc}.", "err")
        except Exception as e:
            self.after(0, self._append, f"  GUI ERROR launching orchestrator: {e}", "err")
        finally:
            self.after(0, self._on_done)

    def _on_done(self):
        self._running = False
        self._set_buttons(disabled=False)
        self._status_lbl.config(text="Idle", fg=TEXT_INFO)

    def _set_buttons(self, disabled):
        state = "disabled" if disabled else "normal"
        bg_reg   = BTN_DISABLE if disabled else BTN_REG
        bg_unreg = BTN_DISABLE if disabled else BTN_UNREG
        self._btn_reg.config(state=state, bg=bg_reg, activebackground=bg_reg)
        self._btn_unreg.config(state=state, bg=bg_unreg, activebackground=bg_unreg)


if __name__ == "__main__":
    app = App()
    app.mainloop()
