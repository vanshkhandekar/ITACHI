# ITACHI Phase 0 spikes (2026-12-24)

Throwaway feasibility code — NOT production, not wired into companion.
Results + verdicts: `../SPIKE_REPORT.md`. Criteria: `../ACCEPTANCE_CRITERIA.md`.

| Spike | Run |
|---|---|
| `atspi/` pure-Go AT-SPI2 tree walk (real GTK app) | `Xvfb :99 & dbus-run-session -- ./run-atspi.sh` (see report) |
| `x11input/` XTest injection + event verification | `DISPLAY=:99 go run ./x11input/` under Xvfb |
| `ptyterm/` PTY session + risk classifier | `go run ./ptyterm/` |
| `portal/` Wayland RemoteDesktop portal probe | `dbus-run-session -- go run ./portal/` |
| `uia/` Windows UIA COM (cross-compile only) | `GOOS=windows go build ./uia/` |
| `ocr/` Tesseract EN+Hindi accuracy | `python3 ocr/run_ocr.py` |
