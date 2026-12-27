# Authenticated Bug Bounty — Lab Validation Matrix (0.5.11)

Docker is unavailable in the build VM, so validation uses built-in local
vulnerable lab apps (DVWA/Juice Shop/WebGoat style) on 127.0.0.1 only.
No external or unauthorized target was touched.

| Category | Lab setup | ITACHI result |
|---|---|---|
| SQLi (error-based) | `/search?q=` returns SQL error on quote | PASS — detected |
| Reflected XSS | search marker reflected unencoded | PASS — detected |
| IDOR A/B | account B reads account A's `/orders/1` | PASS — detected |
| CSRF | POST form without token | PASS — detected |
| Auth/session expiry | expired cookie → login redirect | PASS — re-login prompt |
| Access control / role | non-admin opens `/admin` | PASS — detected |
| SSRF surface | url-like parameter probe (safe, internal marker) | Implemented, LIKELY only |
| File upload | upload form without accept restriction | PASS — flagged LIKELY |
| JWT | alg=none / no-exp / long-exp token | PASS — detected |
| Logic price tamper | hidden price field, server accepts price=1 (confirm-gated) | PASS — detected |
| Credentialed CORS | origin reflected + credentials | PASS — detected |
| GraphQL | introspection without auth | PASS — detected |
| Clean lab false positives | ownership enforced, CSRF token present | PASS — zero findings |
| Scope enforcement | out-of-scope / excluded domain | PASS — refused before request |
| Session secrecy | cookie import A/B | PASS — encrypted at rest, absent from report |

Tests: `tests/test_0511_bugbounty.py` (8 tests).

## How to use (Tools → Website Pentest → Bug Bounty Mode)
1. **Scope** — paste program rules (allowed/excluded domains, rate limit), confirm authorization.
2. **Login/session** — log in yourself in your browser with a test account; import Cookie header / HAR / Burp request. ITACHI never asks for your password.
3. **Accounts** — add a second test account B for IDOR/access-control proof.
4. **Scan** — authenticated crawl + logic tests inside scope only, rate-limited.
   State-changing probes need explicit confirmation and run only on your own test account/sandbox.

Report is bug-bounty style: title, CVSS, redacted steps, impact, fix.
Sessions/cookies never appear in reports or GitHub.

## 0.5.13 HTB gap fixes (lab-validated, tests/test_0513_labops.py — 9 tests)

| Gap | Lab setup | ITACHI result |
|---|---|---|
| Cookie jar persist per target + POST JSON reuse | login Set-Cookie, new client reuses jar, cross-host refused | PASS |
| CRUD API PUT/DELETE workflow | create/read/PUT-verify/DELETE-verify-404, confirm-gated | PASS |
| MySQL client session + query parse | fake MySQL 8.0 handshake, native-password auth verified server-side, VERSION/DATABASES/flag rows parsed | PASS |
| Interactive telnet prompt handling | IAC negotiation, login:/Password:/root# prompts, cat flag | PASS |
| SSH prompt handling | system ssh batch/key, sshpass-missing honest error | PASS (honest fail path) |
| SQLi specific-user verify | boolean differential + OR username='admin' row marker; clean user not confirmed | PASS |
| Target lifecycle spawn/expiry | TTL, expired state, extend, terminate | PASS |
| Flag extraction | HTB{}/THM{}/flag{} + user.txt hex32, dedupe | PASS |

API: /api/labops/* (jars, crud, mysql, terminal, sqli-user, targets, flags).
Techniques added: cookie-jar-session, crud-api-workflow, mysql-session,
interactive-terminal, sqli-user-verify, target-lifecycle.

### Hard chained lab (tests/test_0513_hardlabs.py)
JWT alg-none forge, SSRF cloud-metadata, SSTI variants, blind SQLi timing,
login auth-bypass, race coupon, GraphQL authz, upload double-extension,
XXE, deserialization cookie, open redirect, headers, cookie flags,
NoSQLi, prototype pollution, Host header, cache deception, account
enumeration, TRACE, error disclosure, OAuth redirect — all detected in
one authenticated A/B scan; flag captured; report redacted.
Research: docs/RESEARCH_PENTEST_0513.md (Strix Apache-2.0, PentestGPT MIT,
Shannon AGPL ideas-only, OWASP WSTG 12 categories, PortSwigger 31 topics).
Not auto-probed (surface note only): request smuggling, WebSocket exploit,
LLM prompt injection.
