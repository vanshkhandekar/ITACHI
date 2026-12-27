# Pentesting Technique Library + Self-Learning (0.5.12)

Lab learnings (TryHackMe OhSINT / Basic Pentesting / Pickle Rick /
OWASP Top 10 2025, Hack The Box Starting Point / Academy) distilled
into reusable techniques in `app/techniques.py`. Each technique:
when to use (signals), authorized-scope requirement, safe steps,
evidence to capture, report template.

Techniques: OSINT workflow, service enumeration, SMB/SSH checks,
web directory discovery, command injection, SQLi/XSS, LFI/SSTI,
IDOR/access control (A vs B), auth/session/CSRF/JWT, weak crypto /
shared derivative key, Linux priv-esc checklist, business logic.

## Engine gaps found by running ITACHI against local labs — fixed
Running the engine itself (not manual solving) against local labs
exposed missing probes; all added and re-tested in
`tests/test_0512_techniques.py`:
- Command injection marker probe (Pickle Rick style) — PASS
- Path traversal / LFI marker probe — PASS
- SSTI arithmetic probe with false-positive guard — PASS
- Curated directory/file discovery vs soft-404 baseline — PASS
- Service enumeration banner grab (FTP/SSH/Telnet/SMB/MySQL/Redis/Mongo), risky-service flag — implemented, banner only
- Priv-esc enum-output analyzer (sudo NOPASSWD, SUID, capabilities, groups) — PASS
- Weak-crypto analyzer (short/shared derivative key space, fast hash, ECB) — PASS
- OSINT checklist/pivots (public sources / lab subjects only)

## Self-learning memory
Every bug-bounty scan records attempted techniques vs techniques that
produced findings (`data/technique_learning.json`, local only, check
ids + counts only — no targets, no secrets). Ranking is a
Bayesian-smoothed success rate; `GET /api/techniques` shows learned
ranking, `GET /api/techniques/recommend?q=login+order+id` recommends
techniques for a target description. Reports include techniques used,
learned scores, and a lab-report format alongside the bug-bounty
report.

## Safety
No technique authorizes anything: program scope allowlist / pentest
authorization is enforced before every request. No brute force, no
DoS, no destructive actions, no real-user data; state-changing probes
confirm-gated on own test accounts only.
