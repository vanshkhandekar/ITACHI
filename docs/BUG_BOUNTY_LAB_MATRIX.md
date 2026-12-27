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
