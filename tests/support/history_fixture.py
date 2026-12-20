"""Synthetic Sign In / Back history fixture (Livraah-style defect model)."""

import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer


def _page(duplicate: bool) -> bytes:
    push_count = 2 if duplicate else 1
    return f"""<!doctype html>
<html><body>
<div id="app"></div>
<script>
function render() {{
  const path = location.pathname;
  if (path === '/login') {{
    document.getElementById('app').innerHTML =
      '<p id="screen">login</p><button data-testid="login-back" onclick="goBack()">Back</button>';
  }} else {{
    document.getElementById('app').innerHTML =
      '<a data-account-link href="/login" id="signin">Sign In</a>';
    document.getElementById('signin').addEventListener('click', (event) => {{
      event.preventDefault();
      for (let i = 0; i < {push_count}; i += 1) history.pushState({{}}, '', '/login');
      render();
    }});
  }}
}}
function goBack() {{
  history.back();
}}
window.addEventListener('popstate', render);
render();
</script>
</body></html>""".encode()


def serve_history_fixture(duplicate: bool = True):
    body = _page(duplicate)

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *args):
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    return server, f"http://127.0.0.1:{server.server_address[1]}"
