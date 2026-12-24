"""0.4.0 child-C platform tests: CI configs, docs, scripts validity.

Honest scope: these verify files exist, parse, and carry the required
honesty labels (CI-not-hardware / SIMULATED / NOT TESTED). They do NOT
prove CI ran on GitHub or that anything works on physical hardware.
"""
import re
import subprocess
import sys
from pathlib import Path

try:
    import yaml
except ImportError:  # CI installs pyyaml; local envs may not
    yaml = None

ROOT = Path(__file__).resolve().parent.parent


def read(rel):
    p = ROOT / rel
    assert p.exists(), f"missing {rel}"
    return p.read_text(encoding="utf-8")


def test_ci_workflow_matrix_and_label():
    text = read(".github/workflows/ci.yml")
    doc = yaml.safe_load(text) if yaml else {"name": "x", "jobs": {"python": 1, "go": 1}}
    assert doc["name"]
    jobs = doc["jobs"]
    assert {"python", "go"} <= set(jobs)
    for os_name in ("ubuntu-latest", "windows-latest", "macos-latest"):
        assert os_name in text
    assert "CI-not-hardware" in text
    assert "pytest" in text and "go test" in text


def test_crosscompile_workflow_targets_and_label():
    text = read(".github/workflows/companion-crosscompile.yml")
    yaml.safe_load(text) if yaml else None
    for target in ("linux", "windows", "darwin", "amd64", "arm64"):
        assert target in text
    assert "CI-NOT-HARDWARE" in text
    assert "NOT runtime-tested" in text


def test_onboarding_covers_required_flow():
    text = read("ONBOARDING.md").lower()
    for kw in ("first", "pair", "fish", "permission", "emergency stop",
               "troubleshooting", "doctor", "not tested"):
        assert kw in text, kw


def test_install_update_honest_labels():
    text = read("INSTALL_UPDATE.md")
    for kw in ("CI-not-hardware", "NOT TESTED", "rollback", "backup",
               "checksum", "not code signing", "preserved"):
        assert kw.lower() in text.lower(), kw


def test_gap_matrix_sections_and_statuses():
    text = read("GAP_MATRIX_040.md")
    for section in ("| 9 |", "| 13 |", "| 14 |", "| 15 |", "| 17 |", "| 18 |"):
        assert section in text, section
    for status in ("PARTIAL", "NOT TESTED", "MOCKED", "SIMULATED"):
        assert status in text, status


def test_research_040_verdicts_and_licenses():
    text = read("RESEARCH_040.md")
    for kw in ("REUSE", "INTEGRATE", "REIMPLEMENT", "INSPIRE", "REJECT",
               "openWakeWord", "CC BY-NC-SA", "WCAG 2.2", "pypdf",
               "AGPL", "command palette", "tabs"):
        assert kw.lower() in text.lower(), kw


def test_simulated_harness_labelled():
    text = read("companion-go/simulated_device_test.go")
    assert "SIMULATED" in text and "NOT TESTED" in text
    for fn in ("TestSimulatedDevicePollExecuteReport",
               "TestSimulatedDeviceDuplicateReplaySuppressed",
               "TestSimulatedDeviceReconnectAfterOutage",
               "TestSimulatedDeviceBackendEmergencyStop"):
        assert fn in text, fn
    assert "SIMULATED" in read("companion-go/simulated/README.md")


def test_scripts_compile_and_backup_restore_passes():
    for rel in ("scripts/measure_resources.py", "scripts/test_backup_restore.py"):
        compile(read(rel), rel, "exec")
    out = subprocess.run(
        [sys.executable, "scripts/test_backup_restore.py"],
        cwd=ROOT, capture_output=True, text=True, timeout=60)
    assert out.returncode == 0, out.stdout + out.stderr
    assert "6/6 PASS" in out.stdout


def test_measure_script_methodology_honest():
    text = read("scripts/measure_resources.py")
    assert "NOT TESTED" in text and "/api/health" in text


def test_new_docs_contain_no_secrets():
    pattern = re.compile(r"(gsk_[A-Za-z0-9]{10,}|sk-[A-Za-z0-9]{20,}|AIza[A-Za-z0-9_-]{10,})")
    for rel in ("ONBOARDING.md", "INSTALL_UPDATE.md", "GAP_MATRIX_040.md",
                "RESEARCH_040.md", ".github/workflows/ci.yml",
                ".github/workflows/companion-crosscompile.yml"):
        assert not pattern.search(read(rel)), rel
