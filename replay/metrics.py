"""Live H753ZI diagnostics appended to ER receipts for run IDs >= 3."""

import struct
import zlib

from .uart import CRC, HEADER, SIZE

COUNTERS = struct.Struct("<11I")
STACK = struct.Struct("<16sII")
FEATURES = struct.Struct("<24f")
TRAILER = COUNTERS.size + 6 * STACK.size + FEATURES.size + CRC.size


def decode(raw):
    if len(raw) != TRAILER or zlib.crc32(raw[:-4]) != CRC.unpack(raw[-4:])[0]:
        raise ValueError("invalid measurement length or CRC")
    counters = COUNTERS.unpack_from(raw)
    if not 1 <= counters[-1] <= 6:
        raise ValueError("invalid thread count")
    stacks = [STACK.unpack_from(raw, COUNTERS.size + i * STACK.size)
              for i in range(counters[-1])]
    return counters, stacks, FEATURES.unpack_from(raw, TRAILER - CRC.size - FEATURES.size)


def live_frames(source, run):
    """Keep the frozen S2 payload and cycle IDs. Only run and CRC change."""
    if len(source) != 1800 * SIZE:
        raise ValueError("expected 1800 S2 frames")
    for i in range(1800):
        frame = bytearray(source[i * SIZE:(i + 1) * SIZE])
        if (HEADER.unpack_from(frame) != (b"ES", 1, i % 60, 2, i // 60 + 1, 1248, 0)
                or CRC.unpack(frame[-4:])[0] != zlib.crc32(frame[:-4])):
            raise ValueError(f"invalid S2 frame {i}")
        struct.pack_into("<I", frame, 4, run)
        frame[-4:] = CRC.pack(zlib.crc32(frame[:-4]))
        yield frame
