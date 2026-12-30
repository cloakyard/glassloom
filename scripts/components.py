"""Validate the SwiftUI inventory and render its GitHub companion."""
import json
from pathlib import Path
import re
import subprocess

ROOT = Path(__file__).resolve().parents[1]
CATALOG = ROOT / "docs/swiftui-components.json"
STUDIES = json.loads((ROOT / "docs/studies.json").read_text())
PLATFORMS = ("macOS", "Linux", "Windows", "Web")
PRIORITIES = {"must": "Must have", "good": "Good to have", "post-1.0": "Post-1.0"}


def status(item):
    states = [item.get(os, {}).get("status") for os in PLATFORMS]
    if all(s == "Verified" for s in states):
        return "Verified"
    return "Partial" if any(states) else "Planned"


def report_url(path):
    """Resolve a pinned comparison, or a new short report tracked under docs/."""
    if path in STUDIES["reports"]:
        if not re.fullmatch(r"evidence/(?:[A-Za-z0-9_.-]+/)+[A-Za-z0-9_.-]+\.md", path) or ".." in path.split("/"):
            raise ValueError(f"Invalid study path {path}")
        if not all(re.fullmatch("[0-9a-f]{40}", oid) for oid in (STUDIES["revision"], STUDIES["reports"][path])):
            raise ValueError(f"Invalid revision or object ID for {path}")
        return f'https://github.com/cloakyard/glassloom/blob/{STUDIES["revision"]}/{path}'
    if not re.fullmatch(r"docs/verification/[a-z0-9][a-z0-9_-]*\.md", path):
        raise ValueError(f"Missing evidence at {path}")
    report = (ROOT / path).resolve()
    if report == ROOT / path and report.is_file() and report.stat().st_size:
        return report.relative_to(ROOT / "docs").as_posix()
    raise ValueError(f"Missing evidence at {path}")


def load_catalog():
    groups = json.loads(CATALOG.read_text())
    api = (ROOT/"crates/glassloom/src/lib.rs").read_text()
    # Only active consumer tests can attest a current method. Archived calls are excluded.
    consumer = "\n".join(test.read_text() for test in (ROOT/"crates/glassloom/tests").glob("api_*.rs"))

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
                report_url(entry["evidence"])
    return groups


def control_roles(controls):
    """Map each verification role to the single catalog entry responsible for it."""
    roles = {}

    def register(name, owner, kind):
        if not isinstance(name, str) or not name or name in roles:
            raise ValueError(f"Duplicate or invalid catalog role: {name}")
        roles[name] = (owner, kind)

    for name, info in controls["controls"].items():
        if not isinstance(info, dict) or set(info) - {"label", "guide", "web", "variants", "actions"}:
            raise ValueError(f"Invalid catalog entry: {name}")
        register(name, name, "entry")
        for field in ("label", "guide", "web"):
            if field in info and (not isinstance(info[field], str) or not info[field].strip()):
                raise ValueError(f"Missing {field} for {name}")
        variants = info.get("variants", [])
        actions = info.get("actions", {})
        if not isinstance(variants, list):
            raise ValueError(f"Invalid variants for {name}")
        if not isinstance(actions, dict) or any(not isinstance(v, str) or not v.strip() for v in actions.values()):
            raise ValueError(f"Invalid action labels for {name}")
        for member in variants:
            register(member, name, "variant")
        for member in actions:
            register(member, name, "action")
    for name, reason in controls["deferred"].items():
        if not isinstance(reason, str) or not reason.strip():
            raise ValueError(f"Explain why {name} is deferred")
        register(name, None, "deferred")
    return roles


def load_controls(groups):
    controls = json.loads((ROOT / "docs/control-catalog.json").read_text())
    roles = control_roles(controls)
    targets = {item["name"]: item for group in groups if not group.get("reference") for item in group["items"]}
    if unknown := roles.keys() ^ targets.keys():
        raise ValueError(f"Unassigned or unknown catalog roles: {sorted(unknown)}")
    for name in controls["deferred"]:
        if targets[name]["priority"] != PRIORITIES["post-1.0"]:
            raise ValueError(f"Only Post-1.0 roles may be deferred: {name}")
    return controls


def control_summary(controls):
    entries = controls["controls"].values()
    variants = sum(len(i.get("variants", [])) for i in entries)
    actions = sum(len(i.get("actions", {})) for i in entries)
    return (f"{len(entries)} entries, {variants} grouped variants, {actions} shared actions "
            f"and {len(controls['deferred'])} deferred roles.")


def deferred_table(groups, controls):
    """Keep the scope of future work separate from verification of existing behavior."""
    records = {i["name"]: i for group in groups for i in group["items"]}
    lines = ["| SwiftUI role | Deferred work | Platforms verified for existing behavior |", "| --- | --- | ---: |"]
    for name, capability in controls["deferred"].items():
        item = records[name]
        verified = sum(item.get(p, {}).get("status") == "Verified" for p in PLATFORMS)
        lines.append(f"| `{name}` | {capability} | {verified}/{len(PLATFORMS)} |")
    return "\n".join(lines)


def render_controls(groups, controls):
    records = {i["name"]: i for group in groups for i in group["items"]}
    lines = ["# Glassloom 0.3 controls", "",
             "<!-- Generated from control-catalog.json and swiftui-components.json by scripts/progress.py --write. -->", "",
             "Choose a control by task. On desktop, use the same Rust types on macOS, Windows and Linux. "
             "On Web, the table lists related exports from the versioned module directory. "
             "Some workflows also use HTML controls, CSS or application code.", "",
             "[Platform setup](integration.md#try-glassloom-03) · [Web imports](../ports/web/README.md#load-only-the-controls-a-page-uses) "
             "· [Full verification record](components.md)", "",
             control_summary(controls) + " Each variant and action retains its own verification record. "
             "[See the deferred capabilities and their current coverage](roadmap.md#deferred-capabilities).", ""]
    for group in groups:
        if group.get("reference"):
            continue
        lines.extend(["## " + group["title"], "", "| Control | Rust | Web export | Variants and actions |",
                      "| --- | --- | --- | --- |"])
        for item in group["items"]:
            name = item["name"]
            if name not in controls["controls"]:
                continue
            info = controls["controls"][name]
            label = info.get("label", name)
            variants = info.get("variants", [])
            actions = info.get("actions", {})
            aliases = ([name] if label != name else []) + variants
            descriptions = [f"`{role}`" for role in aliases]
            related = ", ".join(descriptions + list(actions.values())) or "—"
            web = "`" + info["web"] + "`" if "web" in info else "—"
            symbols = dict.fromkeys(symbol for key in [name, *variants, *actions]
                                    for symbol in records[key]["rust"].split(", "))
            rust = ", ".join(f"`{symbol}`" for symbol in symbols)
            if "guide" in info:
                anchor = info["guide"].split("#")[-1]
                label = f"[{label}](integration.md#{anchor})"
            lines.append(f"| {label} | {rust} | {web} | {related} |")
        lines.append("")
    return "\n".join(lines)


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


def render(groups, controls):
    roles = control_roles(controls)
    _, platforms, _ = workload(groups)
    lines = [
        "# SwiftUI component parity", "",
        "<!-- Generated from swiftui-components.json by scripts/progress.py --write. -->", "",
        "Choose a control in the [0.3 developer catalog](controls.md). "
        "This verification record keeps every SwiftUI role, including grouped actions, variants and deferred work.", "",
        "**"+coverage(groups)+"**", "", pair_summary(groups), "",
        "| Platform | Verified | Partial | Planned | Still to verify |",
        "| --- | ---: | ---: | ---: | ---: |",
        *(f"| {os} | {row['Verified']} | {row['Partial']} | {row['Planned']} | "
          f"{row['Partial']+row['Planned']} |" for os, row in platforms.items()), "",
        "Each target needs a separate check on each platform. Partial results stay open. "
        "These counts measure verification coverage. The time needed varies by control and platform.", "",
        "The [release roadmap](roadmap.md) measures milestones separately. This inventory tracks user-facing SwiftUI controls, "
        "containers, scenes and selected presentation modifiers. It groups styles under their control. It covers the "
        "equivalents we want to support, including some interactions with iOS references. Platform-specific references "
        "and companion frameworks appear separately at the end.", "",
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
                owner, kind = roles[item["name"]]
                if kind == "deferred":
                    fields[0] += " (deferred)"
                elif kind != "entry":
                    fields[0] += f" ({kind} of `{owner}`)"
                fields.append(item["priority"])
                fields.append(f'`{item["rust"]}`' if "rust" in item else "—")
                for os in PLATFORMS:
                    fields.append(f'[{item[os]["status"]}]({report_url(item[os]["evidence"])})' if os in item else "Planned")
            lines.append("| "+" | ".join([*fields, item["check"]])+" |")
        lines.append("")
    lines.extend(["## Maintenance", "", "Run `python3 scripts/progress.py --remaining` to list the backlog. "
                  "Use `python3 scripts/progress.py --remaining Web --tier must` for the Web 1.0 backlog. "
                  "The other tier keys are `good` and `post-1.0`. "
                  "The release checks always cover the full project.", "", "Edit [the inventory](swiftui-components.json) and assign each role in [the catalog](control-catalog.json). Add the Rust export and a platform result "
                  "with a short report under `docs/verification/`. [Historical comparisons](studies.json) link to the archive. Run `python3 scripts/progress.py --write`, then "
                  "`python3 scripts/progress.py`. On a Mac with the macOS, watchOS and visionOS SDKs, add `--sdk` "
                  "to check the listed SwiftUI names. Review new APIs and explain any change to the denominator.", ""])
    return "\n".join(lines)
