"""Production PlaywrightEngine implementing the frozen BrowserEngine protocol.

Connects to an authenticated CDP endpoint when BROWSER_CDP_URL is configured
(the isolated browser container). Otherwise launches a local Chromium.
There is deliberately no fallback to FakeBrowserEngine: misconfiguration fails fast.
"""

import os
import threading

from browser.playwright_context import PlaywrightContext

# The sync API supports exactly one Playwright dispatcher per thread, so all
# engines in a process (agent, verifier) share one instance, ref-counted.
_playwright_lock = threading.Lock()
_shared_playwright = None
_shared_refs = 0


def _acquire_playwright():
    global _shared_playwright, _shared_refs
    with _playwright_lock:
        if _shared_playwright is None:
            from playwright.sync_api import sync_playwright

            _shared_playwright = sync_playwright().start()
        _shared_refs += 1
        return _shared_playwright


def _release_playwright():
    global _shared_playwright, _shared_refs
    with _playwright_lock:
        _shared_refs -= 1
        if _shared_refs <= 0:
            if _shared_playwright is not None:
                try:
                    _shared_playwright.stop()
                except Exception:
                    pass
            _shared_playwright = None


class PlaywrightEngine:
    def __init__(
        self,
        cdp_url: str | None = None,
        limits: dict | None = None,
        verifier_token: str | None = None,
        reset_url: str | None = None,
    ):
        self._cdp_url = cdp_url or os.environ.get("BROWSER_CDP_URL")
        self._cdp_token = os.environ.get("CDP_TOKEN")
        self._limits = limits or {}
        self._verifier_token = verifier_token or os.environ.get("VERIFIER_TOKEN")
        self._reset_url = reset_url or os.environ.get("DEMO_RESET_URL")
        self._playwright = None
        self._browser = None

    def _ensure_browser(self):
        if self._browser is not None:
            return self._browser
        self._playwright = _acquire_playwright()
        chromium = self._playwright.chromium
        if self._cdp_url:
            endpoint = self._cdp_url.rstrip("/")
            if self._cdp_token and f"/{self._cdp_token}" not in endpoint:
                endpoint = f"{endpoint}/{self._cdp_token}"
            self._browser = chromium.connect_over_cdp(endpoint)
        else:
            self._browser = chromium.launch(headless=True)
        return self._browser

    def open_context(self, policy):
        browser = self._ensure_browser()
        budget = getattr(policy, "budget", None) or {}
        viewport = budget.get("viewport") if isinstance(budget, dict) else None
        if not isinstance(viewport, dict):
            viewport = None
        else:
            viewport = {
                "width": int(viewport.get("width", 1280)),
                "height": int(viewport.get("height", 720)),
            }
        context = browser.new_context(viewport=viewport)
        page = context.new_page()
        page.set_default_timeout(self._limits.get("action_timeout_ms", 5000))
        return PlaywrightContext(
            page,
            policy,
            self._limits,
            verifier_token=self._verifier_token,
            reset_url=self._reset_url,
        )

    def close(self) -> None:
        try:
            if self._browser is not None:
                self._browser.close()
        finally:
            self._browser = None
            if self._playwright is not None:
                self._playwright = None
                _release_playwright()


def build_browser_engine():
    """Select the configured browser provider without changing local defaults."""
    provider = (os.environ.get("BROWSER_PROVIDER") or "local").strip().lower()
    if provider in {"local", "playwright"}:
        return PlaywrightEngine()
    if provider == "anchor":
        from browser.anchor_engine import AnchorBrowserEngine

        return AnchorBrowserEngine()
    raise ValueError(
        f"unsupported BROWSER_PROVIDER {provider!r}; expected 'local' or 'anchor'"
    )
