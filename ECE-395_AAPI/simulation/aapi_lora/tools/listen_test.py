"""ROS-free: print whatever the base ESP32 forwards. Run on the laptop.

    python3 tools/listen_test.py --port /dev/ttyUSB0      (Windows: --port COM3)
"""
import argparse
import time

import _path  # noqa: F401
import serial
from farm_rover_sim.lora_link import BaseLink

if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('--port', default='/dev/ttyUSB0')
    ap.add_argument('--baud', type=int, default=115200)
    a = ap.parse_args()
    ser = serial.Serial(a.port, a.baud, timeout=0.5)
    time.sleep(2.0)
    link = BaseLink(ser)
    print('listening... Ctrl+C to stop')
    try:
        while True:
            d = link.poll()
            if d:
                tag = ' (duplicate)' if d.duplicate else ''
                print(f'node {d.node_id} seq {d.seq}{tag}  RSSI {d.rssi} dBm  SNR {d.snr} dB')
                for r in d.records:
                    print('   ', r)
    except KeyboardInterrupt:
        pass
