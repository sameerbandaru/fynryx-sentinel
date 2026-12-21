"""Production Playwright-backed browser context.

Implements the frozen BrowserContext protocol against a real Chromium page.
Network policy is enforced twice: Playwright route interception and the SSRF
validator. Neither layer may silently fall back to a fake.
"""

from urllib.parse import urljoin, urlsplit

from security.ssrf import ForbiddenURL, validate_url

from browser.interface import ActionResult, PageState
from browser.locators import LocatorError, resolve_locator

MAX_EVENTS = 20
ACTION_TIMEOUT_MS = 5000

_COLLECT_JS = """() => {
  const out = {};
  document.querySelectorAll('[data-testid]').forEach((el) => {
    out[el.getAttribute('data-testid')] = el.innerText || el.value || '';
  });
  document.querySelectorAll('[id]').forEach((el) => {
    const tag = (el.tagName || '').toLowerCase();
    if (['script', 'style', 'link', 'meta', 'noscript'].includes(tag)) return;
    if (!(el.id in out)) out[el.id] = el.innerText || el.value || '';
  });
  out.title = document.title;
  out._text = ((document.body && document.body.innerText) || '').slice(0, 1200);
  return out;
}"""

_CONTROLS_JS = """() => {
  const out = [];
  document.querySelectorAll('button, a[href], input, select, textarea, [role="button"]').forEach((el) => {
    const rect = el.getBoundingClientRect();
    if (rect.width <= 0 || rect.height <= 0) return;
    const style = getComputedStyle(el);
    if (style.visibility === 'hidden' || style.display === 'none') return;
    const cx = rect.left + rect.width / 2;
    const cy = rect.top + rect.height / 2;
    const top = document.elementFromPoint(cx, cy);
    const hit = !top || el === top || el.contains(top) || top.contains(el);
    let covering = null;
    if (!hit && top) covering = top.id || top.getAttribute('data-testid') || top.tagName.toLowerCase();
    out.push({
      label: String(el.getAttribute('aria-label') || el.getAttribute('data-testid') || el.innerText || el.value || '').trim().slice(0, 80),
      tag: el.tagName.toLowerCase(),
      width: Math.round(rect.width),
      height: Math.round(rect.height),
      clipped: rect.left < 0 || rect.top < 0 || rect.right > window.innerWidth || rect.bottom > window.innerHeight,
      hit_ok: hit,
      covered_by: covering,
      small_tap: rect.height < 44 || rect.width < 44,
    });
  });
  return out;
}"""

_ARIA_JS = """() => {
  const parts = [];
  const walk = (el, depth) => {
    const tag = (el.tagName || '').toLowerCase();
    const roleAttr = el.getAttribute && el.getAttribute('role');
    const interactive = roleAttr ||
      ['button', 'a', 'input', 'select', 'textarea'].includes(tag);
    if (interactive) {
      let role = roleAttr;
      if (!role) {
        if (tag === 'select') role = 'combobox';
        else if (tag === 'input') {
          const type = (el.type || 'text').toLowerCase();
          role = ['checkbox', 'radio', 'button', 'submit'].includes(type) ? type : 'textbox';
        } else if (tag === 'textarea') role = 'textbox';
        else role = tag;
      }
      const label = (el.getAttribute && (el.getAttribute('aria-label') ||
        el.getAttribute('placeholder') || el.getAttribute('name'))) ||
        el.innerText || '';
      let extra = '';
      if (tag === 'select') {
        const options = [...(el.options || [])].map((o) => o.value).join('|');
        extra = ` value=${el.value} options=[${options}]`;
      } else if (tag === 'input' || tag === 'textarea') {
        const type = (el.type || 'text').toLowerCase();
        if (type !== 'password') {
          extra = ` value=${String(el.value || '').slice(0, 60)}`;
        }
      }
      parts.push(' '.repeat(depth) + role + ': ' +
        String(label).trim().split('\\n')[0].slice(0, 80) + extra);
    }
    for (const child of el.children || []) walk(child, depth + 1);
  };
  walk(document.body, 0);
  return parts.join('\\n');
}"""


class ExecutionLimit(RuntimeError):
    pass


class PlaywrightContext:
    def __init__(self, page, policy, limits, verifier_token=None, reset_url=None):
        self._page = page
        self._policy = policy
        self._limits = limits
        self._verifier_token = verifier_token
        self._reset_url = reset_url
        self._actions = 0
        self._console: list[str] = []
        self._network: list[dict] = []
        self._install_capture()
        self._install_network_policy()

    # -- instrumentation ---------------------------------------------------
    def _install_capture(self):
        def on_console(message):
            self._console.append(f"{message.type}: {message.text}")
            del self._console[:-MAX_EVENTS]

        def on_response(response):
            if response.status >= 400:
                self._network.append(
                    {"url": response.url, "status": response.status}
                )
                del self._network[:-MAX_EVENTS]

        self._page.on("console", on_console)
        self._page.on("response", on_response)

    def _install_network_policy(self):
        def handler(route):
            url = route.request.url
            try:
                validate_url(url, self._policy)
            except ForbiddenURL:
                route.abort()
                return
            route.continue_()

        self._page.route("**/*", handler)

    # -- protocol ------------------------------------------------------------
    def observe(self) -> PageState:
        try:
            dom = self._page.evaluate(_COLLECT_JS) or {}
        except Exception:
            dom = {}
        try:
            dom["_aria"] = self._page.evaluate(_ARIA_JS) or ""
        except Exception:
            dom["_aria"] = ""
        try:
            dom["_controls"] = self._page.evaluate(_CONTROLS_JS) or []
        except Exception:
            dom["_controls"] = []
        return PageState(
            url=self._page.url,
            dom=dom,
            console=list(self._console),
            network=list(self._network),
        )

    def act(self, action) -> ActionResult:
        self._actions += 1
        if self._actions > self._limits.get("max_actions", 100):
            raise ExecutionLimit("max browser actions exceeded")
        try:
            resolved_locator = self._dispatch(action)
            self._settle_after(action)
            return ActionResult(
                ok=True,
                action=action.model_dump(),
                state_hash=self.observe().state_hash(),
                resolved_locator=resolved_locator,
            )
        except ForbiddenURL as exc:
            return ActionResult(
                ok=False,
                action=action.model_dump(),
                state_hash=self.observe().state_hash(),
                error=f"forbidden: {exc}",
            )
        except Exception as exc:  # locator/timeout/navigation failures are observations
            return ActionResult(
                ok=False,
                action=action.model_dump(),
                state_hash=self.observe().state_hash(),
                error=f"{type(exc).__name__}: {exc}",
            )

    def _settle_after(self, action) -> None:
        params = action.params or {}
        if action.tool in {"navigate", "click", "press_key", "back"} or (
            action.tool == "type" and params.get("submit")
        ):
            try:
                self._page.wait_for_load_state("domcontentloaded", timeout=ACTION_TIMEOUT_MS)
            except Exception:
                pass
            try:
                self._page.wait_for_timeout(500 if action.tool == "navigate" else 250)
            except Exception:
                pass

    def reset_state(self, seed: int) -> bool:
        if self._reset_url and self._verifier_token:
            response = self._page.request.post(
                self._reset_url,
                headers={"x-verifier-token": self._verifier_token},
                data={"seed": seed},
            )
            ok = getattr(response, "ok", True)
            if not ok:
                status = getattr(response, "status", "unknown")
                raise RuntimeError(f"state reset failed: HTTP {status}")
        self._page.context.clear_cookies()
        try:
            self._page.evaluate("() => { localStorage.clear(); sessionStorage.clear(); }")
        except Exception:
            pass
        if self._page.url and self._page.url != "about:blank":
            self._page.reload(wait_until="domcontentloaded")
        return True

    def close(self) -> None:
        try:
            self._page.context.close()
        except Exception:
            pass

    def screenshot(self, mask_refs=None) -> bytes:
        masks = []
        passwords = self._page.locator('input[type="password"]')
        if passwords.count():
            masks.append(passwords)
        return self._page.screenshot(mask=masks, timeout=ACTION_TIMEOUT_MS)

    # -- tool dispatch ---------------------------------------------------------
    def _dispatch(self, action):
        params = action.params or {}
        tool = action.tool
        if tool == "navigate":
            url = params.get("url", "")
            if not urlsplit(url).scheme:
                url = urljoin(self._page.url or "http://localhost/", url)
            validate_url(url, self._policy)
            self._page.goto(url, wait_until="domcontentloaded", timeout=ACTION_TIMEOUT_MS)
            return None
        if tool == "snapshot":
            self._page.wait_for_load_state("domcontentloaded", timeout=ACTION_TIMEOUT_MS)
            return None
        if tool == "back":
            self._page.go_back(wait_until="domcontentloaded", timeout=ACTION_TIMEOUT_MS)
            return None
        if tool == "press_key":
            self._page.keyboard.press(str(params.get("key", "Enter")))
            return None
        if tool in {"click", "type", "select_option", "extract"}:
            return self._act_on_ref(action)
        if tool == "scroll":
            direction = params.get("direction", "down")
            amount = int(params.get("amount", 300))
            delta = amount if direction == "down" else -amount
            self._page.mouse.wheel(0, delta)
            return None
        if tool == "wait_for":
            timeout = int(params.get("timeout_ms", ACTION_TIMEOUT_MS))
            self._page.wait_for_timeout(min(timeout, ACTION_TIMEOUT_MS))
            return None
        if tool == "assert":
            # Assertions are evaluated by the verifier; the engine only records state.
            self.observe()
            return None
        if tool == "screenshot":
            self.screenshot(params.get("mask_refs"))
            return None
        if tool == "finish":
            return None
        raise ValueError(f"unknown tool {tool}")

    def _resolve_ref(self, ref, tool="click"):
        # Refs produced by the agent are names from the latest snapshot.
        preferred = {
            "select_option": ["combobox", "button", "link", "textbox"],
            "type": ["textbox", "combobox", "button", "link"],
        }.get(tool, ["button", "textbox", "link", "combobox"])
        strategies = [{"strategy": "test_id", "test_id": ref}]
        for role in preferred:
            strategies.append({"strategy": "role_name", "role": role, "name": ref})
        strategies.append({"strategy": "css_fingerprint", "css": f"#{ref}", "fingerprint": ""})
        for attempt in range(12):
            for strategy in strategies:
                try:
                    if strategy["strategy"] == "css_fingerprint":
                        try:
                            found = self._page.locator(strategy["css"])
                            if found.count() == 1:
                                return found, strategy
                        except Exception:
                            pass
                        continue
                    found = resolve_locator(self._page, strategy)
                    return found, strategy
                except LocatorError:
                    # If several controls share a role/name, prefer the unique
                    # visible one (mobile landing pages often duplicate header/menu
                    # controls). Ambiguous visible matches still fail closed.
                    try:
                        if strategy["strategy"] == "role_name":
                            candidate = self._page.get_by_role(
                                strategy["role"], name=strategy["name"], exact=True
                            )
                            visible = candidate.locator("visible=true")
                            if visible.count() == 1:
                                return visible, strategy
                    except Exception:
                        pass
                    continue
                except KeyError:
                    continue
            if attempt < 11:
                try:
                    self._page.wait_for_timeout(250)
                except Exception:
                    pass
        raise LocatorError(f"ref {ref!r} could not be resolved uniquely")

    def _act_on_ref(self, action):
        params = action.params or {}
        ref = params.get("ref", "")
        locator, resolved = self._resolve_ref(ref, action.tool)
        if action.tool == "click":
            locator.click(timeout=ACTION_TIMEOUT_MS)
        elif action.tool == "type":
            locator.fill(str(params.get("text", "")), timeout=ACTION_TIMEOUT_MS)
            if params.get("submit"):
                locator.press("Enter")
        elif action.tool == "select_option":
            locator.select_option(value=str(params.get("value", "")), timeout=ACTION_TIMEOUT_MS)
        elif action.tool == "press_key":
            self._page.keyboard.press(str(params.get("key", "Enter")))
            return None
        elif action.tool == "extract":
            attribute = params.get("attribute")
            if attribute:
                locator.get_attribute(attribute)
            else:
                locator.inner_text(timeout=ACTION_TIMEOUT_MS)
        return resolved
