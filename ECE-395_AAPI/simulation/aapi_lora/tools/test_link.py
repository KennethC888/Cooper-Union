"""Self-test: protocol + link logic + fake modem, fully in-process.
    python3 tools/test_link.py
"""
import random
import threading
import time

import _path  # noqa: F401
from fake_modem import FakeModem
from fake_serial import make_pair
from farm_rover_sim.lora_link import BaseLink, RoverLink
from farm_rover_sim.lora_proto import (MAX_PER_PKT, crc16, pack_records,
                                       read_frame, unpack_records, write_frame)

RECS = [{'tag_id': i, 'x': 10 + i, 'y': 90 - i, 'soil_moisture_pct': 10.0 + i * 7.77,
         'temperature_f': 55.0 + i * 4.44, 'plant_emoji': e}
        for i, e in enumerate(['🌽', '🍅', '🥬', '🥕', '🍓', '🍆', '🥦', '🌶️', '🥀'], start=1)]


def test_pack_roundtrip():
    pkt = pack_records(1, 513, RECS)
    assert len(pkt) == 4 + 8 * len(RECS)
    node, seq, got, tail = unpack_records(pkt)
    assert (node, seq, tail) == (1, 513, b'')
    for a, b in zip(RECS, got):
        assert a['tag_id'] == b['tag_id'] and a['x'] == b['x'] and a['y'] == b['y']
        assert abs(a['soil_moisture_pct'] - b['soil_moisture_pct']) < 0.01
        assert abs(a['temperature_f'] - b['temperature_f']) < 0.01
        assert a['plant_emoji'] == b['plant_emoji']
    print('ok  pack/unpack roundtrip (incl. 🌶️ and 🥀)')


def test_crc_and_framing():
    assert crc16(b'123456789') == 0x29B1          # standard CRC-16/CCITT-FALSE check value
    a, b = make_pair(timeout=0.2)
    write_frame(a, b'hello')
    assert read_frame(b) == b'hello'
    a.write(b'\x00\x7E\x05hello\x00\x00')          # garbage + bad CRC
    write_frame(a, b'good')                        # then a valid frame: must resync
    assert read_frame(b) == b'good'
    print('ok  CRC-16 check value and frame resync')


def test_size_limits():
    try:
        pack_records(1, 1, RECS * 2)
        raise AssertionError('should reject > MAX_PER_PKT')
    except ValueError:
        pass
    assert 4 + MAX_PER_PKT * 8 + 2 <= 255
    print('ok  size limits')


def run_chain(loss_data, loss_ack, records, seed=1):
    rover_pi, rover_modem = make_pair(timeout=2.0)
    base_modem, base_pc = make_pair(timeout=0.2)
    modem = FakeModem(rover_modem, base_modem, loss_data, loss_ack,
                      retry_delay=0.0, rng=random.Random(seed), log=lambda *_: None)
    stop = threading.Event()

    def modem_loop():
        rover_modem.timeout = 0.1
        while not stop.is_set():
            modem.step()
    t = threading.Thread(target=modem_loop, daemon=True)
    t.start()

    ok = RoverLink(rover_pi, node_id=1, status_timeout=3.0, log=lambda *_: None).send_records(records)
    time.sleep(0.3)
    stop.set(); t.join(1)

    base = BaseLink(base_pc, log=lambda *_: None)
    deliveries = []
    while True:
        d = base.poll()
        if d is None:
            break
        deliveries.append(d)
    fresh = [d for d in deliveries if not d.duplicate]
    return ok, deliveries, fresh


def test_clean_link():
    ok, all_d, fresh = run_chain(0.0, 0.0, RECS[:8])
    assert ok and len(fresh) == 1 and len(fresh[0].records) == 8
    assert (fresh[0].rssi, fresh[0].snr) == (-70, 9)
    print('ok  clean link: 8 records delivered once, RSSI/SNR parsed')


def test_lost_acks_are_deduped():
    ok, all_d, fresh = run_chain(0.0, 1.0, RECS[:8])
    assert not ok                       # rover correctly reports failure (no ACK ever)
    assert len(all_d) == 5              # base heard all 5 retransmissions...
    assert len(fresh) == 1              # ...but only one counts
    print('ok  5 retransmits after lost ACKs -> base keeps exactly 1 copy; rover sees FAILED')


def test_dead_link():
    ok, all_d, fresh = run_chain(1.0, 0.0, RECS[:8])
    assert not ok and not all_d
    print('ok  dead link: rover reports FAILED, base receives nothing')


def test_chunking():
    ok, all_d, fresh = run_chain(0.0, 0.0, RECS)       # 9 records <= 12 -> 1 chunk
    assert ok and len(fresh) == 1 and len(fresh[0].records) == 9
    big = [dict(RECS[0], tag_id=i % 250) for i in range(30)]   # 30 -> 3 chunks
    ok, all_d, fresh = run_chain(0.0, 0.0, big)
    assert ok and [len(d.records) for d in fresh] == [12, 12, 6]
    print('ok  chunking: 30 records -> 12 + 12 + 6')


def test_retry_after_lost_ack_is_idempotent():
    """Data arrived but every ACK was lost -> rover retries the same batch later.
    The base must still store it only once."""
    rover_pi, rover_modem = make_pair(timeout=2.0)
    base_modem, base_pc = make_pair(timeout=0.2)
    modem = FakeModem(rover_modem, base_modem, 0.0, 1.0, retry_delay=0.0,
                      rng=random.Random(3), log=lambda *_: None)
    stop = threading.Event()

    def loop():
        rover_modem.timeout = 0.1
        while not stop.is_set():
            modem.step()
    th = threading.Thread(target=loop, daemon=True)
    th.start()
    link = RoverLink(rover_pi, node_id=1, status_timeout=3.0, log=lambda *_: None)
    assert link.send_records(RECS[:8]) is False       # all ACKs lost
    modem.loss_ack = 0.0                              # link recovers
    assert link.send_records(RECS[:8]) is True        # rover retries the same batch
    time.sleep(0.3)
    stop.set(); th.join(1)
    base = BaseLink(base_pc, log=lambda *_: None)
    fresh = []
    while (d := base.poll()) is not None:
        if not d.duplicate:
            fresh.append(d)
    assert len(fresh) == 1, f'expected 1 stored copy, got {len(fresh)}'
    print('ok  retry after lost ACKs reuses seq -> base stores the batch exactly once')


def test_lossy_link_never_corrupts():
    good = fail = 0
    for seed in range(40):
        ok, all_d, fresh = run_chain(0.4, 0.4, RECS[:8], seed=seed)
        assert len(fresh) <= 1
        if ok:
            assert len(fresh) == 1 and len(fresh[0].records) == 8
            good += 1
        else:
            fail += 1
    print(f'ok  40 runs at 40% loss/leg: {good} acked, {fail} reported FAILED, never a corrupt or double-counted batch')


if __name__ == '__main__':
    test_pack_roundtrip()
    test_crc_and_framing()
    test_size_limits()
    test_clean_link()
    test_lost_acks_are_deduped()
    test_dead_link()
    test_chunking()
    test_retry_after_lost_ack_is_idempotent()
    test_lossy_link_never_corrupts()
    print('\nALL TESTS PASSED')
