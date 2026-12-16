"""EdgeSense UART v1. All fields, including the trailing CRC, are little endian."""

import struct
import zlib

CHANNELS = {"PS1": 100, "PS2": 100, "EPS1": 100, "FS1": 10, "TS1": 1, "VS1": 1}
SECONDS = 60
HEADER = struct.Struct("<2sBBIIHH")
PAYLOAD = struct.Struct("<312f")
CRC = struct.Struct("<I")
SIZE = HEADER.size + PAYLOAD.size + CRC.size


def encode(run: int, cycle: int, sec: int, values) -> bytes:
    if not 0 <= sec < SECONDS:
        raise ValueError(f"invalid second {sec}")
    header = HEADER.pack(b"ES", 1, sec, run, cycle, PAYLOAD.size, 0)
    body = header + PAYLOAD.pack(*values)
    return body + CRC.pack(zlib.crc32(body))


def flip_bit(frame: bytes) -> bytes:
    damaged = bytearray(frame)
    damaged[HEADER.size] ^= 1
    return bytes(damaged)


def vectors() -> tuple[bytes, bytes]:
    values = [i for i, count in enumerate(CHANNELS.values(), 1) for _ in range(count)]
    golden = encode(1, 1, 0, values)
    if SIZE != 1268 or golden[-4:] != bytes.fromhex("f3 1f d9 88"):
        raise ValueError("UART v1 reference mismatch")
    return golden, flip_bit(golden)
