#!/usr/bin/env python3
"""Report outstanding component verification and release checks and keep the README and Astro roadmap in sync."""
import argparse
import re
from pathlib import Path

import components

ROOT = Path(__file__).resolve().parents[1]
ROADMAP = ROOT / "docs/roadmap.md"
README = ROOT / "README.md"


def milestones(markdown):
    return markdown.split("## Release milestones\n", 1)[1].split("\n## ", 1)[0]


def count(markdown):
    section = milestones(markdown)
    phases = {}
    for line in section.splitlines():
        if line.startswith("### "):
            phase = line[4:]
            if not phase.startswith(f"{len(phases)} · "):
                raise ValueError(f"Missing or duplicate phase before {phase}")
            phases[phase] = []
        elif phases and line.strip():
            match = re.fullmatch(r"- \*\*(Done|Pending)\*\* .+", line)
            if not match:
                raise ValueError(f"Unrecognized milestone {line!r}")
            phases[phase].append(match[1] == "Done")
    if not phases or not all(phases.values()):
        raise ValueError("Each phase needs at least one milestone")
    return phases


def remaining(groups, platform="all", priority=None):
    """List each unfinished component once, even when multiple platform checks remain."""
    platforms = components.PLATFORMS if platform == "all" else (platform,)
    for group in groups:
        if group.get("reference"):
            continue
        for item in group["items"]:
            if priority is not None and item["priority"] != priority:
                continue
            states = [(os, item.get(os, {}).get("status", "Planned")) for os in platforms]
            pending = [f"{os} {state}" for os, state in states if state != "Verified"]
            if pending:
                yield f"{item['name']} · {', '.join(pending)} · {item['check']}"


def backlog(groups, platform, priority):
    lines = list(remaining(groups, platform, priority))
    scope = "all platforms" if platform == "all" else platform
    if not lines:
        return f"{priority} · no open component comparisons for {scope}."
    return "\n".join([f"{priority} component comparisons still open", *("- " + row for row in lines)])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true", help="update the two published summaries")
    parser.add_argument("--sdk", action="store_true", help="check component names against installed Apple SDKs")
    parser.add_argument("--tier", choices=components.PRIORITIES, help="show component work in one release priority")
    parser.add_argument("--remaining", nargs="?", const="all", choices=("all", *components.PLATFORMS),
                        help="list open release checks and unfinished components, optionally for one platform")
    parser.add_argument("--deferred", action="store_true", help="list deferred capabilities and existing coverage")
    parser.add_argument("--control", help="show the parent control and all its variant and action checks")
    args = parser.parse_args()
    groups = components.load_catalog()
    controls = components.load_controls(groups)
    if args.deferred:
        print(components.deferred_table(groups, controls), end="\n\n")
    if args.control:
        roles = components.control_roles(controls)
        if args.control not in roles:
            parser.error(f"unknown control or role: {args.control}")
        owner = roles[args.control][0]
        if owner is None:
            print(f"Deferred · {args.control} · {controls['deferred'][args.control]}")
        else:
            print(f"Catalog entry · {owner}")
        for group in groups:
            for item in group["items"]:
                name = item["name"]
                if name == args.control or (owner and name in roles and roles[name][0] == owner):
                    states = " · ".join(f"{p} {item.get(p, {}).get('status', 'Planned')}" for p in components.PLATFORMS)
                    print(f"{name} · {item['rust']} · {states}")
    if args.sdk:
        components.audit_sdk(groups)
    roadmap = ROADMAP.read_text()
    phases = count(roadmap)
    done = sum(map(sum, phases.values()))
    total = sum(map(len, phases.values()))
    label = f"{total-done} of {total} release checks remain open"
    print("Developer catalog", components.control_summary(controls))
    print("SwiftUI components", components.coverage(groups))
    print(components.pair_summary(groups))
    _, platforms, _ = components.workload(groups)
    for os, row in platforms.items():
        print(f"{os}   {row['Verified']} verified · {row['Partial']} partial · {row['Planned']} planned")
    priorities = [components.PRIORITIES[args.tier]] if args.tier else components.PRIORITIES.values()
    for priority in priorities:
        print(f"{priority} · {components.priority_summary(groups, priority)}")
    print(f"{label} · {done} done. Release checks have different scopes and can overlap component work.")
    for phase, items in phases.items():
        print(f"{phase}   {sum(items)}/{len(items)}")
    if args.remaining:
        print("\nOpen release checks across all platforms")
        for line in milestones(roadmap).splitlines():
            if line.startswith("- **Pending** "):
                print("-", line.removeprefix("- **Pending** "))
        for priority in priorities:
            print()
            print(backlog(groups, args.remaining, priority))
    stale = []
    for filename, expected in (("components.md", components.render(groups, controls)),
                               ("controls.md", components.render_controls(groups, controls))):
        path = ROOT / "docs" / filename
        if not path.exists() or path.read_text() != expected:
            if args.write:
                path.write_text(expected)
            else:
                stale.append(filename)
    for file, prefix in ((README, "docs/roadmap.md"), (ROADMAP, "")):
        content = file.read_text()
        target = "docs/components.md" if file == README else "components.md"
        line = f"**[SwiftUI component parity]({target})** · {components.coverage(groups)}"
        line += f"\n\n{components.pair_summary(groups)}"
        line += f"\n\n**1.0 must-haves** · {components.priority_summary(groups, 'Must have')}"
        line += (f"\n\n[{label}]({prefix}#release-milestones). These checks cover different amounts "
                 "of work and overlap with component testing.")
        updated, n = re.subn(r"<!-- progress:start -->.*?<!-- progress:end -->",
                             f"<!-- progress:start -->\n{line}\n<!-- progress:end -->", content, flags=re.S)
        if n != 1:
            raise ValueError(f"Expected one progress summary in {file}")
        if file == ROADMAP:
            table = components.deferred_table(groups, controls)
            updated, n = re.subn(r"<!-- deferred:start -->.*?<!-- deferred:end -->",
                                 lambda _: f"<!-- deferred:start -->\n{table}\n<!-- deferred:end -->",
                                 updated, flags=re.S)
            if n != 1:
                raise ValueError("Expected one deferred capabilities table in the roadmap")
        if updated != content:
            if args.write:
                file.write_text(updated)
            else:
                stale.append(file.name)
    if stale:
        raise SystemExit(f"Stale progress in {', '.join(stale)}. Run python3 scripts/progress.py --write")


if __name__ == "__main__":
    main()
