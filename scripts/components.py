"""Validate the SwiftUI inventory and render its GitHub companion."""
import json
from pathlib import Path
import re
import subprocess

ROOT = Path(__file__).resolve().parents[1]
CATALOG = ROOT / "docs/swiftui-components.json"
PLATFORMS = ("macOS", "Linux", "Windows", "Web")
PRIORITIES = {"must": "Must have", "good": "Good to have", "post-1.0": "Post-1.0"}


def status(item):
    states = [item.get(os, {}).get("status") for os in PLATFORMS]
    if all(s == "Verified" for s in states):
        return "Verified"
    return "Partial" if any(states) else "Planned"


def load_catalog():
    groups = json.loads(CATALOG.read_text())
    api = (ROOT/"crates/glassloom/src/lib.rs").read_text()
    # The released API stays frozen. Newly covered methods must also have a
    # consumer, but use the development test until the next release.
    consumer = "\n".join((ROOT/"crates/glassloom/tests"/test).read_text()
                         for test in ("api_0_1.rs", "api_dev.rs"))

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
            if name in names or not item["check"] or set(item) - {"name", "check", "rust", "topic", "priority", *PLATFORMS}:
                raise ValueError(f"Duplicate or malformed component {name}")
            names.add(name)
            if group.get("reference"):
                if "priority" in item:
                    raise ValueError(f"Reference has a release priority: {name}")
            elif item.get("priority") not in PRIORITIES.values():
                raise ValueError(f"Missing or invalid release priority for {name}")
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


def workload(groups, priority=None):
    """Count one outstanding verification for each unfinished component on each platform."""
    targets = [item for group in groups if not group.get("reference") for item in group["items"]]
    if not targets:
        raise ValueError("No components to verify")
    if priority is not None:
        targets = [item for item in targets if item["priority"] == priority]

    def counts(states):
        return {key: states.count(key) for key in ("Verified", "Partial", "Planned")}

    platforms = {os: counts([item.get(os, {}).get("status", "Planned") for item in targets])
                 for os in PLATFORMS}
    pairs = {key: sum(row[key] for row in platforms.values())
             for key in ("Verified", "Partial", "Planned")}
    return counts([status(item) for item in targets]), platforms, pairs


def coverage(groups):
    components, _, _ = workload(groups)
    return (f"{components['Verified']} of {sum(components.values())} verified on all {len(PLATFORMS)} platforms. "
            f"{components['Partial']} partial and {components['Planned']} planned.")


def pair_summary(groups):
    _, _, pairs = workload(groups)
    total = sum(pairs.values())
    pending = total - pairs["Verified"]
    started = total - pairs["Planned"]
    gap = f" {pairs['Planned']} have no recorded comparison." if pairs["Planned"] else ""
    return (f"{pending} of {total} component–platform pairs still need verification "
            f"({pending/total:.1%} pending). {started} have evidence ({started/total:.1%}), "
            f"including {pairs['Partial']} partial and {pairs['Verified']} verified comparisons.{gap}")


def priority_counts(groups, priority):
    rows, _, pairs = workload(groups, priority)
    total = sum(pairs.values())
    return dict(components=sum(rows.values()), verified=rows["Verified"], pairs=total,
                evidence=total-pairs["Planned"], pending=total-pairs["Verified"])


def priority_summary(groups, priority):
    row = priority_counts(groups, priority)
    share = row["evidence"] / row["pairs"] if row["pairs"] else 0
    return (f"{row['verified']} of {row['components']} components verified on all {len(PLATFORMS)} platforms. "
            f"{row['evidence']}/{row['pairs']} pairs have evidence ({share:.1%}). "
            f"{row['pending']} pairs still need verification.")


def render(groups):
    _, platforms, _ = workload(groups)
    lines = [
        "# SwiftUI component parity", "",
        "<!-- Generated from swiftui-components.json by scripts/progress.py --write. -->", "",
        "**"+coverage(groups)+"**", "", pair_summary(groups), "",
        "| Platform | Verified | Partial | Planned | Still to verify |",
        "| --- | ---: | ---: | ---: | ---: |",
        *(f"| {os} | {row['Verified']} | {row['Partial']} | {row['Planned']} | "
          f"{row['Partial']+row['Planned']} |" for os, row in platforms.items()), "",
        "Each target needs a separate check on each platform. Partial results stay open. "
        "These counts measure verification coverage. The time needed varies by control and platform.", "",
        "The [release roadmap](roadmap.md) measures milestones separately. This inventory tracks user-facing SwiftUI controls, "
        "containers, scenes and selected presentation modifiers. It groups styles under their control. It covers the "
        "equivalents we want to support, including some interactions with iOS references. Platform-specific references, "
        "legacy APIs and companion frameworks appear separately at the end.", "",
        "Compare the native default first. Apply glass only where the reference uses it. Shared foundations, such as text and "
        "layout, can use GPUI directly when the comparison passes. A planned check can cover a capability GPUI already has.", "",
        "A platform is **Partial** when an implementation has recorded evidence. **Verified** requires representative native "
        "comparisons for appearance, motion, input, keyboard focus and accessibility on that platform. Full parity requires "
        "verification on macOS, Linux, Windows and [Web](roadmap.md#web). Web adds one target per component across browser engines. Linux uses software Vulkan. Opaque fallbacks count only toward control behavior.", "",
        "Sources include [Apple’s SwiftUI index](https://developer.apple.com/documentation/swiftui) and the SwiftUI and "
        "SwiftUICore interfaces in Xcode 27.2. Links point to Apple’s topic guides. See each API for platform availability. "
        "This is a component inventory, not an index of overloads, protocols or every modifier.", "",
    ]
    lines.extend(["## Release priorities", "",
                  "Must have covers the workflows required for 1.0. Good to have can ship as comparisons pass. "
                  "Post-1.0 stays in the full parity backlog. See the [work order](roadmap.md#component-priorities-for-10).", "",
                  "| Priority | Components | Verified on all platforms | Pairs with evidence | Pairs still open |",
                  "| --- | ---: | ---: | ---: | ---: |"])
    for priority in PRIORITIES.values():
        row = priority_counts(groups, priority)
        lines.append(f"| {priority} | {row['components']} | {row['verified']} | {row['evidence']}/{row['pairs']} | {row['pending']} |")
    lines.append("")
    for group in groups:
        lines.extend(["## "+group["title"], ""])
        reference = group.get("reference")
        if reference:
            lines.extend(["Reference only. Excluded from parity totals.", "", "| Apple API | Scope |", "| --- | --- |"])
        else:
            headers = ["Apple API", "Priority", "Rust", *PLATFORMS, "Next comparison"]
            lines.extend(["| " + " | ".join(headers) + " |", "|" + " --- |" * len(headers)])
        for item in group["items"]:
            topic = item.get("topic", group["topic"])
            path = topic if "/" in topic else "swiftui/"+topic
            fields = [f'[`{item["name"]}`](https://developer.apple.com/documentation/{path})']
            if not reference:
                fields.append(item["priority"])
                fields.append(f'`{item["rust"]}`' if "rust" in item else "—")
                for os in PLATFORMS:
                    fields.append(f'[{item[os]["status"]}](../{item[os]["evidence"]})' if os in item else "Planned")
            lines.append("| "+" | ".join([*fields, item["check"]])+" |")
        lines.append("")
    lines.extend(["## Maintenance", "", "Run `python3 scripts/progress.py --remaining` to list the backlog. "
                  "Use `python3 scripts/progress.py --remaining Web --tier must` for the Web 1.0 backlog. "
                  "The other tier keys are `good` and `post-1.0`. "
                  "The release checks always cover the full project.", "", "Edit [the inventory](swiftui-components.json). Add the Rust export and a platform result "
                  "with its evidence path when a comparison lands. Run `python3 scripts/progress.py --write`, then "
                  "`python3 scripts/progress.py`. On a Mac with the macOS, watchOS and visionOS SDKs, add `--sdk` "
                  "to check the listed SwiftUI names. Review new APIs and explain any change to the denominator.", ""])
    return "\n".join(lines)
