import zlib

from replay import fixtures, uart


def test_four_single_faults_have_the_same_clean_next_cycle():
    frames = [uart.encode(2, cycle, sec, [sec] * 312)
              for cycle in (1, 2) for sec in range(60)]
    cases = fixtures.cases(b"".join(frames))
    assert set(cases) == {"gap", "duplicate", "second", "crc"}
    for name, (wire, card) in cases.items():
        assert wire.startswith(b"".join(frames[:24]))
        assert wire.endswith(b"".join(frames[25:]))
        assert card["next_unique"] == 60
        assert card["unique"] == (60 if name == "duplicate" else 59)
        middle = wire[24 * 1268:-95 * 1268]
        if name == "gap":
            assert not middle
        elif name == "duplicate":
            assert middle == frames[24] * 2
        elif name == "second":
            assert middle[3] == 60
            assert zlib.crc32(middle[:-4]) == int.from_bytes(middle[-4:], "little")
        else:
            assert middle == uart.flip_bit(frames[24])
