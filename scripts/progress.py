#!/usr/bin/env python3
"""Report release coverage and keep the README and Astro roadmap in sync."""
import argparse
import re
from pathlib import Path

import components

ROOT = Path(__file__).resolve().parents[1]
ROADMAP = ROOT / "docs/roadmap.md"
README = ROOT / "README.md"


def count(markdown):
    section = markdown.split("## Release milestones\n", 1)[1].split("\n## ", 1)[0]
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


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true", help="update the two published summaries")
    parser.add_argument("--sdk", action="store_true", help="check component names against installed Apple SDKs")
    args = parser.parse_args()
    groups = components.load_catalog()
    if args.sdk:
        components.audit_sdk(groups)
    phases = count(ROADMAP.read_text())
    done = sum(map(sum, phases.values()))
    total = sum(map(len, phases.values()))
    percent = (200 * done + total) // (2 * total)
    summary = f"**{percent}% complete · {100-percent}% pending**"
    label = f"{done} of {total} release milestones verified, {total-done} remaining"
    print(summary, label)
    for phase, items in phases.items():
        print(f"{phase}   {sum(items)}/{len(items)}")
    inventory = ROOT / "docs/components.md"
    expected = components.render(groups)
    print("SwiftUI components", components.coverage(groups))
    stale = []
    if not inventory.exists() or inventory.read_text() != expected:
        if args.write:
            inventory.write_text(expected)
        else:
            stale.append(inventory.name)
    for file, prefix in ((README, "docs/roadmap.md"), (ROADMAP, "")):
        content = file.read_text()
        line = f"{summary} · [{label}]({prefix}#release-milestones)."
        target = "docs/components.md" if file == README else "components.md"
        line += f"\n\n[SwiftUI component parity]({target}) · {components.coverage(groups)}"
        updated, n = re.subn(r"<!-- progress:start -->.*?<!-- progress:end -->",
                             f"<!-- progress:start -->\n{line}\n<!-- progress:end -->", content, flags=re.S)
        if n != 1:
            raise ValueError(f"Expected one progress summary in {file}")
        if updated != content:
            if args.write:
                file.write_text(updated)
            else:
                stale.append(file.name)
    if stale:
        raise SystemExit(f"Stale progress in {', '.join(stale)}. Run python3 scripts/progress.py --write")


if __name__ == "__main__":
    main()
