import csv
import hashlib
import json
import zlib

import pytest

from replay import h1, metrics, uart


def fixture(batch, name, manifest, data):
    (batch / name).write_bytes(data)
    (batch / manifest).write_text(f"{hashlib.sha256(data).hexdigest()}  {name}\n")


@pytest.fixture
def capture(tmp_path, monkeypatch):
    dest = tmp_path / "3"
    dest.mkdir()
    version = "0123456789abcdef"
    (tmp_path / "version.txt").write_text(version)
    (dest / "device.json").write_text(json.dumps({"version": version, "board": "nucleo_h753zi"}))
    monkeypatch.setattr(h1, "memory_regions", lambda batch: {})
    source = b"".join(uart.encode(2, i // 60 + 1, i % 60, [1.] * 312) for i in range(1800))
    fixture(tmp_path, "features.bin", "fixtures.sha256", source)
    reference = [",".join(["cycle_id", *h1.FIELDS])]
    reference.extend(str(i) + ",1,0,1,1" * 6 for i in range(1, 31))
    fixture(tmp_path, "features_reference.csv", "features.sha256", "\n".join(reference).encode())
    frames = list(metrics.live_frames(source, 3))
    (dest / "replay.bin").write_bytes(b"".join(frames))
    with (dest / "timing.csv").open("w", newline="") as f, (dest / "received.bin").open("wb") as out:
        writer = csv.writer(f)
        writer.writerow("run_id cycle_id sec scheduled_s sent_s match received_s".split())
        for i, frame in enumerate(frames):
            sec = i % 60
            writer.writerow([3, i // 60 + 1, sec, i, i, True, i + .25])
            raw = bytearray(metrics.TRAILER)
            metrics.COUNTERS.pack_into(raw, 0, i+1, 1000*i, 480000000, 480*(i+1),
                                       12, 0, 0, sec+1, sec == 59, 196608, 2)
            for j, name in enumerate([b"main", b"idle"]):
                metrics.STACK.pack_into(raw, metrics.COUNTERS.size+j*24, name, 512, 128)
            if sec == 59:
                metrics.FEATURES.pack_into(raw, -100, *([1, 0, 1, 1] * 6))
            raw[-4:] = uart.CRC.pack(zlib.crc32(raw[:-4]))
            out.write(b"ER" + version.encode() + frame + raw)
    return dest


def test_full_capture(capture):
    report = h1.verify(capture.parent, capture)
    assert report["features"] == 720 and report["cycles"] == 30
    assert report["p50_us"] == 900 and report["p95_us"] == 1710
    assert report["board_fps"] == 1 and report["host_fps"] == 1
    assert report["stacks"]["idle"]["free"] == 128


@pytest.mark.parametrize("fault", ["short", "crc", "reset", "overflow", "stack", "feature", "late"])
def test_reject_invalid_measurements(capture, fault):
    path = capture / "received.bin"
    data = bytearray(path.read_bytes())
    if fault == "short":
        data.pop()
    elif fault == "late":
        timing = capture / "timing.csv"
        timing.write_text(timing.read_text().replace("True,0.25", "True,1.25"))
    elif fault == "crc":
        data[-1] ^= 1
    else:
        raw = data[-metrics.TRAILER:]
        offset = {"reset": 0, "overflow": 20, "stack": 44+20, "feature": -100}[fault]
        uart.CRC.pack_into(raw, offset, 1 if fault == "overflow" else 0)
        raw[-4:] = uart.CRC.pack(zlib.crc32(raw[:-4]))
        data[-metrics.TRAILER:] = raw
    path.write_bytes(data)
    with pytest.raises(ValueError):
        h1.verify(capture.parent, capture)
