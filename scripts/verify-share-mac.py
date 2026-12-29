"""Compare the AppKit chooser payload and type with the approved GlassShareItem."""

import argparse
import json
import plistlib
import shutil
import subprocess
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ARCHIVE = ROOT / "evidence/verification/share-mac"
BASE = "https://example.invalid/?"
QUERIES = ("tag[]=a&tag[]=b", "filter=a|b", "literal=%", "encoded=%5B1%5D")


def expected():
    fixtures = ROOT / "crates/glassloom/tests/share-items.json"
    for item in json.loads(fixtures.read_text()):
        if "value" in item:
            yield item["value"], "URL" if "url" in item else "text"
    for query in QUERIES:
        yield BASE + query, "URL" if query.startswith("encoded=") else "text"


def verify(report, baseline=False):
    items = list(expected())
    assert report["presentations"] == len(items) * 2 + 1
    assert report["retries"] == len(items) and report["teardownCancellations"] == 1
    mismatches = []
    for (value, kind), row in zip(items, report["items"], strict=True):
        assert row["review"] == value
        exact = row["picker"] == value
        assert row["exact"] is exact
        if not exact:
            mismatches.append(value)
        if baseline and value.startswith(BASE):
            kind = "URL"
        assert row["kind"] == kind, row
        # Installed capabilities can differ by machine. No service is invoked.
        choices = row["canPerform"]
        assert set(choices) == {"mail", "messages", "airDrop", "readingList"}
        assert all(x is None or type(x) is bool for x in choices.values())
    assert mismatches == ([BASE + q for q in QUERIES[:3]] if baseline else []), (
        mismatches
    )
    return len(items) - len(mismatches)


def verify_lifecycle(report, baseline=False):
    # Each completion immediately tries to reserve the same host again.
    # Across both runs an unrelated host is released with a request pending.
    expected = {}
    for name, selected in (("cancel", False), ("selection", True)):
        expected[name] = {
            "firstCount": 1,
            "firstSelected": selected,
            "otherCount": 1,
            "otherPreserved": True,
            "otherSelected": False,
            "presentations": 2 if baseline else 3,
            "releasedAtReply": not baseline,
            "retryCount": 0 if baseline else 1,
            "retryOpened": not baseline,
            "retrySelected": not baseline and not selected,
            "retrySurvived": not baseline,
        }
    expected.update(foreignIgnored=not baseline, ownerCount=1, ownerSelected=baseline)
    assert report == expected, report
    return sum(report[action]["retryCount"] for action in ("cancel", "selection"))


def verify_picker(rows, *, native=None, baseline=False):
    """Verify each reply and the separate foreground process's receipts."""
    system = native is not None
    plan = [("text", "Escape"), ("URL", "Escape")] if system else [
        ("text", "Escape"), ("text", "Discard"), ("text", "Keep"),
        ("URL", "Keep"), ("URL", "Escape"), ("URL", "Discard"), ("URL", "Keep"),
    ]
    items = {
        "text": (2, "Meet at the jetty at 7 • bring tea & a map."),
        "URL": (3, "https://example.org/trails?bay=west&stop=jetty#sunset"),
    }
    for index, (row, (kind, choice)) in enumerate(zip(rows, plan, strict=True)):
        mode, value = items[kind]
        dismissed = choice == "Escape"
        result = "Cancelled" if dismissed else "HandedOff"
        expected = {
            "kind": kind, "choice": choice, "active": True,
            "waiting": {"enabled": False, "focused": False},
            "returned": {"enabled": True, "focused": True},
            "outcome": f"postcard {mode} {result}",
        }
        if system:
            measured = row["geometry"]
            reference = native[kind]
            fields = {"width", "height", "panelWidth", "dx", "dy"}
            if baseline:
                if set(measured) != fields or (measured["dx"], measured["dy"]) != (-260.5, 189):
                    raise ValueError("Lost the original window-centered baseline")
            else:
                for sample in (measured, reference):
                    if set(sample) != fields | {"samples", "maxAnchorDrift"}:
                        raise ValueError("Missing picker geometry")
                    if sample["samples"] != 13 or not 0 <= sample["maxAnchorDrift"] <= 1:
                        raise ValueError(f"Unstable {kind} picker: {sample}")
                if not all(abs(measured[k] - reference[k]) <= 1 for k in fields):
                    raise ValueError(f"{kind} picker placement {measured} differs from SwiftUI {reference}")
            expected["geometry"] = measured
        if not dismissed:
            expected.update(received=value, receipt={
                "action": choice, "kind": kind, "saved": value if choice == "Keep" else "",
            })
        if json.dumps(row, sort_keys=True) != json.dumps(expected, sort_keys=True):
            raise ValueError(f"Picker step {index + 1} ({kind}, {choice}) failed: {row}")
    return len(rows)


def live_picker(folder):
    """Use the original Postcard and a second copy with one private AppKit service."""
    source = ROOT / "reference/interaction/SharePicker.swift"
    app = folder / "Draft.app/Contents"
    (app / "MacOS").mkdir(parents=True)
    (app / "Info.plist").write_bytes(plistlib.dumps({
        "CFBundleIdentifier": "com.cloakyard.glassloom.tests.LocalDraft",
        "CFBundleName": "Local Draft",
        "CFBundleExecutable": "Draft",
        "CFBundlePackageType": "APPL",
    }))
    subprocess.run(["xcrun", "swiftc", "-parse-as-library", source.with_name("ShareReference.swift"),
                    "-o", folder / "Reference"], check=True)
    subprocess.run(["xcrun", "swiftc", "-D", "LOCAL_DRAFT", source, "-o", app / "MacOS/Draft"],
                   check=True)
    subprocess.run(["xcrun", "swiftc", source, "-o", folder / "driver"], check=True)
    service = folder / "ShareLocal.o"
    subprocess.run(["xcrun", "clang", "-Werror", "-fobjc-arc", "-c", source.with_name("ShareLocal.m"),
                    "-o", service], check=True)
    build = subprocess.check_output([
        "cargo", "build", "--locked", "-p", "glassloom", "--example", "postcard",
        "--message-format=json-render-diagnostics",
    ], cwd=ROOT, text=True)
    artifacts = [a for a in map(json.loads, build.splitlines()) if a["reason"] == "compiler-artifact"]
    example, = [a["executable"] for a in artifacts if a["target"]["name"] == "postcard"]
    shutil.copy2(example, folder / "SystemPostcard")
    # Resolve the actual artifacts instead of assuming Cargo uses debug/deps.
    # Link the category only into a private copy, never a regular Cargo output.
    lib, = [path for a in artifacts if a["target"]["name"] == "glassloom"
            for path in a["filenames"] if path.endswith(".rlib")]
    paths = {Path(f).parent for a in artifacts for f in a["filenames"]
             if f.endswith((".rlib", ".dylib"))}
    subprocess.run([
        "rustc", "--edition=2024", *(f"-Ldependency={p}" for p in sorted(paths)),
        "--extern", f"glassloom={lib}", "-C", f"link-arg={service}",
        "crates/glassloom/examples/postcard.rs", "-o", folder / "LocalPostcard",
    ], cwd=ROOT, check=True)
    subprocess.run([folder / "driver", folder], check=True, timeout=150)


def check_pickers(folder):
    native = json.loads((folder / "native.json").read_text())
    verify_picker(json.loads((ARCHIVE / "placement-before.json").read_text()), native=native, baseline=True)
    system = verify_picker(json.loads((folder / "system.json").read_text()), native=native)
    local = verify_picker(json.loads((folder / "picker.json").read_text()))
    print(f"AppKit: {system} system dismissals, {local} local-service cases, "
          f"{system + local} focus returns.")


def live(lifecycle_only):
    with tempfile.TemporaryDirectory() as temp:
        binary = Path(temp) / "share-bridge"
        subprocess.run(
            [
                "xcrun",
                "clang",
                "-fobjc-arc",
                "-framework",
                "AppKit",
                "-Wall",
                "-Wextra",
                "-Werror",
                "reference/interaction/ShareBridge.m",
                "-o",
                binary,
            ],
            cwd=ROOT,
            check=True,
        )
        lifecycle = json.loads(subprocess.check_output([binary, "--lifecycle"], cwd=ROOT))
        items = None if lifecycle_only else json.loads(subprocess.check_output([binary], cwd=ROOT))
        return items, lifecycle


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--live", action="store_true", help="Run a fresh hidden AppKit picker probe"
    )
    parser.add_argument(
        "--lifecycle-only", action="store_true",
        help="Check hidden host lifetimes without querying installed services"
    )
    parser.add_argument(
        "--picker", action="store_true",
        help="With --live, open Postcard, the real AppKit picker and a local draft app"
    )
    parser.add_argument("--output", type=Path, help="New directory for the verified picker reports")
    args = parser.parse_args()
    if args.picker and (not args.live or args.lifecycle_only):
        parser.error("--picker requires --live without --lifecycle-only")
    if args.output and (not args.picker or args.output.exists()):
        parser.error("--output requires --picker and a new directory")
    if args.picker:
        with tempfile.TemporaryDirectory() as temp:
            folder = Path(temp).resolve()
            live_picker(folder)
            check_pickers(folder)
            if args.output:
                args.output.mkdir(parents=True)
                for name in ("picker.json", "system.json", "native.json", "conditions.json"):
                    shutil.copyfile(folder / name, args.output / name)
    elif not (args.lifecycle_only or args.live):
        check_pickers(ARCHIVE)
    if args.live:
        items, lifecycle = live(args.lifecycle_only)
    else:
        lifecycle = json.loads((ARCHIVE / "lifecycle-after.json").read_text())
        items = json.loads((ARCHIVE / "after.json").read_text())
    before = verify_lifecycle(json.loads((ARCHIVE / "lifecycle-before.json").read_text()), baseline=True)
    after = verify_lifecycle(lifecycle)
    print(f"AppKit retries from completion: {before} → {after} of 2. Host isolation passed.")
    if not args.lifecycle_only:
        before = verify(json.loads((ARCHIVE / "before.json").read_text()), baseline=True)
        after = verify(items)
        print(
            f"AppKit share items preserved exactly: {before} → {after} of {len(list(expected()))}"
        )
