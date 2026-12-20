"""Isolated partial-fix fixture for business-rule verification tests.

This is test support only. It does not modify the canonical demo-booking clean
or defective modes or the 15-defect catalog.
"""

import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer


def _page(fare: int, failing_quantity: int | None) -> bytes:
    failing = "null" if failing_quantity is None else str(int(failing_quantity))
    html = f"""<!doctype html>
<html><body>
<h1>Checkout</h1>
<label>Seats
  <select aria-label="Seats" id="seats" onchange="update()">
    <option value="1">1</option>
    <option value="2">2</option>
    <option value="3">3</option>
    <option value="4">4</option>
  </select>
</label>
<p id="total" data-testid="total">{fare}.00</p>
<script>
const FARE = {fare};
const FAILING_QUANTITY = {failing};
function update() {{
  const q = Number(document.getElementById('seats').value);
  const total = (FAILING_QUANTITY !== null && q === FAILING_QUANTITY) ? FARE : FARE * q;
  document.getElementById('total').textContent = total.toFixed(2);
}}
</script>
</body></html>"""
    return html.encode("utf-8")


def serve_fixture(fare: int = 120, failing_quantity: int | None = 4):
    body = _page(fare, failing_quantity)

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
