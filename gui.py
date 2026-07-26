import http.server, threading, subprocess, sys, os, webbrowser, json

PORT   = 5050
PYTHON = sys.executable
SCRIPT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "orchestrator.py")
CWD    = os.path.dirname(os.path.abspath(__file__))

_lock    = threading.Lock()
_running = False
_log     = []
_done    = True

def _classify(line):
    s = line.lower()
    if any(k in s for k in ("error","failed","skip","warn")): return "err"
    if any(k in s for k in ("done","parsed","connected","complete")): return "ok"
    if line.strip().startswith("==="): return "head"
    return ""

def _run_orchestrator(server):
    global _running, _done
    try:
        proc = subprocess.Popen(
            [PYTHON, SCRIPT, "--server", server],
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
            text=True, bufsize=1, cwd=CWD,
        )
        for ln in proc.stdout:
            with _lock:
                _log.append({"text": ln.rstrip(), "cls": _classify(ln.rstrip())})
        proc.wait()
        rc = proc.returncode
        with _lock:
            _log.append({"text": ("Run complete." if rc==0 else "Exited with code "+str(rc)+"."),
                         "cls": ("ok" if rc==0 else "err")})
    except Exception as e:
        with _lock:
            _log.append({"text": "GUI ERROR: "+str(e), "cls": "err"})
    finally:
        with _lock:
            _running = False
            _done = True

def get_html():
    return """<!DOCTYPE html>
<html>
<head>
<meta charset="UTF-8">
<title>PT-1 Sales Order Automation</title>
<style>
*{box-sizing:border-box;margin:0;padding:0}
body{background:#1e1e2e;color:#d4d4d8;font-family:'Segoe UI',sans-serif;
     height:100vh;display:flex;flex-direction:column;padding:28px 32px 20px;gap:18px}
header{display:flex;align-items:center;justify-content:space-between}
h1{font-size:17px;font-weight:700;color:#fff}
#status{font-size:12px;color:#94a3b8}
.btn-row{display:flex;gap:12px;align-items:center}
button{padding:10px 24px;border:none;border-radius:6px;font-size:13px;font-weight:700;cursor:pointer;color:#fff}
button:disabled{opacity:.38;cursor:not-allowed}
#btn-reg{background:#2ecc71}
#btn-unreg{background:#3498db}
#btn-clear{margin-left:auto;background:transparent;color:#94a3b8;font-weight:400;
           font-size:12px;padding:6px 12px;border:1px solid #3a3a4e;border-radius:5px;cursor:pointer}
#log{flex:1;background:#2a2a3d;border-radius:8px;padding:14px 16px;overflow-y:auto;
     font-family:Consolas,monospace;font-size:12px;line-height:1.65;white-space:pre-wrap}
.ok{color:#2ecc71}.err{color:#e74c3c}.head{color:#fff;font-weight:bold}
</style>
</head>
<body>
<header><h1>PT-1 &nbsp;Sales Order Automation</h1><span id="status">Idle</span></header>
<div class="btn-row">
  <button id="btn-reg"   onclick="doRun('official')">&#9654; Run Registered</button>
  <button id="btn-unreg" onclick="doRun('unofficial')">&#9654; Run Unregistered</button>
  <button id="btn-clear" onclick="document.getElementById('log').innerHTML=''">Clear log</button>
</div>
<div id="log"></div>
<script>
var offset = 0;
var timer = null;

function getEl(id) { return document.getElementById(id); }

function appendLine(txt, cls) {
    var s = document.createElement('span');
    s.className = cls || '';
    s.textContent = txt;
    getEl('log').appendChild(s);
    getEl('log').appendChild(document.createElement('br'));
    getEl('log').scrollTop = getEl('log').scrollHeight;
}

function setIdle() {
    getEl('btn-reg').disabled = false;
    getEl('btn-unreg').disabled = false;
    getEl('status').textContent = 'Idle';
    getEl('status').style.color = '#94a3b8';
}

function poll() {
    var xhr = new XMLHttpRequest();
    xhr.open('GET', '/logs?offset=' + offset, true);
    xhr.onreadystatechange = function() {
        if (xhr.readyState === 4 && xhr.status === 200) {
            var data = JSON.parse(xhr.responseText);
            for (var i = 0; i < data.lines.length; i++) {
                appendLine(data.lines[i].text, data.lines[i].cls);
                offset++;
            }
            if (data.done) {
                clearInterval(timer);
                timer = null;
                setIdle();
            }
        }
    };
    xhr.send();
}

function doRun(server) {
    var label = (server === 'official') ? 'Registered' : 'Unregistered';
    var col   = (server === 'official') ? '#2ecc71' : '#3498db';
    getEl('btn-reg').disabled = true;
    getEl('btn-unreg').disabled = true;
    getEl('status').textContent = 'Running - ' + label;
    getEl('status').style.color = col;
    getEl('log').innerHTML = '';
    offset = 0;
    appendLine('========================================================', 'head');
    appendLine('  Starting ' + label + ' run  (' + server + ' server)', 'head');
    appendLine('========================================================', 'head');
    var xhr = new XMLHttpRequest();
    xhr.open('POST', '/start?server=' + server, true);
    xhr.onreadystatechange = function() {
        if (xhr.readyState === 4) {
            if (xhr.status === 200) {
                if (timer) { clearInterval(timer); }
                timer = setInterval(poll, 800);
            } else {
                appendLine('Failed to start.', 'err');
                setIdle();
            }
        }
    };
    xhr.send();
}
</script>
</body>
</html>"""

class Handler(http.server.BaseHTTPRequestHandler):
    def log_message(self, *a): pass

    def do_GET(self):
        if self.path == "/":
            body = get_html().encode('utf-8')
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
        elif self.path.startswith("/logs"):
            off = 0
            if "offset=" in self.path:
                try: off = int(self.path.split("offset=")[1])
                except: pass
            with _lock:
                lines = _log[off:]
                done  = _done
            body = json.dumps({"lines": lines, "done": done}).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-cache")
            self.end_headers()
            self.wfile.write(body)
        else:
            self.send_error(404)

    def do_POST(self):
        global _running, _done, _log
        if self.path.startswith("/start"):
            server = "official" if "server=official" in self.path else "unofficial"
            with _lock:
                if _running:
                    self.send_response(409)
                    self.end_headers()
                    self.wfile.write(b"busy")
                    return
                _running = True
                _done    = False
                _log     = []
            threading.Thread(target=_run_orchestrator, args=(server,), daemon=True).start()
            self.send_response(200)
            self.end_headers()
            self.wfile.write(b"ok")
        else:
            self.send_error(404)

class ThreadedServer(http.server.ThreadingHTTPServer):
    pass

if __name__ == "__main__":
    srv = ThreadedServer(("127.0.0.1", PORT), Handler)
    # browser opened by launcher
    print("PT-1 GUI running at http://localhost:" + str(PORT) + "  |  Ctrl+C to stop")
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        print("Stopped.")