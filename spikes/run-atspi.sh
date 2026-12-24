#!/bin/bash
export DISPLAY=:99
export GTK_A11Y=atspi
/usr/libexec/at-spi-bus-launcher --launch-immediately &
sleep 2
python3 ~/workspace/venom/spikes/atspi/testapp.py > /tmp/gtkapp.log 2>&1 &
APP=$!
sleep 4
cat /tmp/gtkapp.log
go run ./atspi/
kill $APP 2>/dev/null
