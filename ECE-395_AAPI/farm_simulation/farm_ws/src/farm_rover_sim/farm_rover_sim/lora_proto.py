"""Shared packet format and serial framing for the AAPI LoRa link.

Used by: the rover Pi bridge, the base laptop bridge, and the test tools.
Pure Python (no ROS, no pyserial import) so it can be unit tested anywhere.

LoRa packet (what goes over the air), little-endian:
    header : node_id u8 | seq u16 | count u8                 (4 bytes)
    record : tag_id u8 | x u8 | y u8 | moisture*100 u16 |
             temp_f*100 u16 | plant_idx u8                   (8 bytes each)

Host <-> ESP32 serial frame:
    0x7E | len u8 | payload (len bytes) | crc16-CCITT (u16, little-endian)
"""
import struct

PLANTS = ['🌽', '🍅', '🥬', '🥕', '🍓', '🍆', '🥦', '🌶️', '🥔', '🥀', '🌱']

HDR = '<BHB'
REC = '<BBBHHB'
HDR_SIZE = struct.calcsize(HDR)   # 4
REC_SIZE = struct.calcsize(REC)   # 8

# 4 + 12*8 = 100 bytes: keeps airtime short (< 400 ms at SF7/BW125).
MAX_PER_PKT = 12

FRAME_START = 0x7E
ACK_MAGIC = 0xAC   # first byte of a LoRa ACK; node_ids must not be 0xAC


def crc16(data, crc=0xFFFF):
    for b in data:
        crc ^= b << 8
        for _ in range(8):
            if crc & 0x8000:
                crc = ((crc << 1) ^ 0x1021) & 0xFFFF
            else:
                crc = (crc << 1) & 0xFFFF
    return crc


def pack_records(node_id, seq, records):
    if not 1 <= node_id <= 200:
        raise ValueError('node_id must be 1..200')
    if len(records) > MAX_PER_PKT:
        raise ValueError(f'max {MAX_PER_PKT} records per packet')
    out = struct.pack(HDR, node_id, seq & 0xFFFF, len(records))
    for r in records:
        emoji = r.get('plant_emoji', '🌱')
        idx = PLANTS.index(emoji) if emoji in PLANTS else len(PLANTS) - 1
        out += struct.pack(
            REC,
            int(r['tag_id']), int(r['x']), int(r['y']),
            int(round(r['soil_moisture_pct'] * 100)),
            int(round(r['temperature_f'] * 100)),
            idx,
        )
    return out


def unpack_records(data):
    """Returns (node_id, seq, records, tail). tail = any trailing bytes
    (the base ESP32 appends RSSI and SNR as two signed bytes)."""
    if len(data) < HDR_SIZE:
        raise ValueError('packet shorter than header')
    node_id, seq, count = struct.unpack_from(HDR, data, 0)
    off = HDR_SIZE
    if off + count * REC_SIZE > len(data):
        raise ValueError('packet shorter than its record count')
    recs = []
    for _ in range(count):
        tag, x, y, m, t, p = struct.unpack_from(REC, data, off)
        off += REC_SIZE
        recs.append({
            'tag_id': tag, 'x': x, 'y': y,
            'soil_moisture_pct': m / 100.0,
            'temperature_f': t / 100.0,
            'plant_emoji': PLANTS[min(p, len(PLANTS) - 1)],
        })
    return node_id, seq, recs, data[off:]


def write_frame(ser, payload):
    if len(payload) > 255:
        raise ValueError('frame payload > 255 bytes')
    ser.write(bytes([FRAME_START, len(payload)]) + bytes(payload)
              + struct.pack('<H', crc16(payload)))


def read_frame(ser):
    """Blocking read (honours ser.timeout). Returns payload bytes or None."""
    while True:
        b = ser.read(1)
        if not b:
            return None
        if b[0] != FRAME_START:
            continue
        n = ser.read(1)
        if not n:
            return None
        body = ser.read(n[0] + 2)
        if len(body) < n[0] + 2:
            return None
        payload = body[:-2]
        if crc16(payload) == struct.unpack('<H', body[-2:])[0]:
            return payload
        # CRC failed: keep scanning for the next start byte
