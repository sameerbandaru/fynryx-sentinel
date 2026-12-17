// Token-gated CDP proxy for the isolated browser container.
//
// Chromium listens on 127.0.0.1 only. This server validates CDP_TOKEN (as a
// leading URL path segment, a Bearer header, or ?token=) before forwarding
// HTTP discovery requests and WebSocket upgrades. Returned debugger URLs are
// rewritten to keep the token prefix so clients never receive an unauthenticated
// endpoint. No Playwright npm dependency is required.

"use strict";

const { spawn } = require("node:child_process");
const fs = require("node:fs");
const http = require("node:http");
const net = require("node:net");
const os = require("node:os");
const path = require("node:path");

const TOKEN = process.env.CDP_TOKEN || "";
const PUBLIC_PORT = Number(process.env.CDP_PORT || 9222);
const DEBUG_PORT = Number(process.env.CDP_DEBUG_PORT || 9223);

if (!TOKEN) {
  console.error("CDP_TOKEN is required");
  process.exit(1);
}

function findChrome() {
  if (process.env.CHROME_PATH && fs.existsSync(process.env.CHROME_PATH)) {
    return process.env.CHROME_PATH;
  }
  const roots = ["/ms-playwright"];
  for (const root of roots) {
    try {
      for (const entry of fs.readdirSync(root).sort().reverse()) {
        if (!entry.startsWith("chromium-")) continue;
        for (const rel of [
          "chrome-linux/chrome",
          "chrome-linux64/chrome",
          "chrome-win64/chrome.exe",
          "chrome-win/chrome.exe",
        ]) {
          const candidate = path.join(root, entry, rel);
          if (fs.existsSync(candidate)) return candidate;
        }
      }
    } catch {
      // root not present
    }
  }
  for (const candidate of ["/usr/bin/chromium", "/usr/bin/chromium-browser", "/usr/bin/google-chrome"]) {
    if (fs.existsSync(candidate)) return candidate;
  }
  throw new Error("Chromium binary not found");
}

const userDataDir = fs.mkdtempSync(path.join(os.tmpdir(), "sentinel-chrome-"));
const chrome = spawn(
  findChrome(),
  [
    "--headless=new",
    "--no-sandbox",
    "--disable-dev-shm-usage",
    "--disable-gpu",
    "--disable-background-networking",
    "--remote-debugging-address=127.0.0.1",
    `--remote-debugging-port=${DEBUG_PORT}`,
    `--user-data-dir=${userDataDir}`,
    "about:blank",
  ],
  { stdio: ["ignore", "ignore", "inherit"] }
);
chrome.on("exit", (code) => {
  console.error(`chromium exited ${code}`);
  process.exit(1);
});

function authorized(rawUrl, headers) {
  const requestUrl = new URL(rawUrl, "http://localhost");
  const segments = requestUrl.pathname.split("/").filter(Boolean);
  if (segments[0] === TOKEN) return true;
  if (requestUrl.searchParams.get("token") === TOKEN) return true;
  const auth = headers.authorization || "";
  return auth === `Bearer ${TOKEN}`;
}

function stripToken(rawUrl) {
  const requestUrl = new URL(rawUrl, "http://localhost");
  const segments = requestUrl.pathname.split("/").filter(Boolean);
  if (segments[0] === TOKEN) segments.shift();
  requestUrl.searchParams.delete("token");
  return "/" + segments.join("/") + (requestUrl.search || "");
}

function rewriteBody(buffer, host) {
  const text = buffer.toString("utf8");
  const rewritten = text
    .replaceAll(`ws://127.0.0.1:${DEBUG_PORT}`, `ws://${host}/${TOKEN}`)
    .replaceAll(`ws://localhost:${DEBUG_PORT}`, `ws://${host}/${TOKEN}`);
  return Buffer.from(rewritten, "utf8");
}

const proxy = http.createServer((req, res) => {
  if (!authorized(req.url, req.headers)) {
    res.writeHead(401, { "content-type": "application/json" });
    res.end(JSON.stringify({ error: "unauthorized" }));
    return;
  }
  const upstream = http.request(
    {
      host: "127.0.0.1",
      port: DEBUG_PORT,
      method: req.method,
      path: stripToken(req.url),
      headers: { ...req.headers, host: `127.0.0.1:${DEBUG_PORT}` },
    },
    (upstreamRes) => {
      const chunks = [];
      upstreamRes.on("data", (chunk) => chunks.push(chunk));
      upstreamRes.on("end", () => {
        let body = Buffer.concat(chunks);
        const contentType = assertContentType(upstreamRes.headers["content-type"]);
        if (contentType.includes("json")) {
          body = rewriteBody(body, req.headers.host || `localhost:${PUBLIC_PORT}`);
        }
        const headers = { ...upstreamRes.headers };
        delete headers["content-encoding"];
        headers["content-length"] = String(body.length);
        res.writeHead(upstreamRes.statusCode || 502, headers);
        res.end(body);
      });
    }
  );
  upstream.on("error", () => {
    res.writeHead(502, { "content-type": "application/json" });
    res.end(JSON.stringify({ error: "upstream unavailable" }));
  });
  req.pipe(upstream);
});

function assertContentType(value) {
  return String(value || "").toLowerCase();
}

proxy.on("upgrade", (req, socket, head) => {
  if (!authorized(req.url, req.headers)) {
    socket.write("HTTP/1.1 401 Unauthorized\r\n\r\n");
    socket.destroy();
    return;
  }
  const upstream = net.connect(DEBUG_PORT, "127.0.0.1", () => {
    let request = `${req.method} ${stripToken(req.url)} HTTP/1.1\r\n`;
    for (let i = 0; i < req.rawHeaders.length; i += 2) {
      const name = req.rawHeaders[i];
      request += `${name}: ${req.rawHeaders[i + 1]}\r\n`;
    }
    request += "\r\n";
    upstream.write(request);
    if (head && head.length) upstream.write(head);
    upstream.pipe(socket);
    socket.pipe(upstream);
  });
  upstream.on("error", () => socket.destroy());
  socket.on("error", () => upstream.destroy());
});

async function waitForChromium() {
  const deadline = Date.now() + 20000;
  while (Date.now() < deadline) {
    const ok = await new Promise((resolve) => {
      const probe = http.get(
        { host: "127.0.0.1", port: DEBUG_PORT, path: "/json/version" },
        (response) => {
          response.resume();
          resolve(response.statusCode === 200);
        }
      );
      probe.on("error", () => resolve(false));
    });
    if (ok) return;
    await new Promise((resolve) => setTimeout(resolve, 250));
  }
  throw new Error("chromium CDP endpoint did not become ready");
}

waitForChromium()
  .then(() => {
    proxy.listen(PUBLIC_PORT, "0.0.0.0", () => {
      console.log(JSON.stringify({ event: "browser.cdp_ready", port: PUBLIC_PORT }));
    });
  })
  .catch((error) => {
    console.error(error.message);
    chrome.kill();
    process.exit(1);
  });

function shutdown() {
  chrome.kill("SIGTERM");
  proxy.close(() => process.exit(0));
}
process.on("SIGTERM", shutdown);
process.on("SIGINT", shutdown);
