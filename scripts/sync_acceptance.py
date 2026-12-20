"""Compare the v1.2 checklist with the PDF form. Use --write to sync from Markdown."""
import argparse
import re
from pathlib import Path

import pymupdf

DOCS = Path(__file__).resolve().parents[1] / "docs"
MD = DOCS / "EdgeSense_Acceptance_v1.2.md"
FAULT = {"雜訊": "Noise", "凍結": "Freeze", "漂移": "Drift", "漏幀": "Drop"}
HARDWARE = {
    "STM32 開發板": "board", "USB 資料線": "usb", "RJ45 網路線": "ethernet",
    "主機 1 台": "pi5", "電源 1 組": "psu", "散熱 1 組": "cooling",
    "儲存媒體 1 份": "storage", "區網與線材": "lan", "串列資料線": "vcp",
    "觸控螢幕": "hmi_panel", "公母杜邦線": "hmi_mf", "公公杜邦線": "hmi_mm",
    "免焊麵包板": "hmi_breadboard", "萬用表": "hmi_meter", "USB 電流表": "hmi_usb_meter",
}


def checklist(text):
    states = {}
    mode = None
    for line in text.splitlines():
        if line.startswith("## 模式 B"):
            mode = "ModeB"
        elif line.startswith("## 模式 C"):
            mode = "F1b"
        if task := re.match(r"^- \[([ xX])\] \*\*([A-Z0-9-]+)\s", line):
            mark, name = task.groups()
        elif trial := re.match(r"^- \[([ xX])\] (\S+)\s+第 (\d+) 輪", line):
            mark, fault, number = trial.groups()
            name = f"{mode}_{FAULT[fault]}_{number}"
        elif item := re.match(r"^\| ([☑□]) \| ([^|<]+)", line):
            mark, label = item.groups()
            name = "BOM_" + HARDWARE[label.strip()]
        else:
            continue
        if name in states:
            raise ValueError(f"Duplicate Markdown entry: {name}")
        states[name] = "/Yes" if mark in ("x", "X", "☑") else "/Off"
    return states


def sync(md, write=False):
    expected = checklist(md.read_text(encoding="utf-8"))
    with pymupdf.open(md.with_suffix(".pdf")) as doc:
        fields = {}
        for page in doc:
            for widget in page.widgets(types=[pymupdf.PDF_WIDGET_TYPE_CHECKBOX]):
                name = widget.field_name
                if name in fields or widget.on_state() != "Yes":
                    raise ValueError(f"Unexpected PDF checkbox: {name}")
                fields[name] = widget.xref
        if fields.keys() != expected.keys():
            raise ValueError(f"Unmatched fields: {sorted(fields.keys() ^ expected.keys())}")
        # Keep existing fonts, links, form controls and the original checkmark artwork.
        changes = [name for name, xref in fields.items()
                   if any(doc.xref_get_key(xref, key)[1] != expected[name] for key in ("V", "AS"))]
        if changes and not write:
            raise SystemExit("Checkbox mismatch: " + ", ".join(changes))
        if changes:
            for name in changes:
                for key in ("V", "AS"):
                    doc.xref_set_key(fields[name], key, expected[name])
            doc.saveIncr()
            print("Updated " + ", ".join(changes))
    if changes:
        return sync(md)
    print(f"All {len(fields)} checkboxes match ({list(expected.values()).count('/Yes')} checked).")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true", help="apply Markdown checks to the PDF")
    sync(MD, parser.parse_args().write)
