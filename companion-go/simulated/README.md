# Simulated-device harness — SIMULATED, not hardware

`../simulated_device_test.go` drives the real companion client loop
(poll → execute → report) against a fake backend (`httptest`) and a fake
adapter. Covered: normal execute+report, dry-run executes nothing,
unknown/`run_command` refusal, duplicate task-ID replay suppression,
reconnect after simulated server 500s (backoff), backend emergency stop.

Run (Go ≥ version in `../go.mod`):

```bash
cd companion-go
go test -run TestSimulatedDevice -v -count=1 .
# or everything:
go test ./... -count=1
```

**Honest limits:** SIMULATED only. Proves IPC/loop logic. Does NOT prove
Windows UIA, KDE Wayland portal, tray, OS keyring, real input injection,
or physical-laptop performance — all NOT TESTED until hardware validation.
CI runs this on linux/windows/macos runners (`.github/workflows/ci.yml`),
which is CI-not-hardware evidence, never a physical PASS.
