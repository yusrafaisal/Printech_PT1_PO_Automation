"""
gui.py - Browser-based launcher for PT-1 Sales Order Automation.
No third-party packages required -- Python stdlib only.

Usage: C:\PyPortable\python.exe gui.py
  OR double-click Launch_PT1.bat on the desktop.
"""

import http.server, threading, subprocess, sys, os, webbrowser

PORT   = 5050
PYTHON = sys.executable
SCRIPT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "orchestrator.py")
CWD    = os.path.dirname(os.path.abspath(__file__))
_running  = False
_run_lock = threading.Lock()

HTML = b"""<!DOCTYPE html>
<html lang="en"><head><meta charset="UTF-8">
<title>PT-1 Sales Order Automation</title>
<style>
*{box-sizing:border-box;margin:0;padding:0}
body{background:#1e1e2e;color:#d4d4d8;font-family:'Segoe UI',sans-serif;
     height:100vh;display:flex;flex-direction:column;padding:28px 32px 20px;gap:18px}
header{display:flex;align-items:center;justify-content:space-between}
h1{font-size:17px;font-weight:700;color:#fff}
#status{font-size:12px;color:#94a3b8}
.btn-row{display:flex;gap:12px;align-items:center}
button{padding:10px 24px;border:none;border-radius:6px;font-size:13px;
       font-weight:700;cursor:pointer;color:#fff}
button:disabled{opacity:.38;cursor:not-allowed}
#btn-reg{background:#2ecc71}
#btn-unreg{background:#3498db}
#btn-clear{margin-left:auto;background:transparent;color:#94a3b8;font-weight:400;
           font-size:12px;padding:6px 12px;border:1px solid #3a3a4e;border-radius:5px;cursor:pointer}
#btn-clear:hover{color:#d4d4d8;border-color:#d4d4d8}
#log{flex:1;background:#2a2a3d;border-radius:8px;padding:14px 16px;
     overflow-y:auto;font-family:Consolas,monospace;font-size:12px;
     line-height:1.65;white-space:pre-wrap;word-break:break-all}
.ok{color:#2ecc71}.err{color:#e74c3c}.head{color:#fff;font-weight:bold}
</style></head><body>
<header><h1>PT-1 &nbsp;Sales Order Automation</h1><span id="status">Idle</span></header>
<div class="btn-row">
  <button id="btn-reg"   onclick="run('official')">&#9654; Run Registered</button>
  <button id="btn-unreg" onclick="run('unofficial')">&#9654; Run Unregistered</button>
  <button id="btn-clear" onclick="document.getElementById('log').innerHTML=''">Clear log</button>
</div>
<div id="log"></div>
<script>
const log=document.getElementById('log'),status=document.getElementById('status');
const bR=document.getElementById('btn-reg'),bU=document.getElementById('btn-unreg');
let es=null;
function setIdle(){bR.disabled=bU.disabled=false;status.textContent='Idle';status.style.color='#94a3b8'}
function cls(l){const s=l.toLowerCase();if(/error|failed|skip|warn/.test(s))return'err';if(/done|parsed|connected|complete/.test(s))return'ok';if(/^={3}|^-{3}/.test(l.trim()))return'head';return''}
function line(txt,c){const s=document.createElement('span');s.className=c||cls(txt);s.textContent=txt+'\n';log.appendChild(s);log.scrollTop=log.scrollHeight}
function run(server){
  const label=server==='official'?'Registered':'Unregistered';
  const col=server==='official'?'#2ecc71':'#3498db';
  bR.disabled=bU.disabled=true;
  status.textContent='Running \u2014 '+label+'\u2026';
  status.style.color=col;
  log.innerHTML='';
  line('='.repeat(56),'head');
  line('  Starting '+label+' run  ('+server+' server)','head');
  line('='.repeat(56),'head');
  if(es){es.close();es=null}
  es=new EventSource('/stream?server='+server);
  es.addEventListener('log',e=>line(e.data));
  es.addEventListener('done',e=>{
    const ok=e.data==='0';
    line(ok?'\n  \u2713 Run complete.':'\n  \u2717 Exited with code '+e.data+'.',ok?'ok':'err');
    es.close();es=null;setIdle();
  });
  es.onerror=()=>{line('  Connection lost.','err');if(es){es.close();es=null}setIdle()};
}
</script></body></html>"""


class Handler(http.server.BaseHTTPRequestHandler):
    def log_message(self, *a): pass

    def do_GET(self):
        if self.path == "/":
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(HTML)))
            self.end_headers()
            self.wfile.write(HTML)

        elif self.path.startswith("/stream"):
            global _running
            server = "official" if "server=official" in self.path else "unofficial"

            with _run_lock:
                if _running:
                    self.send_response(200)
                    self.send_header("Content-Type", "text/event-stream")
                    self.end_headers()
                    self.wfile.write(b"event: done\ndata: busy\n\n")
                    self.wfile.flush()
                    return
                _running = True

            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
            self.send_header("Cache-Control", "no-cache")
            self.end_headers()

            def send(event, data):
                self.wfile.write(f"event: {event}\ndata: {data}\n\n".encode())
                self.wfile.flush()

            try:
                proc = subprocess.Popen(
                    [PYTHON, SCRIPT, "--server", server],
                    stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                    text=True, bufsize=1, cwd=CWD,
                )
                for ln in proc.stdout:
                    send("log", ln.rstrip())
                proc.wait()
                send("done", str(proc.returncode))
            except Exception as e:
                send("log", f"GUI ERROR: {e}")
                send("done", "1")
            finally:
                _running = False
        else:
            self.send_error(404)


# ThreadingHTTPServer handles each request in its own thread --
# critical so /stream doesn't block the page from loading.
class ThreadedServer(http.server.ThreadingHTTPServer):
    pass


if __name__ == "__main__":
    srv = ThreadedServer(("127.0.0.1", PORT), Handler)
    threading.Timer(1.0, lambda: webbrowser.open(f"http://localhost:{PORT}")).start()
    print(f"PT-1 GUI running at http://localhost:{PORT}  |  Ctrl+C to stop")
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        print("\nStopped.")