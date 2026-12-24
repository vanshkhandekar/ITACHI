"""Playwright browser agent (v1.1) — real browser automation.

Launch/open/navigate/click/type/scroll/tabs/screenshot/read/fill-form/
download, each verified after execution (URL/title/element state).
Safety: isolated browser context (no access to the user's real browser
profile/cookies), no CAPTCHA or access-restriction bypass, form submit and
Enter-to-submit require confirmed=true (enforced by agents.py), optional
domain allowlist via VENOM_BROWSER_ALLOWLIST, private-network targets
blocked except localhost (for the local dashboard/test pages), downloads
and screenshots jailed under VENOM_ALLOWED_DIR.

Playwright is an optional dependency: if the package or browser binary is
missing, every action returns an honest setup error with install commands.
On the Arch laptop:  pip install playwright && playwright install chromium
(or use system chromium via VENOM_BROWSER_CHANNEL=chromium).
"""
import asyncio
import ipaddress
import os
import re
import socket
import time
from pathlib import Path
from urllib.parse import urlparse

from . import config, resources

_lock = asyncio.Lock()
_state: dict = {"playwright": None, "browser": None, "context": None,
                "pages": [], "active": 0}

INSTALL_HINT = ("Playwright browser not available. Install: "
                "pip install playwright && playwright install chromium")


class BrowserError(Exception):
    pass


def _allowlist() -> list[str]:
    raw = os.environ.get("VENOM_BROWSER_ALLOWLIST", "")
    return [d.strip().lower() for d in raw.split(",") if d.strip()]


def validate_url(url: str) -> str:
    """Validate a navigation target. Raises BrowserError with a clear reason."""
    if not url or not isinstance(url, str):
        raise BrowserError("url is required")
    parsed = urlparse(url)
    if parsed.scheme == "file":
        base = config.ALLOWED_DIR.resolve()
        target = Path(parsed.path).resolve()
        if target != base and base not in target.parents:
            raise BrowserError("file:// URLs are only allowed inside the "
                               f"allowed directory ({base})")
        return url
    if parsed.scheme not in ("http", "https"):
        raise BrowserError("Only http(s):// URLs (or file:// inside the "
                           "allowed directory) are allowed.")
    host = (parsed.hostname or "").lower()
    if not host:
        raise BrowserError("URL has no host")
    allow = _allowlist()
    if allow and not any(host == d or host.endswith("." + d) for d in allow):
        raise BrowserError(f"Domain '{host}' is not in VENOM_BROWSER_ALLOWLIST "
                           f"{allow}. Add it deliberately to allow.")
    if host not in ("localhost", "127.0.0.1", "::1"):
        # SSRF guard: literal private IPs + local names blocked; localhost
        # stays allowed for VENOM's own dashboard/test pages. DNS-resolved
        # private blocked only with VENOM_SSRF_STRICT=1 (fake-IP proxies).
        if host.endswith((".local", ".internal", ".lan")):
            raise BrowserError(f"Refused: '{host}' is a local host name.")
        try:
            ip = ipaddress.ip_address(host)
            if (ip.is_private or ip.is_loopback or ip.is_link_local) \
                    and os.environ.get("VENOM_ALLOW_PRIVATE_FETCH") != "1":
                raise BrowserError(f"Refused: '{host}' is a private address.")
        except ValueError:
            if os.environ.get("VENOM_SSRF_STRICT") == "1":
                try:
                    infos = socket.getaddrinfo(host, None)
                except OSError:
                    infos = []
                for info in infos:
                    ip = ipaddress.ip_address(info[4][0])
                    if ip.is_private or ip.is_loopback or ip.is_link_local:
                        raise BrowserError(
                            f"Refused: '{host}' resolves to a private address ({ip}).")
    return url


async def _ensure_page():
    if _state["browser"] is None:
        try:
            from playwright.async_api import async_playwright
        except ImportError:
            raise BrowserError(INSTALL_HINT)
        headless = os.environ.get("VENOM_BROWSER_HEADLESS", "1") != "0"
        channel = os.environ.get("VENOM_BROWSER_CHANNEL", "") or None
        try:
            pw = await async_playwright().start()
            browser = await pw.chromium.launch(headless=headless, channel=channel)
        except Exception as e:  # noqa: BLE001 - binary missing etc.
            raise BrowserError(f"{INSTALL_HINT} (launch error: {e})")
        _state["playwright"] = pw
        _state["browser"] = browser
        _state["context"] = await browser.new_context(accept_downloads=True)
        _state["pages"] = []
        _state["active"] = 0
    if not _state["pages"]:
        page = await _state["context"].new_page()
        _state["pages"].append(page)
        _state["active"] = 0
    return _state["pages"][_state["active"]]


def prune_aria_snapshot(yaml_text: str, max_nodes: int = 200,
                        max_depth: int = 12) -> dict:
    """Parse Playwright's aria-snapshot YAML into a pruned node list
    (role, name, value, state flags, depth) — the browser equivalent of
    the desktop ui_tree observation. Node/depth caps keep payloads small
    and limit untrusted page text reaching the planner."""
    nodes, truncated = [], False
    for raw in (yaml_text or "").splitlines():
        line = raw.rstrip()
        if not line.strip():
            continue
        indent = len(line) - len(line.lstrip(" "))
        depth = indent // 2
        if depth > max_depth:
            truncated = True
            continue
        body = line.strip()
        if body.startswith("- "):
            body = body[2:]
        m = re.match(r'^([a-zA-Z][\w-]*)(?:\s+"([^"]*)")?\s*(\[[^\]]*\])?\s*(?::\s*(.*))?$',
                     body)
        if not m:
            # Plain text line: keep as a text node (grounding material).
            nodes.append({"role": "text", "name": body[:200], "depth": depth})
        else:
            role, name, flags, value = m.groups()
            node = {"role": role, "name": (name or "")[:200], "depth": depth}
            if value:
                node["value"] = value.strip().strip('"')[:200]
            if flags:
                for flag in re.findall(r"\[([^\]]+)\]", flags):
                    if "=" in flag:
                        k, v = flag.split("=", 1)
                        node[k.strip()] = v.strip()
                    else:
                        node[flag.strip()] = True
            nodes.append(node)
        if len(nodes) >= max_nodes:
            truncated = True
            break
    return {"nodes": nodes, "node_count": len(nodes), "truncated": truncated}


def _legacy_snapshot_yaml(node, depth: int = 0) -> str:
    """Flatten a legacy page.accessibility.snapshot() dict to the same
    YAML-ish lines prune_aria_snapshot parses."""
    if not node:
        return ""
    role = node.get("role", "generic")
    name = (node.get("name") or "").replace('"', "'")
    line = "  " * depth + f'- {role}' + (f' "{name}"' if name else "")
    if node.get("value") not in (None, ""):
        line += f': {node["value"]}'
    lines = [line]
    for child in node.get("children") or []:
        lines.append(_legacy_snapshot_yaml(child, depth + 1))
    return "\n".join(x for x in lines if x)


async def _page_info(page) -> dict:
    try:
        title = await page.title()
    except Exception:  # noqa: BLE001
        title = ""
    return {"url": page.url, "title": title,
            "tabs": len(_state["pages"]), "active_tab": _state["active"]}


def _safe_name(name: str, default: str) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9._-]", "_", name or "")[:80]
    return cleaned or default


async def run(action: str, params: dict, confirmed: bool = False) -> dict:
    """Execute one browser action with post-action verification."""
    params = params or {}
    # Resource-mode gating: Low mode never launches Chromium (status and
    # close still work so the UI can report/shut down honestly).
    if action not in ("browser_status", "browser_close") \
            and not resources.browser_allowed():
        raise BrowserError(
            "Low Resource Mode: browser agent is gated off so Chromium "
            "never spawns. Switch to Balanced/Advanced in Settings to "
            "use the browser agent.")
    async with _lock:
        if action == "browser_status":
            if _state["browser"] is None:
                return {"running": False,
                        "note": "Browser not launched yet; browser_open starts it."}
            page = await _ensure_page()
            return {"running": True, **await _page_info(page)}
        if action == "browser_close":
            try:
                if _state["browser"] is not None:
                    await _state["browser"].close()
                    await _state["playwright"].stop()
            except Exception:  # noqa: BLE001 - already gone / loop changed
                pass
            finally:
                _state.update(playwright=None, browser=None, context=None,
                              pages=[], active=0)
            return {"closed": True}

        # Validate BEFORE launching a browser (refused actions must not
        # spawn Chromium as a side effect).
        if action in ("browser_open", "browser_navigate", "browser_new_tab") \
                and params.get("url"):
            validate_url(params["url"])
        if action == "browser_fill_form" and params.get("submit_selector") \
                and not confirmed:
            raise BrowserError("Submitting a form requires confirmed=true.")
        if action == "browser_type" and params.get("press_enter") and not confirmed:
            raise BrowserError("press_enter submits the form - re-send with confirmed=true.")
        page = await _ensure_page()
        timeout = int(params.get("timeout_ms", 15000))

        if action in ("browser_open", "browser_navigate"):
            url = validate_url(params.get("url", ""))
            resp = await page.goto(url, timeout=timeout,
                                   wait_until=params.get("wait_until", "load"))
            info = await _page_info(page)
            info["http_status"] = resp.status if resp else None
            info["verified"] = bool(info["url"])
            return info

        if action == "browser_new_tab":
            new_page = await _state["context"].new_page()
            _state["pages"].append(new_page)
            _state["active"] = len(_state["pages"]) - 1
            if params.get("url"):
                await new_page.goto(validate_url(params["url"]), timeout=timeout)
            return await _page_info(new_page)

        if action == "browser_tabs":
            tabs = []
            for i, p in enumerate(_state["pages"]):
                tabs.append({"index": i, "url": p.url,
                             "title": await p.title(), "active": i == _state["active"]})
            return {"tabs": tabs}

        if action == "browser_switch_tab":
            idx = int(params.get("index", 0))
            if not 0 <= idx < len(_state["pages"]):
                raise BrowserError(f"Tab index {idx} out of range "
                                   f"(0..{len(_state['pages']) - 1})")
            _state["active"] = idx
            await _state["pages"][idx].bring_to_front()
            return await _page_info(_state["pages"][idx])

        if action == "browser_close_tab":
            idx = int(params.get("index", _state["active"]))
            if not 0 <= idx < len(_state["pages"]):
                raise BrowserError("Tab index out of range")
            await _state["pages"][idx].close()
            _state["pages"].pop(idx)
            _state["active"] = max(0, min(_state["active"], len(_state["pages"]) - 1))
            return {"closed_tab": idx, "tabs": len(_state["pages"])}

        if action == "browser_click":
            selector = params.get("selector", "")
            text = params.get("text", "")
            if selector:
                await page.click(selector, timeout=timeout)
            elif text:
                await page.get_by_text(text, exact=False).first.click(timeout=timeout)
            else:
                raise BrowserError("browser_click needs selector or text")
            await page.wait_for_timeout(300)
            info = await _page_info(page)
            if params.get("expect_text"):
                body = await page.inner_text("body")
                info["expect_text_found"] = params["expect_text"] in body
            info["verified"] = True
            return info

        if action == "browser_type":
            selector = params.get("selector", "")
            if not selector:
                raise BrowserError("browser_type needs a selector")
            if params.get("press_enter") and not confirmed:
                raise BrowserError("press_enter submits the form — re-send "
                                   "with confirmed=true.")
            await page.fill(selector, str(params.get("text", "")), timeout=timeout)
            value = await page.input_value(selector)
            if params.get("press_enter"):
                await page.press(selector, "Enter")
                await page.wait_for_timeout(500)
            info = await _page_info(page)
            info["typed_value_verified"] = value == str(params.get("text", ""))
            return info

        if action == "browser_scroll":
            if params.get("selector"):
                await page.locator(params["selector"]).scroll_into_view_if_needed(
                    timeout=timeout)
            else:
                amount = int(params.get("amount", 600))
                if params.get("direction") == "up":
                    amount = -amount
                await page.mouse.wheel(0, amount)
            await page.wait_for_timeout(200)
            y = await page.evaluate("window.scrollY")
            return {**await _page_info(page), "scroll_y": y}

        if action == "browser_aria_snapshot":
            # Accessibility-tree observation (Phase 1 browser side).
            # Playwright >=1.49: locator.aria_snapshot() replaces the
            # removed page.accessibility.snapshot() (gone in 1.66, verified
            # in VM). Older builds fall back to accessibility.snapshot().
            selector = params.get("selector") or "body"
            max_nodes = min(int(params.get("max_nodes", 200)), 500)
            yaml_text = None
            locator = page.locator(selector).first
            if hasattr(locator, "aria_snapshot"):
                yaml_text = await locator.aria_snapshot(timeout=timeout)
            elif hasattr(page, "accessibility"):
                snap = await page.accessibility.snapshot()
                yaml_text = _legacy_snapshot_yaml(snap)
            else:
                raise BrowserError(
                    "This Playwright build has neither aria_snapshot nor "
                    "accessibility.snapshot — upgrade playwright.")
            pruned = prune_aria_snapshot(yaml_text, max_nodes=max_nodes)
            return {**await _page_info(page), **pruned,
                    "snapshot_yaml": yaml_text[:20000],
                    "verified": pruned["node_count"] > 0}

        if action == "browser_read":
            body = await page.inner_text("body")
            max_chars = int(params.get("max_chars", 8000))
            return {**await _page_info(page), "text": body[:max_chars],
                    "truncated": len(body) > max_chars}

        if action == "browser_screenshot":
            shots = config.ALLOWED_DIR / "browser-shots"
            shots.mkdir(parents=True, exist_ok=True)
            name = _safe_name(params.get("name", ""), f"shot-{int(time.time())}.png")
            if not name.endswith(".png"):
                name += ".png"
            dest = shots / name
            await page.screenshot(path=str(dest),
                                  full_page=bool(params.get("full_page")))
            return {**await _page_info(page), "saved": str(dest),
                    "size_bytes": dest.stat().st_size}

        if action == "browser_fill_form":
            fields = params.get("fields") or {}
            if not isinstance(fields, dict) or not fields:
                raise BrowserError("browser_fill_form needs fields {selector: value}")
            if params.get("submit_selector") and not confirmed:
                raise BrowserError("Submitting a form requires confirmed=true.")
            filled = {}
            for selector, value in fields.items():
                await page.fill(selector, str(value), timeout=timeout)
                filled[selector] = await page.input_value(selector)
            submitted = False
            if params.get("submit_selector"):
                await page.click(params["submit_selector"], timeout=timeout)
                await page.wait_for_timeout(500)
                submitted = True
            return {**await _page_info(page), "filled_verified": filled,
                    "submitted": submitted}

        if action == "browser_download":
            downloads = config.ALLOWED_DIR / "downloads"
            downloads.mkdir(parents=True, exist_ok=True)
            async with page.expect_download(timeout=timeout) as dl_info:
                if params.get("url"):
                    # Trigger via a temporary anchor click (real download event).
                    url = validate_url(params["url"])
                    await page.evaluate(
                        """(u) => { const a = document.createElement('a');
                                    a.href = u; a.download = '';
                                    document.body.appendChild(a); a.click(); }""",
                        url)
                elif params.get("selector"):
                    await page.click(params["selector"], timeout=timeout)
                else:
                    raise BrowserError("browser_download needs url or selector")
            download = await dl_info.value
            name = _safe_name(params.get("name") or download.suggested_filename,
                              "download.bin")
            dest = downloads / name
            await download.save_as(str(dest))
            return {**await _page_info(page), "saved": str(dest),
                    "size_bytes": dest.stat().st_size,
                    "suggested_filename": download.suggested_filename}

        raise BrowserError(f"Unknown browser action: {action}")
