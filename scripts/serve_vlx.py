"""Run the pinned VLX-Decide server on loopback in its own CUDA environment."""
import argparse
import hashlib
import json
import os
import sys
from pathlib import Path

from models.systemone import MODELS, VLX


def verify_runtime(root):
    manifest = (root / "MODEL_MANIFEST.json").read_bytes()
    if hashlib.sha256(manifest).hexdigest() != MODELS[VLX]:
        raise ValueError("unexpected VLX manifest")
    # Check the inference code before importing it. The server verifies all weights at startup.
    for name, digest in json.loads(manifest)["files_sha256"].items():
        if name.endswith(".py") and hashlib.sha256((root / name).read_bytes()).hexdigest() != digest:
            raise ValueError(f"unexpected VLX code: {name}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    args = parser.parse_args()
    root = args.root.resolve()
    verify_runtime(root)
    os.environ.update(HF_HUB_OFFLINE="1", VLX_ATTN_IMPL="sdpa")
    os.execv(sys.executable, [sys.executable, str(root / "vlx_decide_server.py"),
                              "--model", str(root), "--name", f"{VLX}@{MODELS[VLX]}",
                              "--verify", "full", "--host", "127.0.0.1", "--port", "11435"])
