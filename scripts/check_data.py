"""P0-01. Verify the unmodified UCI archive without extracting the training data."""

import hashlib
import json
import os
import shutil
import sys
import tempfile
import zipfile
from datetime import UTC, datetime
from pathlib import Path
from urllib.request import urlopen

URL = "https://archive.ics.uci.edu/static/public/447/condition+monitoring+of+hydraulic+systems.zip"
SHA256 = "24128aad2ee45eea7e6b63ebbd9992cdf25d0483a2cebefbfc13bc69079af1f2"


def verify(path: Path) -> str:
    with path.open("rb") as stream:
        digest = hashlib.file_digest(stream, "sha256").hexdigest()
    if digest != SHA256:
        raise ValueError(f"{path}: expected {SHA256}, got {digest}")
    with zipfile.ZipFile(path) as archive:
        bad = archive.testzip()
        if not archive.namelist() or bad:
            raise ValueError(f"Invalid ZIP member in {path}: {bad}")
    return digest


def main():
    if sys.version_info[:2] != (3, 12):
        raise RuntimeError("Phase 0 requires Python 3.12")
    raw = Path("data/raw")
    raw.mkdir(exist_ok=True, parents=True)
    archive = raw / "uci.zip"
    timestamp = raw / "downloaded-at.txt"
    if not archive.exists():
        with tempfile.NamedTemporaryFile(dir=raw, delete=False) as tmp:
            pending = Path(tmp.name)
            try:
                with urlopen(URL, timeout=120) as response:
                    shutil.copyfileobj(response, tmp)
                tmp.flush()
                verify(pending)
                pending.replace(archive)
                timestamp.write_text(datetime.now(UTC).isoformat() + "\n")
            finally:
                pending.unlink(missing_ok=True)

    digest = verify(archive)
    evidence = Path(os.environ["OUT"])
    (evidence / "uci.sha256").write_text(f"{digest}  {archive}\n")
    metadata = {
        "source": URL,
        "authors": "Helwig, Pignanelli, Schütze (2015)",
        "doi": "10.24432/C5CW21",
        "license": "CC BY 4.0 https://creativecommons.org/licenses/by/4.0/",
        "downloaded_at": timestamp.read_text().strip() if timestamp.exists() else None,
        "verified_at": datetime.now(UTC).isoformat(),
        "sha256": digest,
    }
    (evidence / "uci.json").write_text(json.dumps(metadata, indent=2) + "\n")
    print(f"ZIP OK {digest}")


if __name__ == "__main__":
    main()
