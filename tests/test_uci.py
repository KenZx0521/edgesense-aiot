import json
from zipfile import ZipFile

import pytest

from replay import uci, uart


def sample(path, change=None, label="2"):
    with ZipFile(path, "w") as data:
        for channel, rate in uart.CHANNELS.items():
            rows = ["\t".join(str(i + offset) for i in range(60 * rate))
                    for offset in (0, 10000)]
            if change:
                change(channel, rows)
            data.writestr(channel + ".txt", "\n".join(rows) + "\n")
        data.writestr("profile.txt", f"3\t100\t{label}\t130\t1\n3\t100\t0\t130\t1\n")


def test_two_cycles_reassemble_in_source_order(tmp_path):
    path = tmp_path / "uci.zip"
    sample(path)
    uci.prepare(path, tmp_path, run=73, rows=2)
    stream = (tmp_path / "replay.bin").read_bytes()
    assert len(stream) == 120 * 1268
    for n in range(120):
        frame = stream[n * 1268:(n + 1) * 1268]
        cycle, sec = divmod(n, 60)
        assert uart.HEADER.unpack_from(frame)[3:5] == (73, cycle + 1)
        assert frame[3] == sec
        expected = [10000 * cycle + rate * sec + i
                    for rate in (100, 100, 100, 10, 1, 1) for i in range(rate)]
        assert list(uart.PAYLOAD.unpack_from(frame, 16)) == expected
    assert (tmp_path / "labels.csv").read_text().splitlines()[1:] == ["1,2,1", "2,0,1"]


@pytest.mark.parametrize("fault,where", [
    (lambda rows: rows.pop(), "row 2"),
    (lambda rows: rows.append(rows[0]), "row 3"),
    (lambda rows: rows.__setitem__(0, rows[0].replace("4\t", "nan\t", 1)), "row 1 col 5"),
    (lambda rows: rows.__setitem__(1, rows[1].replace("10001", "")), "row 2 col 2"),
    (lambda rows: rows.__setitem__(1, "1\t2"), "row 2"),
])
def test_invalid_cycle_aborts_batch(tmp_path, fault, where):
    path = tmp_path / "uci.zip"
    sample(path, lambda name, rows: fault(rows) if name == "TS1" else None)
    with pytest.raises(ValueError, match="TS1.txt " + where):
        uci.prepare(path, tmp_path, run=73, rows=2)
    assert not (tmp_path / "replay.bin").exists()
    assert where in json.loads((tmp_path / "audit.json").read_text())["errors"][0]


@pytest.mark.parametrize("label", ["3", "inf", ""])
def test_invalid_leakage_label(tmp_path, label):
    path = tmp_path / "uci.zip"
    sample(path, label=label)
    with pytest.raises(ValueError, match="profile.txt row 1 col 3"):
        uci.prepare(path, tmp_path, run=73, rows=2)
    assert not (tmp_path / "labels.csv").exists()
