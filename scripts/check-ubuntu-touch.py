#!/usr/bin/env python3
"""Compare live fixture_touch stdout on GNOME Wayland and XWayland.

Save the default replay as wayland.json and xwayland.json, and additional
replays as wayland-<study>.json and xwayland-<study>.json. Run from a checkout
containing evidence/interaction. These logical reports cannot identify the
compositor, prove physical touch delivery or measure frame presentation.
"""
import argparse
import hashlib
import json
import math
from pathlib import Path
import re


REFERENCES = Path(__file__).resolve().parents[1] / "evidence/interaction"
STUDIES = ("splits", "nested", "menu", "navigation", "table", "targets", "rows", "edit")
CLIENTS = ("wayland", "xwayland")


def unique_fields(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"duplicate field {key!r}")
        result[key] = value
    return result


def read(path, capture=None):
    data = path.read_bytes()
    if capture is not None and hashlib.sha256(data).hexdigest() != capture.get("sha256"):
        raise ValueError(f"{path.name} SHA-256 differs from session.json")
    try:
        return json.loads(data.decode("utf-8"), object_pairs_hook=unique_fields)
    except ValueError as error:
        raise ValueError(f"{path.name} invalid JSON ({error})") from error


def compare(actual, expected, path):
    # Python otherwise equates true with 1 and false with 0 in callback arrays.
    if type(actual) is not type(expected):
        raise ValueError(f"{path} expected {type(expected).__name__}, got {type(actual).__name__}")
    if isinstance(expected, dict):
        if actual.keys() != expected.keys():
            raise ValueError(f"{path} differing fields {sorted(actual.keys() ^ expected.keys())}")
        for key in expected:
            compare(actual[key], expected[key], f"{path}.{key}")
    elif isinstance(expected, list):
        if len(actual) != len(expected):
            raise ValueError(f"{path} expected {len(expected)} entries, got {len(actual)}")
        for index, item in enumerate(expected):
            compare(actual[index], item, f"{path}[{index}]")
    elif actual != expected:
        raise ValueError(f"{path} expected {expected!r}, got {actual!r}")


def filename(study, client):
    return client + ("" if study == "splits" else "-" + study) + ".json"


def valid_scale(scale):
    return type(scale) in (int, float) and 0 < scale < math.inf


def session_records(directory, require_all, binary):
    data = read(directory / "session.json")
    if not isinstance(data, dict) or data.get("failures") != []:
        raise ValueError("expected a session with an empty failures list")
    fields = ("system", "kernel", "machine", "desktop", "session", "binarySha256")
    if not all(isinstance(data.get(k), str) and data[k].strip() for k in fields):
        raise ValueError("missing session metadata")
    if (not data["system"].startswith("Ubuntu ") or data["machine"] != "aarch64"
            or "GNOME" not in data["desktop"].split(":") or data["session"] != "wayland"):
        raise ValueError("expected an Ubuntu ARM64 GNOME Wayland session")
    if not re.fullmatch("[0-9a-f]{64}", data["binarySha256"]):
        raise ValueError("invalid binarySha256")
    if binary is not None and hashlib.sha256(binary.read_bytes()).hexdigest() != data["binarySha256"]:
        raise ValueError("fixture executable differs from binarySha256")

    studies = data.get("studies")
    if (not isinstance(studies, list) or not studies or any(s not in STUDIES for s in studies)
            or len(studies) != len(set(studies)) or (require_all and set(studies) != set(STUDIES))):
        raise ValueError("missing, duplicate or unexpected session studies")
    expected = {filename(s, client): client for s in studies for client in CLIENTS}
    if not isinstance(data.get("captures"), list):
        raise ValueError("missing session captures")
    records = {}
    metadata = {k: data[k] for k in fields}
    for item in data["captures"]:
        name = item.get("file") if isinstance(item, dict) else None
        if not isinstance(name, str) or name not in expected or name in records:
            raise ValueError(f"unexpected or duplicate session capture {name!r}")
        if item.get("client") != expected[name] or not valid_scale(item.get("scale")):
            raise ValueError(f"{name} invalid client or scale in session.json")
        adapter, graphics = item.get("adapter"), item.get("graphics")
        if not isinstance(adapter, str) or not adapter.strip() or graphics not in ("Vulkan", "Gl"):
            raise ValueError(f"{name} invalid adapter or graphics backend")
        # Accept either full stderr or only the adapter lines retained in an archive.
        log = (directory / name).with_suffix(".log")
        selected = set(re.findall(r'Selected GPU adapter: "(.+)" \((\w+)\)', log.read_text(encoding="utf-8")))
        if selected != {(adapter, graphics)}:
            raise ValueError(f"{log.name} selected adapter differs from session.json")
        if (metadata.setdefault("adapter", adapter) != adapter
                or metadata.setdefault("graphics", graphics) != graphics):
            raise ValueError(f"{name} adapter changed during the session")
        if graphics != "Vulkan" or not adapter.lower().startswith("llvmpipe"):
            raise ValueError(f"{name} expected Mesa llvmpipe through Vulkan")
        records[name] = item
    if records.keys() != expected.keys():
        raise ValueError(f"missing session captures {sorted(expected.keys() - records.keys())}")
    for client in CLIENTS:
        for path in directory.glob(f"{client}*.json"):
            if path.name not in expected:
                raise ValueError(f"unlisted capture {path.name}")
    return studies, records, metadata


def ubuntu_edit_reference(reference):
    # Zero-based fixture_touch/edit.rs "partial" samples, then the "break"
    # and "through" samples in edit/geometry.rs. The three measured offsets
    # affect selection strings only. Keep the original events and IME marks.
    differences = []
    for kind, steps, debian, ubuntu in (
        ("partial", [156, 160, 167], "title 0 55", "title 0 57"),
        ("partial", [158], "title 0 25", "title 0 24"),
        ("break", [*range(242, 252), 254, 255], "route 48 48", "route 54 54"),
        ("through", [253], "route 0 48", "route 0 54"),
    ):
        for step in steps:
            sample = reference["samples"][step]
            compare(sample[1], debian, f"Debian edit reference samples[{step}][1]")
            sample[1] = ubuntu
        differences.append(dict(kind=kind, steps=steps, debian=debian, ubuntu=ubuntu))
    return dict(changedSamples=sum(len(d["steps"]) for d in differences), selections=differences)


def check(directory, require_all=False, session=False, binary=None, ubuntu_fonts=False):
    studies, records, metadata = STUDIES, {}, None
    if session:
        studies, records, metadata = session_records(directory, require_all, binary)
    elif binary is not None:
        raise ValueError("--binary requires --session")
    if ubuntu_fonts and (not session or "edit" not in studies):
        raise ValueError("--ubuntu-fonts requires --session with the edit study")
    scales = {}
    results = {}
    for study in studies:
        files = {client: directory / filename(study, client) for client in CLIENTS}
        if not session and study != "splits" and not require_all and not any(p.exists() for p in files.values()):
            continue
        reports = {}
        for backend, path in files.items():
            capture = records.get(path.name)
            report = read(path, capture)
            scale = report.pop("scale", None) if isinstance(report, dict) else None
            if not valid_scale(scale):
                raise ValueError(f"{path.name} missing or invalid scale")
            if capture is not None and scale != capture["scale"]:
                raise ValueError(f"{path.name} scale differs from session.json")
            if scale != scales.setdefault(backend, scale):
                raise ValueError(f"{path.name} scale differs from {backend}.json")
            reports[backend] = report

        # As in compare-touch-x11, use logical coordinates from the 1×
        # Wayland replay. Compare the clients directly even in the font study.
        reference = read(REFERENCES / study / "linux/wayland-touch.json")["scales"]["1"]
        reference.pop("scale")
        font_differences = ubuntu_edit_reference(reference) if ubuntu_fonts and study == "edit" else None
        report = reports["wayland"]
        compare(report, reference, files["wayland"].name)
        compare(reports["xwayland"], report, files["xwayland"].name)
        if study == "splits":
            slider = report["slider"]
            results[study] = dict(
                frames=report["frames"], taps=report["taps"],
                switchChanges=len(report["switch_changes"]), switchFinal=report["switch_changes"][-1],
                sliderChanges=len(slider["changes"]), sliderFinal=slider["value"],
                sliderEdits=slider["editing"].count(True), editingFinal=slider["editing"][-1],
                scrollDeltas=len(report["scroll_deltas"]), layoutWidths=len(report["layout_change_widths"]),
                splitCommits=len(report["commits"]), sizes=report["sizes"],
                dates=len(report["dates"]), sessions=len(report["sessions"]),
            )
        else:
            results[study] = {key: len(value) if isinstance(value, list) else value
                              for key, value in report.items() if key != "fields"}
            if font_differences:
                results[study]["ubuntuFonts"] = font_differences
    summary = dict(status="passed", scales=scales, studies=results, reports=2 * len(results))
    if metadata is not None:
        summary["session"] = dict(metadata, binaryChecked=binary is not None)
    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--require-all", action="store_true",
                        help="require both captures for every study (" + ", ".join(STUDIES) + ")")
    parser.add_argument("--session", action="store_true",
                        help="require session.json, the requested pairs, their hashes and matching adapter logs")
    parser.add_argument("--binary", type=Path, help="also verify the original fixture executable with --session")
    parser.add_argument("--ubuntu-fonts", action="store_true",
                        help="require the measured Ubuntu clip and soft-wrap offsets at 17 edit steps with --session")
    args = parser.parse_args()
    try:
        print(json.dumps(check(args.directory, args.require_all, args.session, args.binary, args.ubuntu_fonts), indent=2))
    except (OSError, ValueError, KeyError) as error:
        raise SystemExit(f"Touch replay failed — {error}") from error


if __name__ == "__main__":
    main()
