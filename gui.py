"""
gui.py - PT-1 Sales Order Automation GUI
Runs orchestrator in a thread (not subprocess) so _pause() can block on
threading.Event signals from the HTTP endpoints.

Endpoints:
  GET  /          -> HTML UI
  GET  /logs      -> poll for log lines
  POST /start     -> start a run (server=official|unofficial)
  POST /proceed   -> unblock current _pause() (Next button)
  POST /pause     -> toggle pause (pauses before next item)
  POST /resume    -> resume from pause
"""

import http.server, threading, sys, os, webbrowser, json, time, ctypes

PORT = 5050
BASE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE)

# ── Shared state ──────────────────────────────────────────────────────────────
_lock           = threading.Lock()
_running        = False
_log            = []
_done           = True
_waiting        = False   # True = orchestrator blocked at a _pause()
_pause_msg      = ""      # message shown on Next button
_proceed_event  = threading.Event()
_paused         = False   # True = user hit Pause, orchestrator will wait before next item
_pause_event    = threading.Event()
_pause_event.set()        # not paused by default
_stop_event     = threading.Event()  # set = stop requested
_run_thread_ref = None                # reference to running thread for force-kill

def _reset_runtime_state_locked(clear_log=False):
    global _running, _done, _waiting, _pause_msg, _paused, _run_thread_ref
    _running = False
    _done = True
    _waiting = False
    _pause_msg = ""
    _paused = False
    _run_thread_ref = None
    if clear_log:
        _log.clear()

def _reset_runtime_state(clear_log=False):
    with _lock:
        _reset_runtime_state_locked(clear_log=clear_log)
    _proceed_event.set()
    _pause_event.set()

def _append(text, cls=""):
    with _lock:
        _log.append({"text": text, "cls": cls})

def _classify(line):
    s = line.lower()
    if any(k in s for k in ("error","failed","skip")): return "err"
    if "warn" in s: return "info"
    if any(k in s for k in ("done","parsed","connected","complete","saved")): return "ok"
    if line.strip().startswith("==="): return "head"
    return ""

# ── Pause / proceed hooks (called by orchestrator running in this process) ─────

def gui_pause(msg):
    """Called instead of input() — blocks until user clicks Next in GUI."""
    global _waiting, _pause_msg
    with _lock:
        _waiting   = True
        _pause_msg = msg
    _proceed_event.clear()
    _append(">>> " + msg + "  [click Next to continue]", "info")
    _proceed_event.wait()          # block until /proceed is hit
    with _lock:
        _waiting   = False
        _pause_msg = ""
    # Re-focus ERP window so next clicks land on the right window
    try:
        import window_control as wc
        # win is not directly accessible here; orchestrator will call focus via start_new_order
        pass
    except Exception:
        pass

def gui_check_pause():
    """Called before each item — blocks if user has hit Pause."""
    _pause_event.wait()            # blocks while paused


# ── Monkey-patch orchestrator's _pause before import ─────────────────────────
import importlib, types

def _load_orchestrator():
    import orchestrator as orc
    # Replace _pause with gui_pause
    orc._pause = gui_pause
    return orc

# ── Run thread ────────────────────────────────────────────────────────────────

class _LogWriter:
    """File-like object that captures print() output into _log."""
    def write(self, text):
        if text.strip():
            _append(text.rstrip(), _classify(text.rstrip()))
    def flush(self): pass

def _run_thread(server):
    global _running, _done, _log, _paused, _run_thread_ref
    import io, contextlib

    # Reset pause state
    _pause_event.set()
    _proceed_event.set()
    _stop_event.clear()
    with _lock:
        _paused = False

    writer = _LogWriter()
    try:
        import importlib, sys

        # Reload all project modules so previous run state is fully cleared
        for mod_name in ['window_control', 'field_filler', 'grid_filler',
                         'item_picker', 'ingest', 'orchestrator']:
            mod_path = 'erp_driver.' + mod_name if mod_name in ['window_control','field_filler','grid_filler','item_picker'] else mod_name
            # try both import paths
            for name in [mod_name, 'erp_driver.' + mod_name]:
                if name in sys.modules:
                    try: importlib.reload(sys.modules[name])
                    except Exception: pass

        import orchestrator as orc
        importlib.reload(orc)
        orc._pause = gui_pause
        orc._check_pause = gui_check_pause

        # Wrap orc.run to redirect stdout
        old_stdout = sys.stdout
        sys.stdout = writer
        try:
            orc.run(server)
        finally:
            sys.stdout = old_stdout
    except SystemExit:
        pass
    except Exception as e:
        _append("THREAD ERROR: " + str(e), "err")
    finally:
        _reset_runtime_state()


# ── HTML ──────────────────────────────────────────────────────────────────────

def get_html():
    return """<!DOCTYPE html>
<html>
<head>
<meta charset="UTF-8">
<title>PT-1 Sales Order Automation</title>
<style>
*{box-sizing:border-box;margin:0;padding:0}
body{background:#1e1e2e;color:#d4d4d8;font-family:'Segoe UI',sans-serif;
     height:100vh;display:flex;flex-direction:column;padding:24px 32px 16px;gap:14px}
header{display:flex;align-items:center;justify-content:space-between}
h1{font-size:16px;font-weight:700;color:#fff}
#status{font-size:12px;color:#94a3b8}
.row{display:flex;gap:10px;align-items:center;flex-wrap:wrap}
button{padding:9px 20px;border:none;border-radius:6px;font-size:12px;font-weight:700;cursor:pointer;color:#fff}
button:disabled{opacity:.35;cursor:not-allowed}
#btn-reg{background:#2ecc71}
#btn-unreg{background:#3498db}
#btn-next{background:#f39c12;display:none}
#btn-pause{background:#8e44ad}
#btn-clear{margin-left:auto;background:transparent;color:#94a3b8;font-weight:400;
           font-size:11px;padding:5px 10px;border:1px solid #3a3a4e;border-radius:5px;cursor:pointer}
#log{flex:1;background:#2a2a3d;border-radius:8px;padding:12px 16px;overflow-y:auto;
     font-family:Consolas,monospace;font-size:11.5px;line-height:1.65;white-space:pre-wrap}
.ok{color:#2ecc71}.err{color:#e74c3c}.head{color:#fff;font-weight:bold}.info{color:#f39c12}
</style>
</head>
<body>
<header><h1>PT-1 &nbsp;Sales Order Automation</h1><span id="status">Idle</span></header>
<div class="row">
  <button id="btn-reg"   onclick="doRun('official')">&#9654; Run Registered</button>
  <button id="btn-unreg" onclick="doRun('unofficial')">&#9654; Run Unregistered</button>
  <button id="btn-next"  onclick="doNext()">Next / Discard</button>
  <button id="btn-pause" onclick="doPause()" disabled>⏸ Pause</button>
  <button id="btn-clear" onclick="document.getElementById('log').innerHTML=''">Clear log</button>
</div>
<div id="log"></div>
<script>
var offset=0, timer=null, waiting=false, paused=false;

function el(id){return document.getElementById(id);}
function appendLine(txt,cls){
    var s=document.createElement('span');
    s.className=cls||'';
    s.textContent=txt;
    el('log').appendChild(s);
    el('log').appendChild(document.createElement('br'));
    el('log').scrollTop=el('log').scrollHeight;
}
function setIdle(){
    el('btn-reg').disabled=el('btn-unreg').disabled=false;
    el('btn-pause').disabled=true;
    el('btn-next').style.display='none';
    el('status').textContent='Idle';el('status').style.color='#94a3b8';
    waiting=false;paused=false;
    el('btn-pause').textContent='⏸ Pause';
}
function post(url,cb){
    var xhr=new XMLHttpRequest();
    xhr.open('POST',url,true);
    xhr.onreadystatechange=function(){if(xhr.readyState===4&&cb)cb(xhr.status);};
    xhr.send();
}
function poll(){
    var xhr=new XMLHttpRequest();
    xhr.open('GET','/logs?offset='+offset,true);
    xhr.onerror=function(){
        if(timer){clearInterval(timer);timer=null;}
        appendLine('Lost connection to the GUI backend. Restart the server, then click Run again.','err');
        setIdle();
    };
    xhr.onreadystatechange=function(){
        if(xhr.readyState===4&&xhr.status===200){
            var data=JSON.parse(xhr.responseText);
            for(var i=0;i<data.lines.length;i++){
                appendLine(data.lines[i].text,data.lines[i].cls);
                offset++;
            }
            // Show/hide Next button
            if(data.waiting&&!waiting){
                el('btn-next').style.display='inline-block';
                waiting=true;
            } else if(!data.waiting&&waiting){
                el('btn-next').style.display='none';
                waiting=false;
            }
            if(data.done){clearInterval(timer);timer=null;setIdle();}
        } else if(xhr.readyState===4&&xhr.status!==200){
            if(timer){clearInterval(timer);timer=null;}
            appendLine('Lost connection to the GUI backend. Restart the server, then click Run again.','err');
            setIdle();
        }
    };
    xhr.send();
}
function doRun(server){
    var label=(server==='official')?'Registered':'Unregistered';
    var col=(server==='official')?'#2ecc71':'#3498db';
    el('btn-reg').disabled=el('btn-unreg').disabled=true;
    el('btn-pause').disabled=false;
    el('status').textContent='Running - '+label;el('status').style.color=col;
    el('log').innerHTML='';offset=0;waiting=false;paused=false;
    appendLine('========================================================','head');
    appendLine('  Starting '+label+' run  ('+server+' server)','head');
    appendLine('========================================================','head');
    post('/start?server='+server,function(s){
        if(s===200){if(timer)clearInterval(timer);timer=setInterval(poll,800);}
        else{appendLine('Failed to start.','err');setIdle();}
    });
}
function doNext(){
    el('btn-next').style.display='none';
    waiting=false;
    post('/proceed');
}
function doPause(){
    if(!paused){
        paused=true;
        el('btn-pause').textContent='▶ Resume';
        post('/pause');
    } else {
        paused=false;
        el('btn-pause').textContent='⏸ Pause';
        post('/resume');
    }
}
</script>
<script>
window.addEventListener('beforeunload', function() {
    navigator.sendBeacon('/shutdown');
});
</script>
</body>
</html>"""


# ── HTTP Handler ──────────────────────────────────────────────────────────────

class Handler(http.server.BaseHTTPRequestHandler):
    def log_message(self, *a): pass

    def do_GET(self):
        if self.path == "/":
            body = get_html().encode('utf-8')
            self._send(200, "text/html; charset=utf-8", body)
        elif self.path.startswith("/logs"):
            off = 0
            try: off = int(self.path.split("offset=")[1])
            except: pass
            with _lock:
                lines   = _log[off:]
                done    = _done
                waiting = _waiting
                pmsg    = _pause_msg
            self._send(200, "application/json",
                       json.dumps({"lines": lines, "done": done,
                                   "waiting": waiting, "pause_msg": pmsg}).encode())
        else:
            self.send_error(404)

    def do_POST(self):
        global _running, _done, _log, _paused, _run_thread_ref

        if self.path.startswith("/start"):
            server = "official" if "server=official" in self.path else "unofficial"
            with _lock:
                if _running and (_run_thread_ref is None or not _run_thread_ref.is_alive()):
                    _reset_runtime_state_locked()
                if _running:
                    self._send(409, "text/plain", b"busy"); return
                _running = True
                _done    = False
                _log     = []
            t = threading.Thread(target=_run_thread, args=(server,), daemon=True)
            _run_thread_ref = t
            t.start()
            self._send(200, "text/plain", b"ok")

        elif self.path == "/proceed":
            _proceed_event.set()
            self._send(200, "text/plain", b"ok")

        elif self.path == "/pause":
            with _lock:
                _paused = True
            _pause_event.clear()
            _append("Paused. Click Resume to continue.", "info")
            self._send(200, "text/plain", b"ok")

        elif self.path == "/resume":
            with _lock:
                _paused = False
            _pause_event.set()
            _append("Resumed.", "ok")
            self._send(200, "text/plain", b"ok")

        else:
            self.send_error(404)

    def _send(self, code, ctype, body):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-cache")
        self.end_headers()
        self.wfile.write(body)


class ThreadedServer(http.server.ThreadingHTTPServer):
    pass


if __name__ == "__main__":
    srv = ThreadedServer(("127.0.0.1", PORT), Handler)
    print("PT-1 GUI running at http://localhost:" + str(PORT) + "  |  Ctrl+C to stop")
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        print("Stopped.")