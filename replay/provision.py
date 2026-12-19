"""Fresh lab-only credentials shared by a single firmware build and its broker."""

import ipaddress
import secrets
import sys
from pathlib import Path

DEVICE = "h753zi"
ROOT = f"edgesense/v1/{DEVICE}/"


def provision(out, address):
    ip = ipaddress.IPv4Address(address)
    if not any(ip in ipaddress.IPv4Network(cidr)
               for cidr in ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16")):
        raise ValueError("expected a private LAN IPv4 address")
    passwords = {user: secrets.token_hex(24) for user in (DEVICE, "observer", "controller")}
    with (out / "passwords").open("x") as f:
        print(*passwords.values(), sep="\n", file=f)
    (out / "mqtt_config.h").write_text(
        f'#define ES_DEVICE "{DEVICE}"\n#define ES_BROKER "{ip}"\n'
        f'#define ES_PASSWORD "{passwords[DEVICE]}"\n')
    (out / "broker.ip").write_text(str(ip) + "\n")


if __name__ == "__main__":
    provision(Path(sys.argv[1]), sys.argv[2])
