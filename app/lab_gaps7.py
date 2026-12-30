"""Lab gaps round 7 (0.7.0): stored vs reflected vs blind XSS
distinction, WebSocket authorization (unauthenticated / cross-origin
upgrade). Authorized-lab / in-scope use only; every request goes
through bugbounty's scope-enforcing client. Payloads are inert canary
markers (no script execution, no exfiltration): a finding means the
canary came back UNESCAPED in HTML context, which is the injection
proof; blind XSS is only claimed when the user's own callback
listener recorded a hit for the canary."""
import base64
import re
import secrets

FLAG_RE = re.compile(r"\b(?:THM|HTB|FLAG|CTF)\{[^}\s]{3,80}\}")


def _canary():
    return secrets.token_hex(4)


def xss_distinction(client, submit_url, view_url, reflect_url=None,
                    field="comment", param="q"):
    """Classify XSS surface: store a canary tag, then read the view
    page (stored if unescaped there) and optionally a reflect endpoint
    (reflected if unescaped in the immediate response only). Escaped
    (&lt;...) output is safe. Never executes anything."""
    canary = _canary()
    payload = f"<itachi-xss-{canary}>"
    client.request("POST", submit_url, data={field: payload})
    view = client.request("GET", view_url)
    view_body = view.text if view is not None else ""
    stored = payload in view_body
    reflected = False
    reflect_body = ""
    if reflect_url:
        sep = "&" if "?" in reflect_url else "?"
        resp = client.request(
            "GET", f"{reflect_url}{sep}{param}={payload}")
        reflect_body = resp.text if resp is not None else ""
        reflected = payload in reflect_body
    kind = ("stored" if stored else
            "reflected" if reflected else "none")
    return {"check_id": "xss-distinction", "vulnerable": kind != "none",
            "kind": kind, "stored": stored, "reflected": reflected,
            "escaped_in_view": f"&lt;itachi-xss-{canary}&gt;" in view_body,
            "flags": sorted(set(FLAG_RE.findall(view_body + reflect_body))),
            "evidence": (f"{kind} XSS: canary tag returned unescaped"
                         if kind != "none" else
                         "canary escaped/absent in stored and reflected "
                         "contexts")}


def blind_xss(client, submit_url, callback_check_url, field="comment"):
    """Blind XSS: store a canary that references the user's own
    callback listener, then poll the listener's check endpoint.
    Vulnerable ONLY if the listener recorded the canary hit (an admin/
    victim view fired it). No hit = UNVERIFIED, never claimed."""
    canary = _canary()
    payload = f"<itachi-blind-{canary}>"
    client.request("POST", submit_url, data={field: payload})
    resp = client.request("GET", callback_check_url)
    body = resp.text if resp is not None else ""
    hit = canary in body
    return {"check_id": "blind-xss", "vulnerable": hit,
            "status": "CONFIRMED" if hit else "UNVERIFIED",
            "callback_hit": hit,
            "flags": sorted(set(FLAG_RE.findall(body))),
            "evidence": ("callback listener recorded canary hit "
                         "(blind XSS confirmed)" if hit else
                         "no callback hit yet — blind XSS unverified, "
                         "not claimed")}


def websocket_authz(client, url):
    """WebSocket authorization: attempt an upgrade handshake with NO
    credentials and a foreign Origin. 101 Switching Protocols means
    the socket accepts unauthenticated cross-origin connections
    (CSWSH / missing auth). 401/403/400 = enforced. Handshake only —
    no frames are sent."""
    key = base64.b64encode(secrets.token_bytes(16)).decode()
    resp = client.request("GET", url, headers={
        "Upgrade": "websocket", "Connection": "Upgrade",
        "Sec-WebSocket-Key": key, "Sec-WebSocket-Version": "13",
        "Origin": "https://evil.example.invalid"})
    code = resp.status_code if resp is not None else None
    body = resp.text if resp is not None else ""
    vulnerable = code == 101
    return {"check_id": "websocket-authz", "vulnerable": vulnerable,
            "status_code": code,
            "flags": sorted(set(FLAG_RE.findall(body))),
            "evidence": ("unauthenticated cross-origin WebSocket upgrade "
                         "accepted (101)" if vulnerable else
                         f"upgrade rejected/enforced (HTTP {code})")}
