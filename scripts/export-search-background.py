#!/usr/bin/env python3
"""Export lossless iPhone search strips after validating the original XCTest geometry."""
import argparse
import importlib.util
import json
from pathlib import Path
import re
from tempfile import TemporaryDirectory

from PIL import Image


def export(folder, destination):
    reference = Path(__file__).resolve().parents[1] / "evidence/interaction/convergence/search-apple"
    expected = json.loads((reference / "phone.json").read_text())
    source = (folder / "SearchTabs.swift").read_text()
    values = re.findall(r"(?:red|green|blue): (\d+)/255\.0", source)
    if len(values) != 3:
        raise ValueError("Capture with scripts/capture-search-tabs iPhone-17 NEW_FOLDER RRGGBB")
    rgb = bytes(map(int, values))

    # Reuse the geometry and crop checks without rewriting the canonical sheet.
    spec = importlib.util.spec_from_file_location("search_tabs", Path(__file__).with_name("check-search-tabs.py"))
    grader = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(grader)
    with TemporaryDirectory() as tmp:
        grader.OUT = Path(tmp)
        grader.record_layout(folder, "phone")
        layout = json.loads((grader.OUT / "phone.json").read_text())
        if list(layout) != list(expected) or layout != expected:
            raise ValueError(f"Search controls moved on #{rgb.hex()} — inspect {folder}/run.log")
        output = destination / rgb.hex()
        output.mkdir(parents=True, exist_ok=True)
        with Image.open(grader.OUT / "phone.webp") as sheet:
            for index, stage in enumerate(layout):
                strip = sheet.crop((0, index*288, 1206, (index+1)*288))
                # Check an unobstructed point above the control, before any keyboard chrome.
                if any(abs(a-b) > 1 for a, b in zip(strip.getpixel((0, 0)), rgb)):
                    raise ValueError(f"Unexpected {stage} backdrop {strip.getpixel((0, 0))}")
                path = output / f"{stage}.webp"
                strip.save(path, lossless=True)
                with Image.open(path) as saved:
                    if saved.size != (1206, 288) or saved.tobytes() != strip.tobytes():
                        raise ValueError(f"Lossless round trip failed for {path}")
                print(path)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("capture", type=Path)
    parser.add_argument("destination", type=Path)
    args = parser.parse_args()
    export(args.capture, args.destination)
