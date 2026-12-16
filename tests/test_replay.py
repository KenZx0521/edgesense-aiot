import struct
import zlib
from pathlib import Path

from replay import uart


def test_appendix_a_vectors():
    good, bad = uart.vectors()
    vectors = Path(__file__).parent / "vectors"
    assert (vectors / "golden.bin").read_bytes() == good
    assert (vectors / "bad_crc.bin").read_bytes() == bad
    assert len(good) == len(bad) == 1268
    assert good[:16] == bytes.fromhex("45 53 01 00 01 00 00 00 01 00 00 00 e0 04 00 00")
    assert good[-4:] == bad[-4:] == bytes.fromhex("f3 1f d9 88")
    assert zlib.crc32(good[:-4]) == 0x88D91FF3
    assert zlib.crc32(bad[:-4]) != 0x88D91FF3
    assert bad == good[:16] + b"\x01" + good[17:]
    expected = (1.,) * 100 + (2.,) * 100 + (3.,) * 100 + (4.,) * 10 + (5., 6.)
    assert struct.unpack_from("<312f", good, 16) == expected
