"""Stand-in for BOTH ESP32s + the radio link, so the Python side can be tested
with no hardware.  It speaks the same serial frames as the real firmware:

  rover-side port  <--frames-->  FakeModem  <--frames-->  base-side port

For each packet from the rover it simulates up to 5 LoRa attempts with random
packet loss (data leg and ACK leg lose independently), forwards delivered
packets to the base port with RSSI/SNR appended, and reports ok/fail back.

CLI (needs pyserial + two linked pty pairs, e.g. from socat - see README):
    python3 tools/fake_modem.py --rover /tmp/rover_modem --base /tmp/base_modem --loss 0.3
"""
import argparse
import random
import struct
import time

import _path  # noqa: F401
from farm_rover_sim.lora_proto import read_frame, write_frame


class FakeModem:
    def __init__(self, rover_port, base_port, loss_data=0.0, loss_ack=0.0,
                 attempts=5, retry_delay=0.3, rng=None, log=print):
        self.rover, self.base = rover_port, base_port
        self.loss_data, self.loss_ack = loss_data, loss_ack
        self.attempts, self.retry_delay = attempts, retry_delay
        self.rng = rng or random.Random()
        self.log = log

    def step(self):
        """Handle at most one packet from the rover. Returns True if one was seen."""
        pkt = read_frame(self.rover)
        if pkt is None or len(pkt) < 4:
            return False
        seq = pkt[1] | (pkt[2] << 8)
        ok = False
        for attempt in range(1, self.attempts + 1):
            data_ok = self.rng.random() >= self.loss_data
            if data_ok:   # base got it (and would forward it, even if its ACK is lost)
                write_frame(self.base, pkt + struct.pack('<bb', -70, 9))
            ack_ok = data_ok and self.rng.random() >= self.loss_ack
            self.log(f'[modem] seq {seq} attempt {attempt}: data {"ok" if data_ok else "LOST"}, '
                     f'ack {"ok" if ack_ok else "LOST"}')
            if ack_ok:
                ok = True
                break
            time.sleep(self.retry_delay)
        write_frame(self.rover, bytes([1 if ok else 0, seq & 0xFF, seq >> 8]))
        return True

    def run(self):
        while True:
            self.step()


def main():
    import serial
    ap = argparse.ArgumentParser()
    ap.add_argument('--rover', required=True, help='serial path for the rover side')
    ap.add_argument('--base', required=True, help='serial path for the base side')
    ap.add_argument('--loss', type=float, default=0.0, help='loss probability per leg (0..1)')
    a = ap.parse_args()
    r = serial.Serial(a.rover, 115200, timeout=1.0)
    b = serial.Serial(a.base, 115200, timeout=1.0)
    print('fake modem running; Ctrl+C to stop')
    try:
        FakeModem(r, b, a.loss, a.loss).run()
    except KeyboardInterrupt:
        pass


if __name__ == '__main__':
    main()
