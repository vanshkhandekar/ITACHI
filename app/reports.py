"""Professional security report generator (Step 3b, §8).

HTML + PDF from stored findings only — never fabricated. PDF is a
stdlib writer (reportlab is not a dependency; adding a heavy dep for
this would violate the low-spec rule). The writer emits a real
multi-page PDF with wrapped text, severity colour bars and a correct
xref table; tests verify the %PDF header and page count.
"""
import html
import json
import textwrap
from datetime import datetime, timezone
from pathlib import Path

from . import config, cyber, db

REPORTS_DIR = Path(config.ROOT) / "reports"
SEV_COLORS = {"CRITICAL": "#d9041d", "HIGH": "#e85d04",
              "MEDIUM": "#f2a007", "LOW": "#2a9d8f",
              "INFORMATIONAL": "#6c757d"}
METHODOLOGY = (
    "Authorized assessment of a user-registered target with scope "
    "enforced outside the LLM (allowlist host/path/port or registered "
    "local directory). Passive checks by default; active probes only "
    "where the target explicitly allows them. Native checks: HTTP "
    "security headers, cookie flags, CORS, TLS version/certificate, "
    "technology fingerprint, error disclosure, directory listing, "
    "exposed sensitive files (evidence redacted), source secret scan "
    "(regex + entropy), dependency manifest audit, configuration / "
    "IaC / Android manifest static checks. Findings are CONFIRMED "
    "only with directly observed, reproducible evidence; hypotheses "
    "stay LIKELY/UNVERIFIED. No unauthorized access, credential "
    "theft, persistence, malware, destructive or stealth techniques "
    "were used.")
LIMITATIONS = (
    "Native checks are observation/static analysis, not a full "
    "penetration test: no exploitation, no authenticated testing, no "
    "business-logic review. Dependency known-vulnerability matching "
    "runs only against a local/configured vulnerability database; "
    "without one, dependency results are pinning heuristics labelled "
    "UNVERIFIED. Cloud/mobile checks are static pattern checks — no "
    "cloud account or device was accessed. External tools are "
    "optional and were used only if listed under Tool versions.")


def _report_data(target_id: str) -> dict:
    target = cyber.get_target(target_id)
    findings = cyber.list_findings(target_id)
    summary = cyber.summarize(findings)
    executions = db.rows(
        "SELECT agent_id,kind,status,error,started_at,finished_at FROM "
        "cyber_executions WHERE target_id=? ORDER BY started_at",
        (target_id,))
    remediations = cyber.list_remediations(target_id)
    tools = [t for t in cyber.detect_tools() if t["installed"]]
    from . import pentest as _pentest
    # coverage unknown at report level -> never claim GOOD
    score, verdict = _pentest.security_score(findings, coverage={'complete': False})
    for f in findings:
        f["owasp"] = _pentest.owasp_for(f["check_id"])
    summary = {**summary, "security_score": score, "verdict": verdict}
    return {"target": target, "findings": findings, "summary": summary,
            "executions": executions, "remediations": remediations,
            "tools": tools,
            "date": datetime.now(timezone.utc).strftime(
                "%Y-%m-%d %H:%M UTC")}


def _scope_text(t: dict) -> str:
    parts = []
    if t["base_url"]:
        parts.append(f"Web: {t['base_url']} — hosts "
                     f"{t['allowed_hosts']}, paths {t['allowed_paths']}, "
                     f"ports {t['allowed_ports']}, active probes "
                     f"{'approved' if t['allow_active'] else 'NOT approved (passive only)'}")
    if t["local_path"]:
        parts.append(f"Local directory: {t['local_path']}")
    parts.append(f"Authorization basis: {t['authorization']}")
    return " | ".join(parts)


def render_html(data: dict, title: str) -> str:
    t, s = data["target"], data["summary"]
    esc = html.escape
    sev_rows = "".join(
        f'<tr><td><span class="sev" style="background:'
        f'{SEV_COLORS[sev]}">{sev}</span></td>'
        f'<td>{s["by_severity"].get(sev, 0)}</td></tr>'
        for sev in cyber.SEVERITIES)
    finding_html = []
    for f in data["findings"]:
        finding_html.append(f"""
<article class="finding">
<h3><span class="sev" style="background:{SEV_COLORS[f['severity']]}">
{esc(f['severity'])}</span> {esc(f['title'])}</h3>
<table>
<tr><th>Status</th><td>{esc(f['status'])}</td>
<th>Confidence</th><td>{f['confidence']:.0%}</td></tr>
<tr><th>CVSS</th><td>{f['cvss'] if f['cvss'] is not None else 'n/a'}</td>
<th>CWE</th><td>{esc(f['cwe'] or 'n/a')}</td></tr>
<tr><th>Affected</th><td colspan="3">{esc(f['affected'])}</td></tr>
<tr><th>Agent / check</th><td colspan="3">{esc(f['agent_id'])} /
{esc(f['check_id'])} · OWASP {esc(f.get('owasp',''))}</td></tr>
<tr><th>Evidence (redacted)</th><td colspan="3"><pre>
{esc(json.dumps(f['evidence'], indent=2))}</pre></td></tr>
<tr><th>Remediation</th><td colspan="3">{esc(f['remediation'])}</td></tr>
<tr><th>Retest</th><td colspan="3">{esc(f['retest_result'] or 'not retested yet')}</td></tr>
</table></article>""")
    exec_rows = "".join(
        f"<tr><td>{esc(e['agent_id'])}</td><td>{esc(e['kind'])}</td>"
        f"<td>{esc(e['status'])}</td><td>{esc(e['error'] or '')}</td></tr>"
        for e in data["executions"]) or \
        '<tr><td colspan="4">No executions recorded.</td></tr>'
    tool_rows = "".join(
        f"<tr><td>{esc(x['name'])}</td><td>{esc(x['version'] or x['health'])}</td></tr>"
        for x in data["tools"]) or \
        '<tr><td colspan="2">No external tools installed — native checks only.</td></tr>'
    fixed = [f for f in data["findings"] if f["status"] == "FIXED"]
    open_f = [f for f in data["findings"] if f["status"] in (
        "CONFIRMED", "LIKELY", "UNVERIFIED", "REGRESSION")]
    return f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8">
<title>{esc(title)}</title>
<style>
body{{font-family:system-ui,Segoe UI,Arial,sans-serif;margin:40px auto;
max-width:900px;color:#16161a;line-height:1.5;padding:0 20px}}
h1{{border-bottom:4px solid #d9041d;padding-bottom:8px}}
h2{{margin-top:36px;color:#8f0313}}
.sev{{color:#fff;padding:2px 8px;border-radius:4px;font-size:12px;
font-weight:700}}
table{{border-collapse:collapse;width:100%;margin:10px 0}}
th,td{{border:1px solid #ddd;padding:7px 10px;text-align:left;
vertical-align:top;font-size:14px}}
th{{background:#f6f0f1;width:170px}}
.finding{{border:1px solid #e5d5d8;border-left:5px solid #d9041d;
padding:6px 18px;margin:16px 0;border-radius:6px}}
pre{{white-space:pre-wrap;word-break:break-word;background:#fafafa;
padding:8px;font-size:12px}}
.meta{{color:#555}}
</style></head><body>
<h1>{esc(title)}</h1>
<p class="meta">Target: <b>{esc(t['name'])}</b> · Assessment date:
{esc(data['date'])} · Generated by ITACHI Cybersecurity Engine</p>
<h2>Scope</h2><p>{esc(_scope_text(t))}</p>
<h2>Methodology</h2><p>{esc(METHODOLOGY)}</p>
<h2>Executive summary</h2>
<p><b>Security score: {s.get('security_score','n/a')}/100</b> ·
Final verdict: {esc(s.get('verdict',''))}</p>
<p>Overall risk: <span class="sev" style="background:
{SEV_COLORS[s['overall_risk']]}">{esc(s['overall_risk'])}</span> ·
{s['total']} finding(s): {len(open_f)} open, {len(fixed)} fixed.
Statuses: {esc(json.dumps(s['by_status']))}.</p>
<table><tr><th>Severity</th><th>Count</th></tr>{sev_rows}</table>
<h2>Findings</h2>
{''.join(finding_html) or '<p>No findings recorded for this target.</p>'}
<h2>Fixed and unresolved</h2>
<p>Fixed: {len(fixed)} · Unresolved/open: {len(open_f)} ·
False positives: {s['by_status'].get('FALSE POSITIVE', 0)} ·
Regressions: {s['by_status'].get('REGRESSION', 0)}.</p>
<h2>Limitations</h2><p>{esc(LIMITATIONS)}</p>
<h2>Tool versions</h2>
<table><tr><th>Tool</th><th>Version</th></tr>{tool_rows}</table>
<p>Native ITACHI checks (headers/cookies/CORS/TLS/secrets/deps/config)
always run; external tools are optional.</p>
<h2>Assessment logs</h2>
<table><tr><th>Agent</th><th>Mode</th><th>Status</th><th>Error</th></tr>
{exec_rows}</table>
</body></html>"""


# ------------------------------------------------------------- PDF writer
def _pdf_escape(s: str) -> str:
    return s.replace("\\", "\\\\").replace("(", "\\(").replace(
        ")", "\\)").encode("latin-1", "replace").decode("latin-1")


def render_pdf(lines: list) -> bytes:
    """lines: [(text, size, bold, color_rgb|None)] -> real PDF bytes.
    A4, wrapped by caller. Colour bars for severity headings."""
    pages, current, y = [], [], 800
    for text, size, bold, color in lines:
        leading = size + 5
        if y - leading < 48:
            pages.append(current)
            current, y = [], 800
        current.append((text, size, bold, color, y))
        y -= leading
    pages.append(current)
    objects = []  # list of bytes, object numbers start at 1

    def add(body: bytes) -> int:
        objects.append(body)
        return len(objects)

    font_reg = add(b"<< /Type /Font /Subtype /Type1 /BaseFont "
                   b"/Helvetica >>")
    font_bold = add(b"<< /Type /Font /Subtype /Type1 /BaseFont "
                    b"/Helvetica-Bold >>")
    page_ids = []
    content_ids = []
    for page in pages:
        stream = []
        for text, size, bold, color, yy in page:
            if color:
                r, g, b = color
                stream.append(f"{r} {g} {b} rg 42 {yy-3} 511 "
                              f"{size+7} re f 0 0 0 rg")
            font = "F2" if bold else "F1"
            stream.append(
                f"BT /{font} {size} Tf 48 {yy} Td "
                f"({_pdf_escape(text)}) Tj ET")
        data = "\n".join(stream).encode("latin-1", "replace")
        cid = add(b"<< /Length " + str(len(data)).encode() +
                  b" >>\nstream\n" + data + b"\nendstream")
        content_ids.append(cid)
    pages_id_placeholder = len(objects) + len(pages) + 1
    for cid in content_ids:
        pid = add(
            f"<< /Type /Page /Parent {pages_id_placeholder} 0 R "
            f"/MediaBox [0 0 595 842] /Contents {cid} 0 R /Resources "
            f"<< /Font << /F1 {font_reg} 0 R /F2 {font_bold} 0 R >> >> >>"
            .encode())
        page_ids.append(pid)
    kids = " ".join(f"{p} 0 R" for p in page_ids)
    pages_id = add(f"<< /Type /Pages /Kids [{kids}] /Count "
                   f"{len(page_ids)} >>".encode())
    assert pages_id == pages_id_placeholder
    catalog_id = add(f"<< /Type /Catalog /Pages {pages_id} 0 R >>"
                     .encode())
    out = bytearray(b"%PDF-1.4\n")
    offsets = []
    for i, body in enumerate(objects, 1):
        offsets.append(len(out))
        out += f"{i} 0 obj\n".encode() + body + b"\nendobj\n"
    xref = len(out)
    out += f"xref\n0 {len(objects)+1}\n".encode()
    out += b"0000000000 65535 f \n"
    for off in offsets:
        out += f"{off:010d} 00000 n \n".encode()
    out += (f"trailer\n<< /Size {len(objects)+1} /Root {catalog_id} 0 R"
            f" >>\nstartxref\n{xref}\n%%EOF\n").encode()
    return bytes(out)


def _hex_rgb(h: str):
    h = h.lstrip("#")
    return tuple(round(int(h[i:i+2], 16) / 255, 3) for i in (0, 2, 4))


def _pdf_lines(data: dict, title: str) -> list:
    t, s = data["target"], data["summary"]
    lines = []

    def add(text, size=10, bold=False, color=None, width=96):
        for chunk in textwrap.wrap(str(text), width) or [""]:
            lines.append((chunk, size, bold, color))

    add(title, 18, True)
    add(f"Target: {t['name']}   Date: {data['date']}   "
        f"Generated by ITACHI Cybersecurity Engine", 10)
    add("")
    add("Scope", 13, True)
    add(_scope_text(t))
    add("")
    add("Methodology", 13, True)
    add(METHODOLOGY)
    add("")
    add("Executive summary", 13, True)
    add(f"Security score: {s.get('security_score','n/a')}/100   "
        f"Final verdict: {s.get('verdict','')}")
    add(f"Overall risk: {s['overall_risk']}   Findings: {s['total']}   "
        f"By severity: {json.dumps(s['by_severity'])}   "
        f"By status: {json.dumps(s['by_status'])}")
    add("")
    add("Findings", 13, True)
    if not data["findings"]:
        add("No findings recorded for this target.")
    for f in data["findings"]:
        add(f"[{f['severity']}] {f['title']}", 11, True,
            _hex_rgb(SEV_COLORS[f["severity"]]))
        add(f"Status: {f['status']}  Confidence: {f['confidence']:.0%}  "
            f"CVSS: {f['cvss'] if f['cvss'] is not None else 'n/a'}  "
            f"CWE: {f['cwe'] or 'n/a'}")
        add(f"Affected: {f['affected']}")
        add(f"Agent/check: {f['agent_id']} / {f['check_id']}  "
            f"OWASP: {f.get('owasp','')}")
        add("Evidence (redacted): " +
            json.dumps(f["evidence"])[:600])
        add(f"Remediation: {f['remediation']}")
        add(f"Retest: {f['retest_result'] or 'not retested yet'}")
        add("")
    add("Limitations", 13, True)
    add(LIMITATIONS)
    add("")
    add("Tool versions", 13, True)
    if data["tools"]:
        for x in data["tools"]:
            add(f"{x['name']}: {x['version'] or x['health']}")
    else:
        add("No external tools installed - native checks only.")
    add("")
    add("Assessment logs", 13, True)
    for e in data["executions"]:
        add(f"{e['agent_id']}  mode={e['kind']}  status={e['status']}"
            + (f"  error={e['error']}" if e["error"] else ""))
    return lines


def generate_report(target_id: str, title: str = "",
                    run_id: str = "") -> dict:
    data = _report_data(target_id)
    title = title or (f"Security Assessment Report — "
                      f"{data['target']['name']}")
    REPORTS_DIR.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
    slug = "".join(c if c.isalnum() else "-"
                   for c in data["target"]["name"].lower()).strip("-")
    base = REPORTS_DIR / f"itachi-report-{slug}-{stamp}"
    html_path = base.with_suffix(".html")
    pdf_path = base.with_suffix(".pdf")
    html_path.write_text(render_html(data, title), encoding="utf-8")
    pdf_bytes = render_pdf(_pdf_lines(data, title))
    pdf_path.write_bytes(pdf_bytes)
    rid = db.new_id()
    db.execute("INSERT INTO cyber_reports(id,target_id,title,html_path,"
               "pdf_path,summary,created_at) VALUES(?,?,?,?,?,?,?)",
               (rid, target_id, title, str(html_path), str(pdf_path),
                json.dumps(data["summary"]), db.now()))
    db.log("info", "cyber", f"Report generated: {pdf_path.name} "
                            f"({data['summary']['total']} findings)")
    return {"report_id": rid, "title": title,
            "html_path": str(html_path), "pdf_path": str(pdf_path),
            "summary": data["summary"], "date": data["date"]}


def list_reports() -> list:
    out = db.rows("SELECT * FROM cyber_reports ORDER BY created_at DESC "
                  "LIMIT 50")
    for r in out:
        r["summary"] = json.loads(r["summary"] or "{}")
    return out
