#!/usr/bin/env python3
"""Compare packaged Help Book topics on macOS, or regrade the saved AX observations."""
import argparse
import hashlib
import json
from pathlib import Path
import plistlib
import re
import shutil
import subprocess
import tempfile
import time
import uuid


ROOT = Path(__file__).resolve().parents[1]
REFERENCE = ROOT / "reference/interaction"
ARCHIVE = ROOT / "evidence/verification/help-routing/book/results.json"
PAGES = {
    "index": ("Almanac Guide", "Select a topic."),
    "arrival": ("Almanac arrival", "Choose a travel date."),
    "session": ("Almanac session", "Choose a session duration."),
}
PROFILES = ("swiftui", "desktop", "touch")


def bundle(root, executable):
    # Every fixture gets a new book identifier, even on repeat runs. A stale
    # system index cannot supply a page missing from the current bundle.
    app = root / "Almanac.app"
    identifier = "org.cloakyard.glassloom.replay." + uuid.uuid4().hex
    book_id = identifier + ".help"
    book = app / "Contents/Resources/Almanac.help"
    contents = book / "Contents/Resources/en.lproj"
    contents.mkdir(parents=True)
    program = app / "Contents/MacOS/Almanac"
    program.parent.mkdir()

    def plist(path, name, **entries):
        data = dict(CFBundleName="Almanac", CFBundleDisplayName="Almanac", CFBundleDevelopmentRegion="en",
                    CFBundleInfoDictionaryVersion="6.0", CFBundleShortVersionString="1",
                    CFBundleIdentifier=name, CFBundleVersion="1", **entries)
        (path / "Contents/Info.plist").write_bytes(plistlib.dumps(data))

    plist(app, identifier, CFBundlePackageType="APPL", CFBundleExecutable="Almanac",
          CFBundleHelpBookFolder="Almanac.help", CFBundleHelpBookName=book_id)
    plist(book, book_id, CFBundlePackageType="BNDL", HPDBookTitle="Almanac Guide",
          HPDBookType="3", HPDBookIndexingParameters={},
          HPDBookAccessPath="index.html", HPDBookIndexPath="search.cshelpindex")
    for slug, (title, body) in PAGES.items():
        links = '<a href="arrival.html">Arrivals</a> <a href="session.html">Sessions</a>'
        (contents / (slug + ".html")).write_text(
            f'<!DOCTYPE html><html lang="en"><head><meta charset="UTF-8"><title>{title}</title>'
            f'<meta name="AppleTitle" content="Almanac Guide"><meta name="description" content="{body}">'
            f'</head><body><a name="{slug}" id="{slug}"></a><h1>{title}</h1><p>{body}</p>'
            + (links if slug == "index" else "") + "</body></html>")
    subprocess.run(["hiutil", "-I", "corespotlight", "-C", "-a", "-l", "en",
                    "-f", contents / "search.cshelpindex", contents], check=True)
    shutil.copy2(executable, program)
    subprocess.run(["codesign", "-s", "-", "--deep", "--force", app], check=True)
    return program, book_id


def capture(binary):
    def output(*args):
        result = subprocess.run(args, text=True, stdout=subprocess.PIPE)
        if result.returncode:
            raise RuntimeError(f"{args[0]} failed ({result.returncode}) {result.stdout}")
        return result.stdout.strip()

    # Help Viewer cannot always read closed user-specific TemporaryItems
    # directories. Keep the signed bundles in the local build tree instead.
    target = ROOT / "target"
    target.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=target, prefix="help-replay-") as scratch:
        base = Path(scratch)
        reference, runner = base / "Reference", base / "Replay"
        subprocess.run(["swiftc", "-parse-as-library", REFERENCE / "HelpBookReference.swift",
                        "-o", reference], check=True)
        subprocess.run(["swiftc", REFERENCE / "HelpBookReplay.swift", "-o", runner], check=True)
        rows = []
        for name in PROFILES:
            home = base / name
            path, book = bundle(home, reference if name == "swiftui" else binary)
            result = home / "result.json"
            trace = output(runner, path, name, book, result)
            row = json.loads(result.read_bytes())
            row["changes"] = [int(n) for n in re.findall(r"^link sample (\d+)$", trace, re.M)]
            rows.append(row)
            # Allow Tips to finish closing before the next preflight.
            time.sleep(0.5)
        return dict(macOS=output("sw_vers", "-productVersion"), build=output("sw_vers", "-buildVersion"),
                    xcode=output("xcodebuild", "-version"), architecture=output("uname", "-m"),
                    binary=hashlib.sha256(binary.read_bytes()).hexdigest(), runs=rows)


def verify(report):
    if not re.fullmatch("[0-9a-f]{64}", report["binary"]) or not all(
            report[k] for k in ("macOS", "build", "xcode", "architecture")):
        raise ValueError("Missing host or binary identity")
    if [row["profile"] for row in report["runs"]] != list(PROFILES):
        raise ValueError("Expected SwiftUI and both Glassloom presentations")
    for row in report["runs"]:
        name = row["profile"]
        diameter = 44 if name == "touch" else 24
        expected = [dict(label=label + " help", enabled=label != "Hidden", role="AXButton",
                         size=[diameter, diameter], url=False) for label in ("Arrival", "Session", "Hidden")]
        if row["buttons"] != expected or row["disabledPress"] != 0:
            raise ValueError(f"{name} button role, name, bounds or disabled action changed")
        if row["cancelled"] != ([] if name == "swiftui" else ["topic", "book", "disabled"]):
            raise ValueError(f"{name} stale press")
        if row["changes"] != ([] if name == "swiftui" else [7, 1, 3, 1, 2, 1]):
            raise ValueError(f"{name} missed a destination change")
        visits = []
        for i, target in enumerate(("arrival", "session", "arrival", "session")):
            title, body = PAGES[target]
            via = "Quartz click" if name != "swiftui" and i == 0 else "AXPress"
            visits.append(dict(topic=target, input=via, title=title, heading=title, body=body))
        if row["visits"] != visits:
            raise ValueError(f"{name} Help Book input, topic or body changed")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--capture", type=Path, metavar="BUTTON_SIZES")
    parser.add_argument("report", nargs="?", type=Path, default=ARCHIVE)
    args = parser.parse_args()
    if args.capture and args.report.exists():
        parser.error("Specify a fresh output JSON file when recording")
    report = capture(args.capture.resolve()) if args.capture else json.loads(args.report.read_bytes())
    verify(report)
    if args.capture:
        args.report.write_text(json.dumps(report, indent=2) + "\n")
    print("Verified 9 buttons, 12 Help Book visits, 3 disabled requests and 6 interrupted presses")
