"""ROS-free: send 3 sample records from the rover side. Use to bring up the
Pi <-> ESP32 <-> LoRa link before involving ROS.

    python3 tools/send_test.py --port /dev/serial0
"""
import argparse

import _path  # noqa: F401
import serial
from farm_rover_sim.lora_link import RoverLink

SAMPLE = [
    {'tag_id': 1, 'x': 25, 'y': 8,  'soil_moisture_pct': 42.17, 'temperature_f': 71.5, 'plant_emoji': '🌽'},
    {'tag_id': 2, 'x': 75, 'y': 8,  'soil_moisture_pct': 18.90, 'temperature_f': 88.2, 'plant_emoji': '🥀'},
    {'tag_id': 3, 'x': 20, 'y': 27, 'soil_moisture_pct': 63.05, 'temperature_f': 64.0, 'plant_emoji': '🍅'},
]

if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('--port', default='/dev/serial0')
    ap.add_argument('--baud', type=int, default=115200)
    a = ap.parse_args()
    link = RoverLink(serial.Serial(a.port, a.baud, timeout=1.0), node_id=1)
    print('SUCCESS' if link.send_records(SAMPLE) else 'FAILED')
