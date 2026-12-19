"""S2 contract shared by the reference generator and the serial verifier."""

from .uart import CHANNELS

RUN = 2  # Extend the frozen Phase 1 UCI fixture, never a live replay ID.
CYCLES = range(1, 31)
FIELDS = [f"{name}_{stat}" for name in CHANNELS for stat in ("mean", "std", "min", "max")]
TOLERANCE = 0.0001
