#!/bin/bash
# ITACHI companion acceptance harness (VM evidence, not PHYS).
# Real GTK app under Xvfb + D-Bus session + at-spi2, driven through the
# real Execute() contract (acceptance_test.go, build tag "acceptance").
# Also measures headless companion idle RSS with modules enabled.
set -u
cd "$(dirname "$0")/.."
export PATH="$HOME/workspace/tools/go/bin:$PATH"
export GOCACHE="${GOCACHE:-$HOME/.cache/go-build}"
export GOPATH="${GOPATH:-$HOME/go}"
TMPHOME="$(mktemp -d)"
export HOME="$TMPHOME"
export XDG_CONFIG_HOME="$TMPHOME/.config"
mkdir -p "$XDG_CONFIG_HOME"
echo "== acceptance HOME=$TMPHOME =="

# Build first (also proves linux build).
go build -o /tmp/itachi-companion-acceptance . || exit 1
echo "build OK: $(/tmp/itachi-companion-acceptance --version)"

cleanup() {
  [ -n "${APP_PID:-}" ] && kill "$APP_PID" 2>/dev/null
  [ -n "${XVFB_PID:-}" ] && kill "$XVFB_PID" 2>/dev/null
  [ -n "${COMP_PID:-}" ] && kill "$COMP_PID" 2>/dev/null
}
trap cleanup EXIT

Xvfb :99 -screen 0 1280x800x24 >/tmp/itachi-xvfb.log 2>&1 &
XVFB_PID=$!
sleep 1
export DISPLAY=:99
export GTK_A11Y=atspi
export NO_AT_BRIDGE=0

# Inner script runs inside a D-Bus session so at-spi + GTK + Go test
# share the same session/a11y bus.
cat > /tmp/itachi-acceptance-inner.sh <<'INNER'
#!/bin/bash
set -u
cd "$1"
export DISPLAY=:99 GTK_A11Y=atspi
/usr/libexec/at-spi-bus-launcher --launch-immediately >/tmp/itachi-atspi.log 2>&1 &
sleep 2
python3 acceptance/testapp.py >/tmp/itachi-gtkapp.log 2>&1 &
APP_PID=$!
echo "$APP_PID" > /tmp/itachi-gtkapp.pid
sleep 3
cat /tmp/itachi-gtkapp.log
go test -tags acceptance -run TestAcceptanceGTK -v -count=1 -timeout 300s . 2>&1
RC=$?
kill "$APP_PID" 2>/dev/null
exit $RC
INNER
chmod +x /tmp/itachi-acceptance-inner.sh
dbus-run-session -- /tmp/itachi-acceptance-inner.sh "$PWD"
TEST_RC=$?
echo "== acceptance go test rc=$TEST_RC =="

# Headless companion idle RSS with both modules enabled (unreachable
# loopback server -> poll backoff; measures resident idle footprint).
echo "test-token-acceptance" | /tmp/itachi-companion-acceptance \
  --server http://127.0.0.1:9 --pair >/dev/null 2>&1
/tmp/itachi-companion-acceptance --headless --enable-input --enable-terminal \
  >/tmp/itachi-companion.log 2>&1 &
COMP_PID=$!
sleep 6
if [ -r "/proc/$COMP_PID/status" ]; then
  RSS_KB=$(awk '/VmRSS/{print $2}' "/proc/$COMP_PID/status")
  echo "headless companion idle RSS (modules enabled, 6s): $((RSS_KB/1024)) MB (${RSS_KB} kB) budget <=30 MB"
  CPU1=$(awk '{print $14+$15}' "/proc/$COMP_PID/stat")
  sleep 5
  CPU2=$(awk '{print $14+$15}' "/proc/$COMP_PID/stat")
  echo "headless companion CPU ticks over 5s idle: $((CPU2-CPU1)) (100 ticks = 1s CPU; budget <1%)"
else
  echo "headless companion not running; log:"; cat /tmp/itachi-companion.log
fi
kill "$COMP_PID" 2>/dev/null
cat /tmp/itachi-companion.log
exit $TEST_RC
