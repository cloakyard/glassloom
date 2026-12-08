"""Validate the SwiftUI inventory and render its GitHub companion."""
import json
from pathlib import Path
import re
import subprocess

ROOT = Path(__file__).resolve().parents[1]
CATALOG = ROOT / "docs/swiftui-components.json"
PLATFORMS = ("macOS", "Linux", "Windows")


def status(item):
    states = [item.get(os, {}).get("status") for os in PLATFORMS]
    if all(s == "Verified" for s in states):
        return "Verified"
    return "Partial" if any(states) else "Planned"


def load_catalog():
    groups = json.loads(CATALOG.read_text())
    api = (ROOT/"crates/glassloom/src/lib.rs").read_text()
    consumer = (ROOT/"crates/glassloom/tests/api_0_1.rs").read_text()

    def public_symbol(symbol):
        owner, _, method = symbol.partition("::")
        if not owner.isidentifier() or not re.search(r'\b'+re.escape(owner)+r'\b', api):
            return False
        if owner == symbol:
            return True
        return method.isidentifier() and re.search(r'\b'+re.escape(symbol)+r'\(', consumer)

    names = set()
    for group in groups:
        if not group["items"]:
            raise ValueError(f'Empty group {group["title"]}')
        for item in group["items"]:
            name = item["name"]
            if name in names or not item["check"] or set(item) - {"name", "check", "rust", "topic", *PLATFORMS}:
                raise ValueError(f"Duplicate or malformed component {name}")
            names.add(name)
            if "rust" in item and not all(public_symbol(s) for s in item["rust"].split(", ")):
                raise ValueError(f"Unknown Rust component for {name}")
            for os in PLATFORMS:
                if os not in item:
                    continue
                entry = item[os]
                if group.get("reference") or "rust" not in item or entry["status"] not in ("Partial", "Verified"):
                    raise ValueError(f"Invalid coverage for {name} on {os}")
                path = (ROOT/entry["evidence"]).resolve()
                if not path.is_file() or ROOT/"evidence" not in path.parents or not path.stat().st_size:
                    raise ValueError(f"Missing evidence for {name} on {os}")
    return groups


def audit_sdk(groups):
    # Interfaces also declare unavailable symbols. This checks spelling and
    # framework membership only. It makes no claim of availability on macOS.
    symbols = set()
    for sdk in ("macosx", "watchos", "xros"):
        root = Path(subprocess.check_output(["xcrun", "--sdk", sdk, "--show-sdk-path"], text=True).strip())
        for module in ("SwiftUI", "SwiftUICore"):
            folder = root/f"System/Library/Frameworks/{module}.framework/Modules/{module}.swiftmodule"
            source = next(p for p in sorted(folder.glob("*.swiftinterface")) if "macabi" not in p.name)
            symbols.update(re.findall(r"\b(?:struct|enum|class|func|typealias|protocol) (\w+)", source.read_text()))
    expected = {item["name"] for group in groups for item in group["items"] if "/" not in item.get("topic", "")}
    if expected - symbols:
        raise ValueError(f"Missing SwiftUI declarations {sorted(expected-symbols)}")
    print(f"Found {len(expected)} SwiftUI names across the installed SDK interfaces")


def coverage(groups):
    targets = [item for group in groups if not group.get("reference") for item in group["items"]]
    count = len(targets)
    verified = sum(status(item) == "Verified" for item in targets)
    partial = sum(status(item) == "Partial" for item in targets)
    percent = (200*verified + count)//(2*count)
    return (f"{verified} of {count} verified across all three platforms ({percent}% complete, {100-percent}% pending). "
            f"{partial} partial and {count-verified-partial} planned.")


def render(groups):
    lines = [
        "# SwiftUI component parity", "",
        "<!-- Generated from swiftui-components.json by scripts/progress.py --write. -->", "",
        "**"+coverage(groups)+"**", "",
        "The [release roadmap](roadmap.md) measures milestones separately. This inventory tracks user-facing SwiftUI controls, "
        "containers, scenes and selected presentation modifiers. It groups styles under their control. It covers the desktop "
        "equivalents we want to support, including some interactions with iOS references. Platform-specific references, "
        "legacy APIs and companion frameworks appear separately at the end.", "",
        "Compare the native default first. Apply glass only where the reference uses it. Shared foundations, such as text and "
        "layout, can use GPUI directly when the comparison passes. A planned check can cover a capability GPUI already has.", "",
        "A platform is **Partial** when an implementation has recorded evidence. **Verified** requires representative native "
        "comparisons for appearance, motion, input, keyboard focus and accessibility on that platform. Full parity requires "
        "verification on macOS, Linux and Windows. Linux results currently use software Vulkan. The Windows fallback earns no glass credit.", "",
        "Sources include [Apple’s SwiftUI index](https://developer.apple.com/documentation/swiftui) and the SwiftUI and "
        "SwiftUICore interfaces in Xcode 27.2. Links point to Apple’s topic guides. See each API for platform availability. "
        "This is a component inventory, not an index of overloads, protocols or every modifier.", "",
    ]
    for group in groups:
        lines.extend(["## "+group["title"], ""])
        reference = group.get("reference")
        if reference:
            lines.extend(["Reference only. Excluded from desktop parity totals.", "", "| Apple API | Scope |", "| --- | --- |"])
        else:
            lines.extend(["| Apple API | Rust | macOS | Linux | Windows | Next comparison |", "| --- | --- | --- | --- | --- | --- |"])
        for item in group["items"]:
            topic = item.get("topic", group["topic"])
            path = topic if "/" in topic else "swiftui/"+topic
            fields = [f'[`{item["name"]}`](https://developer.apple.com/documentation/{path})']
            if not reference:
                fields.append(f'`{item["rust"]}`' if "rust" in item else "—")
                for os in PLATFORMS:
                    fields.append(f'[{item[os]["status"]}](../{item[os]["evidence"]})' if os in item else "Planned")
            lines.append("| "+" | ".join([*fields, item["check"]])+" |")
        lines.append("")
    lines.extend(["## Maintenance", "", "Edit [the inventory](swiftui-components.json). Add the Rust export and a platform result "
                  "with its evidence path when a comparison lands. Run `python3 scripts/progress.py --write`, then "
                  "`python3 scripts/progress.py`. On a Mac with the macOS, watchOS and visionOS SDKs, add `--sdk` "
                  "to check the listed SwiftUI names. Review new APIs and explain any change to the denominator.", ""])
    return "\n".join(lines)
