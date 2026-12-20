"""Synthetic mobile/accessibility/failure-recovery fixture."""

import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

MOBILE = b"""<!doctype html>
<html><head><meta name="viewport" content="width=device-width, initial-scale=1"></head>
<body style="margin:0;padding:16px">
<button id="covered">Covered Action</button>
<button id="tiny" style="height:20px;padding:0">Tiny</button>
<button id="keyboard" autofocus onclick="document.getElementById('status').textContent='activated'">Keyboard</button>
<button id="clipped" style="position:absolute;left:200vw;top:20px">Clipped</button>
<p id="status">idle</p>
<div id="overlay" style="position:fixed;left:0;top:0;width:100vw;height:100vh;background:rgba(0,0,0,0.2)"></div>
</body></html>"""

RECOVERY = b"""<!doctype html>
<html><body>
<p id="content">existing data</p>
<p id="error"></p>
<button id="refresh" onclick="refresh()">Refresh</button>
<script>
async function refresh() {
  try {
    const response = await fetch('/api/data');
    if (!response.ok) throw new Error('HTTP ' + response.status);
    document.getElementById('content').textContent = await response.text();
    document.getElementById('error').textContent = '';
  } catch (error) {
    document.getElementById('error').textContent = 'refresh failed';
  }
}
</script>
</body></html>"""


def serve_mobile_fixture():
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            if self.path.startswith("/api/data"):
                self.send_response(500)
                self.end_headers()
                return
            body = RECOVERY if self.path.startswith("/recovery") else MOBILE
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *args):
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    return server, f"http://localhost:{server.server_address[1]}"
