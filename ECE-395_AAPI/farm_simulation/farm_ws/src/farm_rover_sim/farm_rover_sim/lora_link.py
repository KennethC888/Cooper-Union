"""ROS-free link logic shared by the bridge nodes and the CLI test tools."""
import json
import random
import struct
from collections import deque
from dataclasses import dataclass, field

from farm_rover_sim.lora_proto import (
    MAX_PER_PKT, pack_records, unpack_records, read_frame, write_frame,
)


class RoverLink:
    """Rover side: hands record batches to the ESP32 and waits for the
    over-the-air ACK result (the ESP32 does the retries)."""

    def __init__(self, ser, node_id=1, status_timeout=20.0, log=print):
        self.ser = ser
        self.node_id = node_id
        self.log = log
        # start at a random sequence so a rover reboot isn't mistaken for a duplicate
        self.seq = random.randrange(0x10000)
        self.ser.timeout = status_timeout
        # (batch fingerprint, seq numbers used) of the last FAILED attempt, so that a
        # retry of the same batch reuses its seq numbers and the base can de-duplicate
        # (the data may have arrived even though the final ACK was lost).
        self._pending = None

    def send_records(self, records):
        """True only if every chunk was acknowledged by the base station."""
        chunks = [records[i:i + MAX_PER_PKT]
                  for i in range(0, len(records), MAX_PER_PKT)] or [[]]
        key = json.dumps(records, sort_keys=True)
        if self._pending and self._pending[0] == key and len(self._pending[1]) == len(chunks):
            seqs = self._pending[1]                       # retry: same seq numbers
        else:
            seqs = []
            for _ in chunks:
                self.seq = (self.seq + 1) & 0xFFFF
                seqs.append(self.seq)
        for chunk, seq in zip(chunks, seqs):
            if not self._send_one(pack_records(self.node_id, seq, chunk), seq):
                self._pending = (key, seqs)
                return False
        self._pending = None
        return True

    def _send_one(self, pkt, seq):
        self.ser.reset_input_buffer()
        write_frame(self.ser, pkt)
        for _ in range(3):                      # skip stale status frames
            rep = read_frame(self.ser)
            if rep is None:
                self.log(f'seq {seq}: no status from ESP32 (timeout)')
                return False
            if len(rep) >= 3 and (rep[1] | rep[2] << 8) == seq:
                ok = rep[0] == 1
                self.log(f'seq {seq}: {"ACKED by base" if ok else "FAILED (no ACK after retries)"}')
                return ok
        return False


@dataclass
class Delivery:
    node_id: int
    seq: int
    records: list = field(default_factory=list)
    rssi: int = 0
    snr: int = 0
    duplicate: bool = False


class BaseLink:
    """Base side: reads frames forwarded by the base ESP32."""

    def __init__(self, ser, log=print):
        self.ser = ser
        self.log = log
        self.recent = {}      # node_id -> deque of the last 32 seq numbers seen

    def poll(self):
        """Returns a Delivery, or None if nothing arrived before the timeout."""
        payload = read_frame(self.ser)
        if payload is None:
            return None
        try:
            node_id, seq, recs, tail = unpack_records(payload)
        except Exception as e:                  # malformed packet: drop it
            self.log(f'dropped malformed packet: {e}')
            return None
        rssi = snr = 0
        if len(tail) >= 2:
            rssi, snr = struct.unpack('<bb', tail[:2])
        # A retransmit (our ACK was lost) repeats a recent seq number.
        seen = self.recent.setdefault(node_id, deque(maxlen=32))
        dup = seq in seen
        if not dup:
            seen.append(seq)
        return Delivery(node_id, seq, recs, rssi, snr, dup)
