#!/usr/bin/env bash
# Full-chain test with NO radios: socat makes virtual serial ports, fake_modem.py
# plays both ESP32s. Needs:  sudo apt install socat python3-serial
set -e
cd "$(dirname "$0")/.."
LOSS="${1:-0.3}"          # per-leg packet loss, e.g. ./tools/loopback_test.sh 0.5

socat pty,raw,echo=0,link=/tmp/rover_pi   pty,raw,echo=0,link=/tmp/rover_modem &  P1=$!
socat pty,raw,echo=0,link=/tmp/base_modem pty,raw,echo=0,link=/tmp/base_laptop &  P2=$!
trap 'kill $P1 $P2 $P3 2>/dev/null' EXIT
sleep 1
python3 tools/fake_modem.py --rover /tmp/rover_modem --base /tmp/base_modem --loss "$LOSS" &  P3=$!

cat << MSG

Virtual link is up (loss per leg = $LOSS). In two OTHER terminals run:

  # laptop / base side
  ros2 launch farm_rover_sim base_lora.launch.py port:=/tmp/base_laptop

  # rover side
  ros2 launch farm_rover_sim rover_lora.launch.py port:=/tmp/rover_pi

Or without ROS:
  python3 tools/listen_test.py --port /tmp/base_laptop
  python3 tools/send_test.py   --port /tmp/rover_pi

Press Ctrl+C here to tear everything down.
MSG
wait $P3
