"""Anchor Browser cloud-session engine implementing the BrowserEngine protocol.

Anchor provides isolated cloud Chromium sessions over CDP. This engine creates
one Anchor session per browser context, connects Playwright to its CDP URL, and
always ends the session when the context closes (or if connection setup fails).
The local Playwright/CDP path remains the default and is unchanged.

Configuration:
  BROWSER_PROVIDER=anchor
  ANCHORBROWSER_API_KEY=...
  ANCHOR_API_BASE_URL=https://api.anchorbrowser.io   # optional
  ANCHOR_SESSION_CONFIG_JSON={}                      # optional, e.g. proxy/stealth

Never log the API key or the session CDP URL.
"""

from __future__ import annotations

import json
import os
import urllib.error
import urllib.parse
import urllib.request

from browser.engine import _acquire_playwright, _release_playwright
from browser.playwright_context import PlaywrightContext

DEFAULT_API_BASE_URL = "https://api.anchorbrowser.io"


class AnchorError(RuntimeError):
    def __init__(self, message: str, status: int | None = None):
        super().__init__(message)
        self.status = status


class AnchorSessionClient:
    """Minimal REST client for Anchor browser sessions."""

    def __init__(
        self,
        api_key: str | None = None,
        base_url: str | None = None,
        timeout: float | None = None,
        session_config: dict | None = None,
    ):
        key = (api_key if api_key is not None else os.environ.get("ANCHORBROWSER_API_KEY", "")).strip()
        if not key:
            raise AnchorError(
                "Anchor browser provider is selected but ANCHORBROWSER_API_KEY is not set"
            )
        base = (
            base_url
            if base_url is not None
            else os.environ.get("ANCHOR_API_BASE_URL", DEFAULT_API_BASE_URL)
        )
        base = str(base or "").strip().rstrip("/")
        if not base.startswith(("http://", "https://")):
            raise AnchorError("ANCHOR_API_BASE_URL must start with http:// or https://")
        self._api_key = key
        self._base_url = base
        self._timeout = float(
            timeout if timeout is not None else os.environ.get("ANCHOR_TIMEOUT_SECONDS", "30")
        )
        if session_config is None:
            raw = os.environ.get("ANCHOR_SESSION_CONFIG_JSON", "").strip() or "{}"
            try:
                session_config = json.loads(raw)
            except json.JSONDecodeError as exc:
                raise AnchorError("ANCHOR_SESSION_CONFIG_JSON must be valid JSON") from exc
        if not isinstance(session_config, dict):
            raise AnchorError("ANCHOR_SESSION_CONFIG_JSON must be a JSON object")
        self._session_config = dict(session_config)

    def _request(self, method: str, path: str, payload: dict | None = None):
        data = json.dumps(payload).encode("utf-8") if payload is not None else None
        request = urllib.request.Request(
            f"{self._base_url}{path}",
            data=data,
            method=method,
            headers={
                "anchor-api-key": self._api_key,
                "Accept": "application/json",
                "Content-Type": "application/json",
            },
        )
        try:
            with urllib.request.urlopen(request, timeout=self._timeout) as response:
                raw = response.read()
                if not raw:
                    return None
                return json.loads(raw.decode("utf-8"))
        except urllib.error.HTTPError as exc:
            detail = ""
            try:
                detail = exc.read().decode("utf-8", errors="replace")[:300]
            except Exception:
                pass
            raise AnchorError(
                f"Anchor API request failed ({exc.code})"
                + (f": {detail}" if detail else ""),
                status=exc.code,
            ) from exc
        except urllib.error.URLError as exc:
            raise AnchorError(f"Anchor API request failed: {exc.reason}") from exc
        except TimeoutError as exc:
            raise AnchorError("Anchor API request timed out") from exc

    def create_session(self) -> dict:
        data = self._request("POST", "/v1/sessions", self._session_config)
        if not isinstance(data, dict):
            raise AnchorError("Anchor API returned an invalid session response")
        body = data.get("data") if isinstance(data.get("data"), dict) else data
        session_id = body.get("id") or body.get("session_id")
        cdp_url = body.get("cdp_url") or body.get("cdpUrl")
        if not session_id or not cdp_url:
            raise AnchorError("Anchor session response is missing id or cdp_url")
        return {"id": str(session_id), "cdp_url": str(cdp_url)}

    def end_session(self, session_id: str) -> None:
        quoted = urllib.parse.quote(str(session_id), safe="")
        try:
            self._request("DELETE", f"/v1/sessions/{quoted}")
        except AnchorError as exc:
            # Ending an already-expired session is harmless; other failures are
            # still reported to the caller unless it is best-effort cleanup.
            if exc.status != 404:
                raise


class _AnchorContext:
    """Wraps PlaywrightContext and ends the Anchor session on close."""

    def __init__(self, inner, *, close_browser, end_session, on_closed=None):
        self._inner = inner
        self._close_browser = close_browser
        self._end_session = end_session
        self._on_closed = on_closed
        self._closed = False

    def observe(self):
        return self._inner.observe()

    def act(self, action):
        return self._inner.act(action)

    def reset_state(self, seed):
        return self._inner.reset_state(seed)

    def screenshot(self, mask_refs=None):
        return self._inner.screenshot(mask_refs)

    def close(self) -> None:
        if self._closed:
            return
        self._closed = True
        try:
            try:
                self._inner.close()
            except Exception:
                pass
        finally:
            try:
                self._close_browser()
            except Exception:
                pass
            try:
                self._end_session()
            except Exception:
                # Best-effort cleanup: do not mask the original failure.
                pass
            if self._on_closed is not None:
                try:
                    self._on_closed(self)
                except Exception:
                    pass


class AnchorBrowserEngine:
    """One isolated Anchor cloud browser session per open_context()."""

    def __init__(
        self,
        *,
        api_key: str | None = None,
        base_url: str | None = None,
        session_config: dict | None = None,
        limits: dict | None = None,
        verifier_token: str | None = None,
        reset_url: str | None = None,
        client: AnchorSessionClient | None = None,
        connector=None,
    ):
        self._client = client or AnchorSessionClient(
            api_key=api_key, base_url=base_url, session_config=session_config
        )
        self._limits = limits or {}
        self._verifier_token = verifier_token or os.environ.get("VERIFIER_TOKEN")
        self._reset_url = reset_url or os.environ.get("DEMO_RESET_URL")
        self._connector = connector
        self._open_contexts: list[_AnchorContext] = []

    def _open_page(self, cdp_url: str, policy):
        if self._connector is not None:
            return self._connector(cdp_url, policy)
        playwright = _acquire_playwright()
        try:
            browser = playwright.chromium.connect_over_cdp(cdp_url)
            context = browser.contexts[0] if browser.contexts else browser.new_context()
            page = context.pages[0] if context.pages else context.new_page()
        except Exception:
            _release_playwright()
            raise

        def close_browser():
            try:
                browser.close()
            finally:
                _release_playwright()

        return page, close_browser

    @staticmethod
    def _viewport(policy):
        budget = getattr(policy, "budget", None) or {}
        viewport = budget.get("viewport") if isinstance(budget, dict) else None
        if not isinstance(viewport, dict):
            return None
        return {
            "width": int(viewport.get("width", 1280)),
            "height": int(viewport.get("height", 720)),
        }

    def open_context(self, policy):
        session = self._client.create_session()
        session_id = session["id"]
        try:
            page, close_browser = self._open_page(session["cdp_url"], policy)
            viewport = self._viewport(policy)
            if viewport:
                try:
                    page.set_viewport_size(viewport)
                except Exception:
                    pass
            page.set_default_timeout(self._limits.get("action_timeout_ms", 5000))
            inner = PlaywrightContext(
                page,
                policy,
                self._limits,
                verifier_token=self._verifier_token,
                reset_url=self._reset_url,
            )
            context = _AnchorContext(
                inner,
                close_browser=close_browser,
                end_session=lambda: self._client.end_session(session_id),
                on_closed=self._forget_context,
            )
            self._open_contexts.append(context)
            return context
        except Exception:
            try:
                self._client.end_session(session_id)
            except Exception:
                pass
            raise

    def _forget_context(self, context) -> None:
        try:
            self._open_contexts.remove(context)
        except ValueError:
            pass

    def close(self) -> None:
        # End any sessions whose contexts were not explicitly closed.
        for context in list(self._open_contexts):
            context.close()
