# V.E.N.O.M. v1.1 — Security Audit (2026-12-24)

Method: code inspection + automated tests (`tests/test_venom.py`, 25 tests)
+ grep scans. No production, laptop, or real keys touched.

## Controls verified PASS

- **Key encryption at rest**: Fernet (AES-128-CBC+HMAC) via `cryptography`;
  secret key from `VENOM_SECRET_KEY` env or `data/.secret_key` (0600).
  DB file chmod 0600. Provider + voice keys encrypted; only masked
  previews (`gsk…a1`) ever leave the backend. Tests assert full keys never
  appear in any API response.
- **No secret logging**: audit logs carry actions/errors only; provider
  error bodies are key-redacted before returning/storing. Gemini key moved
  from URL query to `x-goog-api-key` header (v1.1 fix).
- **Auth**: optional bearer token, constant-time compare, failure
  rate-limit (20/5 min/IP → 429, failures audit-logged). Companion uses
  per-device tokens; only SHA-256 hashes stored; pairing token shown once.
- **Network exposure**: binds `127.0.0.1` by default; startup warning +
  Settings exposure warning when bound beyond localhost without a token.
  No CORS middleware → API is same-origin only. Security headers:
  `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`,
  `Referrer-Policy: no-referrer`, CSP `default-src 'self'` (inline
  script/style allowed for the dashboard's own handlers; no external origins).
- **SSRF**: `fetch_url` and browser navigation block literal
  private/loopback/link-local IPs and local hostnames (incl.
  169.254.169.254 metadata). `VENOM_SSRF_STRICT=1` additionally blocks
  DNS-resolved private addresses (recommended on the laptop; off by
  default because fake-IP proxies resolve public names into 198.18/15).
  Optional `VENOM_BROWSER_ALLOWLIST` restricts browser domains.
- **File jail**: file/coding/vision/browser-download tools confined to
  `VENOM_ALLOWED_DIR`; traversal and symlink escapes refused (tested).
  Companion file actions jailed to the user's home; hidden dirs skipped
  in search.
- **Command execution**: no arbitrary shell anywhere. Backend coding
  checks are two fixed commands. Companion executes only a 16-action
  allowlist, re-checked locally, destructive-pattern scan on both sides,
  `run_command` deliberately unimplemented + permission-denied.
- **Permissions**: categories auto/confirm/deny; high-impact (Wi-Fi/
  Bluetooth toggle) requires explicit confirmation; form submit and
  Enter-to-submit require confirmation; emergency stop blocks tools,
  queueing and companion polling (tested). Device tasks cancellable;
  cancelled results discarded. Every action + failure audit-logged.
- **Browser session**: isolated Playwright context — no access to the
  user's real browser profile/cookies; no CAPTCHA/access bypass.
- **Upload limits**: STT audio capped at 25 MB; TTS text capped.

## Remaining risks (honest)

1. **Auth off by default** on localhost — correct for single-user local
   use and JARVIS merge, dangerous if the port is exposed. Mitigated by
   warnings; user must set `VENOM_AUTH_TOKEN` before LAN/cloud exposure.
2. **DNS rebinding** on fetch/browser when `VENOM_SSRF_STRICT` is off
   (literal-IP guard still applies). Enable strict mode on the laptop.
3. **Single-token auth** — no per-user accounts/sessions (by design;
   JARVIS auth owns identity after merge).
4. **Companion token** is a bearer secret on the laptop; anyone with it
   can poll/complete that device's tasks. Keep it out of git/chat; revoke
   by deleting the device in PC Control.
5. **Fish/cloud voice + provider keys** are only as safe as the machine:
   encrypted at rest, but the Fernet key file sits beside the DB in
   `data/` (0600). For cloud deployment set `VENOM_SECRET_KEY` from
   hosting secrets and back up separately.
6. **Prompt-injection via fetched pages** can influence chat replies;
   tool execution still passes permission gates, and destructive actions
   stay denied regardless of model output.

## Critical vulnerabilities found & fixed in v1.1

Silent TTS engine substitution, Gemini key-in-URL, missing SSRF guard,
non-constant-time auth, missing rate-limit/headers, key echo in errors.
Details in `AUDIT_V1_1.md`. No criticals remain open in this audit scope.
