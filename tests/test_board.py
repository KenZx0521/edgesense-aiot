import csv
import os
import pty
import threading
import zlib

import pytest

from replay import board, metrics, uart


@pytest.mark.parametrize("fault", ["none", "version", "value", "crc"])
def test_binary_vcp_receipt(tmp_path, fault):
    frame, _ = uart.vectors()
    expected = b"ER0123456789abcdef" + frame
    reply = bytearray(expected)
    if fault != "none":
        reply[{"version": 2, "value": 34, "crc": -1}[fault]] ^= 1
    master, slave = pty.openpty()
    sent = bytearray()

    def device():
        while len(sent) < 1268:
            sent.extend(os.read(master, 1268 - len(sent)))
        os.write(master, reply[:7])
        os.write(master, reply[7:])

    thread = threading.Thread(target=device, daemon=True)
    thread.start()
    try:
        if fault == "none":
            board.first_frame(os.ttyname(slave), expected, tmp_path)
        else:
            with pytest.raises(ValueError, match="mismatch"):
                board.first_frame(os.ttyname(slave), expected, tmp_path)
        thread.join(1)
        assert sent == frame
        assert (tmp_path / "received.bin").read_bytes() == reply
    finally:
        os.close(slave)
        os.close(master)


def test_replay_sends_original_frames_at_one_hz(tmp_path):
    master, slave = pty.openpty()
    frames = [uart.encode(32, 7, sec, [sec] * 312) for sec in range(2)]
    (tmp_path / "replay.bin").write_bytes(b"".join(frames))
    prefix = b"ER0123456789abcdef"
    sent = bytearray()

    def device():
        for index, frame in enumerate(frames):
            while len(sent) < (index + 1) * 1268:
                sent.extend(os.read(master, 1268))
            raw = bytearray(metrics.TRAILER)
            metrics.COUNTERS.pack_into(raw, 0, index+1, 1000, 480000000, 300, 1, 0, 0, index+1, 0, 0, 1)
            raw[-4:] = uart.CRC.pack(zlib.crc32(raw[:-4]))
            os.write(master, prefix + frame + raw)

    thread = threading.Thread(target=device, daemon=True)
    thread.start()
    try:
        board.replay(os.ttyname(slave), prefix, tmp_path)
        thread.join(1)
        assert sent == b"".join(frames)
        with (tmp_path / "timing.csv").open() as f:
            first, second = csv.DictReader(f)
        assert first["sec"] == "0" and second["sec"] == "1"
        assert float(second["sent_s"]) >= 1
    finally:
        os.close(slave)
        os.close(master)
