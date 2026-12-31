#!/usr/bin/env python3
"""Audit the catalog against native SwiftUI test plans and shared motion helpers.

    python3 scripts/audit_interactions.py
    python3 scripts/audit_interactions.py --json --run target/touch-comparison.XXXXXX

Use --run once per scripts/compare-touch output directory. The input summary
reads the fixture's contact clock. It does not grade rendered frames, XCTest
success, physical input or component parity. See scripts/progress.py for parity.
"""
import argparse
from collections import Counter
import json
import math
from pathlib import Path
import re
import runpy

import components

ROOT = components.ROOT
RUST = ROOT / "crates/glassloom/src"
WEB = ROOT / "ports/web"

# Review the component in context. A mask needs a moving backdrop test,
# a command needs a host, and neither owns the enclosing button's spring.
REVIEWS = {
    "Material and geometry": (
        "Compare rim, interior, clipping and refraction under moving content",
        """glassEffect GlassEffectContainer Material Divider Text Label TextInputBorderShape
        Image Canvas Color LinearGradient RadialGradient AngularGradient MeshGradient Rectangle
        RoundedRectangle UnevenRoundedRectangle ConcentricRectangle ContainerRelativeShape
        DefaultGlassEffectShape Circle Ellipse Capsule Path"""),
    "Layout and grouping": (
        "Check hit areas, order and focus through resize, overlap and mirroring",
        """ControlGroup GroupBox Form LabeledContent ContentUnavailableView NavigationStack
        tabViewBottomAccessory TabSection ToolbarItem ToolbarItemGroup ToolbarSpacer toolbar
        DefaultToolbarItem safeAreaBar scrollEdgeEffectStyle Section ForEach Group badge
        HStack VStack ZStack Grid GridRow ArrangementView ViewThatFits GeometryReader Spacer"""),
    "Time and progress": (
        "Check interruption, restart, reduced motion and the settled frame",
        "AsyncImage TimelineView PhaseAnimator KeyframeAnimator ProgressView Gauge"),
    "Actions": (
        "Press, hold, leave, return, release outside, repeat and disable mid-press",
        """Button Link ShareLink HelpLink PasteButton RenameButton EditButton Stepper
        NavigationLink searchSuggestions DisclosureGroup WindowVisibilityToggle SettingsLink
        NewDocumentButton"""),
    "Selection and tracking": (
        "Hold, drag both ways, reach both ends, reverse in contact, cancel and re-grip during recoil",
        """Toggle Picker Slider DatePicker MultiDatePicker ColorPicker TabView Tab searchScopes
        NavigationSplitView inspector TableColumn HSplitView VSplitView"""),
    "Editing": (
        "Check focus, selection handles, dragging, composition, cancellation and first resumed key",
        "TextField SecureField TextEditor searchable"),
    "Collections and scrolling": (
        "Check long press, axis handoff, overscroll, capture loss and selection after release",
        """List OutlineGroup swipeActions refreshable Table TableRow DisclosureTableRow ScrollView ScrollViewReader
        LazyHStack LazyVStack LazyHGrid LazyVGrid"""),
    "Menus and presentations": (
        "Check opening, dragging, disabled targets, dismissal, interruption and focus return",
        """SharePreview Menu contextMenu ToolbarTitleMenu ToolbarOverflowMenu sheet popover alert
        confirmationDialog fullScreenCover presentationDetents fileImporter fileExporter fileMover"""),
    "Scenes and commands": (
        "Check host availability, keyboard routing and focus restoration on the supported OS",
        """CommandMenu CommandGroup SidebarCommands InspectorCommands ToolbarCommands TextEditingCommands
        TextFormattingCommands ImportFromDevicesCommands WindowGroup Window UtilityWindow MenuBarExtra
        Settings AlertScene DocumentGroup DocumentGroupLaunchScene DocumentLaunchView"""),
}

# Direct targets in reference/interaction/TouchTests.swift. These describe
# requested gestures only. Tab and TabView share one sequence. The progress
# indicator and detents on the sheet have no independent gesture assertion.
FIXTURES = {
    "native": {
        "Button": "hold and drag near and away",
        "Picker": "drag to last segment",
        "Slider": "hold and drag forward",
        "Toggle": "switch drags both ways",
    },
    "study": {
        "Button": "tap, hold, short drag and excursion",
        "Picker": "hold and repeated segmented drags both ways",
        "Slider": "hold and drag both ways at two speeds",
        "Toggle": "switch tap, midpoint hold and drags both ways",
    },
    "stepper": {"Stepper": "tap, hold, cross halves and leave before lift in both directions"},
    "transitions": {"Button": "interleaved short holds around maximum lift speed at three widths"},
    "dwell": {"Button": "six independent press durations, with release samples at three widths"},
    "retaps": {"Button": "single, double and triple taps during recoil at three widths"},
    "buttons": {"Button": "holds and outside lifts at three widths, with action counts"},
    "sliders": {"Slider": "rail tap and hold, overshoot and return, continuous and stepped"},
    "tabs": dict.fromkeys(("Tab", "TabView"), "tap, hold, drag both ways, edges and flicks"),
    "menus": {"Menu": "tap, hold and slide to command, disabled row and outside"},
    "presentations": {
        "sheet": "open, hold, pull and close",
        "Stepper": "single increment",
        "alert": "cancel action and reset",
        "fullScreenCover": "open and close",
    },
}


def inventory(groups):
    targets = [i for g in groups if not g.get("reference") for i in g["items"]]
    roles = {}
    for role, (_, names) in REVIEWS.items():
        for name in names.split():
            if name in roles:
                raise ValueError(f"Duplicate interaction review for {name}")
            roles[name] = role
    mismatch = set(roles) ^ {i["name"] for i in targets}
    if mismatch:
        raise ValueError(f"Reconcile interaction reviews with the catalog for {sorted(mismatch)}")
    tests = (ROOT / "reference/interaction/TouchTests.swift").read_text()
    for case, rows in FIXTURES.items():
        method = "Menu" if case == "menus" else case.title()
        variants = ("Gestures",) if case == "native" else ("Light", "Dark")
        if (not rows.keys() <= roles.keys()
                or any(f"func test{method}{variant}()" not in tests for variant in variants)):
            raise ValueError(f"Reconcile --{case} with TouchTests.swift and the catalog")

    # This is the static page plan, independent of any capture run.
    catalog = runpy.run_path(str(ROOT / "scripts/compare-catalog"))
    pages = catalog["inventory"]()
    cases = {**FIXTURES, "catalog": catalog["INTERACTIONS"],
             "accepted-paste": catalog["ACCEPTED_PASTE"]["testAcceptedPaste"][1]}
    if not cases["catalog"].keys() <= pages.keys():
        raise ValueError("Unknown component in the catalog gesture tests")
    sources = {}
    for path in RUST.rglob("*.rs"):
        for symbol in re.findall(r"^pub (?:struct|enum|type|trait) (Glass\w+)", path.read_text(), re.M):
            sources[symbol] = str(path.relative_to(ROOT))
    for item in targets:
        name = item["name"]
        yield {
            "component": name, "review": roles[name], "openCheck": item["check"],
            "rust": {api: sources[api.split("::")[0]] for api in item["rust"].split(", ")},
            "catalogEvidence": {os: item[os]["evidence"] for os in components.PLATFORMS if os in item},
            "staticFixture": pages[name],
            "scripted": {case: rows[name] for case, rows in cases.items() if name in rows},
        }


def catalog_results(files):
    """Associate successful XCTest cases with their own launch conditions.

    A static page can differ from the page on which the action was tested.
    A case result is evidence of simulator execution, never of port parity.
    """
    catalog = runpy.run_path(str(ROOT / "scripts/compare-catalog"))
    # Both paste studies target the same role. Validate them separately
    # and retain the duplicate-result guard when callers mix receipts.
    tests = {**catalog["TESTS"], **catalog["ACCEPTED_PASTE"]}
    records = {}
    studies = {}
    for path in files:
        data = json.loads(path.read_text())
        if not data.get("plan") or data.get("input") != "XCTest simulated touch and typing":
            raise ValueError(f"Expected compare-catalog --interactions output with a test plan at {path}")
        platforms = {receipt["platform"] for mode in data["modes"].values()
                     for receipt in mode.get("conditions", {}).values()}
        if len(platforms) != 1 or not platforms <= {"iOS", "iPadOS"}:
            raise ValueError(f"Missing or mixed platform conditions in {path}")
        platform, = platforms
        device = data.get("device", "").split(".")[-1].split("-")[0]
        if {"iPhone": "iOS", "iPad": "iPadOS"}.get(device) != platform:
            raise ValueError(f"Device and platform differ in {path}")
        for name, plan in data["plan"].items():
            if tests.get(name) != (plan["page"], plan["targets"]):
                raise ValueError(f"Test plan for {name} has changed since {path}")
            for mode, report in data["modes"].items():
                if mode not in ("light", "dark"):
                    raise ValueError(f"Unknown appearance in {path}")
                info = report.get("conditions", {}).get(name, {})
                status = report.get("tests", {}).get(name, "Missing")
                if status == "Passed" and (info.get("page") != plan["page"]
                        or info.get("appearance") != mode or not re.match(r"^(?:Version )?27\.", info.get("os", ""))):
                    status = "Unmatched conditions"
                result = dict(test=name, page=plan["page"], status=status, os=info.get("os"))
                if warnings := report.get("automationWarnings", {}).get(name):
                    result["automationWarnings"] = warnings
                if locale := data.get("simulatorLocale"):
                    result["simulatorLocale"] = locale
                for component in plan["targets"]:
                    if studies.setdefault(component, name) != name:
                        raise ValueError(f"Mixed test cases for {component}. Audit each study separately.")
                    device = records.setdefault(component, {}).setdefault(platform, {})
                    if mode in device:
                        raise ValueError(f"Duplicate result for {component} on {platform} in {mode}")
                    device[mode] = result
    # Independent light and dark receipts may be supplied in either order.
    # Fill absent slots only after rejecting any overlapping attempts.
    for platforms in records.values():
        for modes in platforms.values():
            case = next(iter(modes.values()))
            for mode in ("light", "dark"):
                modes.setdefault(mode, dict(test=case["test"], page=case["page"], status="Missing", os=None))
    return records


def passed_catalog(results):
    return all(results.get(platform, {}).get(mode, {}).get("status") == "Passed"
               for platform in ("iOS", "iPadOS") for mode in ("light", "dark"))


def shared_calls():
    # Direct source references only. A wrapper may also use these helpers
    # through another component. Do not infer per-control motion from imports.
    for base, paths, patterns in (
        (RUST, RUST.rglob("*.rs"), {"GlassSurface": r"GlassSurface::(?:new|at_strength)\(",
                                  "touch::on_drag": r"touch::on_drag\(",
                                  "touch::watch_drag": r"touch::watch_drag\(",
                                  "GlassControlPresentation": r"GlassControlPresentation::current\(",
                                  "grid.place": r"grid\.place\(",
                                  "GlassSpring": r"GlassSpring::", "spring::lift": r"spring::lift\("}),
        (WEB, WEB.glob("*.mjs"), {fn: rf"{fn}\(" for fn in
                                 ("controlProfile", "bindContact", "createSpring", "createLift",
                                  "controlLift", "dragSpeed", "selectionMotion", "watchGesture")}),
    ):
        files = {}
        for path in sorted(paths):
            if path.name in ("spring.rs", "spring.mjs", "tests.rs") or path.name.endswith(".test.mjs"):
                continue
            source = path.read_text()
            if base == RUST:
                # Remove top-level inline tests through their unindented brace.
                # A separate "mod tests;" can precede the actual implementation.
                source = re.sub(r"(?ms)^#\[cfg\(test\)\]\nmod tests \{.*?^\}", "", source)
            files[str(path.relative_to(base))] = re.sub(r"//.*|export function \w+", "", source)
        for helper, pattern in patterns.items():
            yield helper, [name for name, code in files.items() if re.search(r"\b" + pattern, code)]


def appkit_input(root=ROOT):
    # Historical input to GPUI. A fixture can contain several controls, so
    # don't assign every contact or Accessibility action to each of them.
    path = "evidence/interaction/touch/macos/touch.json"
    try:
        data = json.loads((root / path).read_text())
    except FileNotFoundError:
        # An ordinary checkout omits recordings. Malformed evidence still fails.
        return None
    actions = {case: Counter(row["action"][0] for row in rows) for case, rows in data["studies"].items()}
    return dict(path=path, os=data["macOS"], source=data["source"], actions=actions)


def binding_changes(points):
    """Report phases with observed binding changes, independently of the painted lens."""
    start, end = points[0], points[-1]
    prior = start.get("bindings")
    if not prior:
        return None
    changes = {}
    # afterRelease is also in releaseMotion when the full series is available.
    release = end.get("releaseMotion") or [end.get("afterRelease", {})]
    for phase, samples in (("hold", start.get("pressMotion", [])), ("move", points[1:-1]),
                           (end["phase"], [end]), ("after", release)):
        for sample in samples:
            if "bindings" not in sample:  # A coalesced sample has no independent reading.
                continue
            current = sample["bindings"]
            for name, value in current.items():
                if value != prior[name] and phase not in changes.setdefault(name, []):
                    changes[name].append(phase)
            prior = current
    return changes


def contact(points):
    """Use only recorded events. Do not infer movement across a gap from the lift position."""
    if (len(points) < 2 or points[0]["phase"] != "down" or points[-1]["phase"] not in ("up", "cancel")
            or any(p["phase"] != "move" for p in points[1:-1])):
        raise ValueError("Incomplete or mixed contacts")
    times = [p["seconds"] for p in points]
    if (times[0] != 0 or times[-1] <= 0 or any(x > y for x, y in zip(times, times[1:]))
            or any(not math.isfinite(p[k]) for p in points for k in ("seconds", "x", "y"))):
        raise ValueError("Invalid input coordinates or clock")
    start, end = points[0], points[-1]
    move = next((p for p in points[1:-1] if (p["x"], p["y"]) != (start["x"], start["y"])), None)
    return dict(bindingChanges=binding_changes(points), quietMs=round(1000 * (move or end)["seconds"], 3),
                moved=move is not None, end=end["phase"],
                lastMoveToEndMs=round(1000 * (times[-1] - times[-2]), 3) if move else None,
                pressReadings=len(start.get("pressMotion", [])), releaseReadings=len(end.get("releaseMotion", [])))


def traces(run):
    folders = sorted(run.glob("*/conditions.json"))
    if not folders:
        raise ValueError(f"No compare-touch recordings under {run}")
    for file in folders:
        conditions = json.loads(file.read_text())
        if (conditions.get("platform") not in ("iOS", "iPadOS")
                or not re.match(r"^(?:Version )?27\.", conditions.get("os", ""))):
            raise ValueError(f"Expected iOS or iPadOS 27.x at {file}")
        folder = file.parent
        paths = sorted([*folder.glob("gesture-*.json"), *folder.glob("[0-9][0-9]-*.json")])
        if not paths:
            raise ValueError(f"No contacts in {folder}")
        # Menus can handle commands in another window. Raw sequence numbers
        # are not reliable component IDs. Keep observations at fixture scope.
        yield dict(folder=str(folder), conditions=conditions,
                   contacts={p.name: contact(json.loads(p.read_text())) for p in paths})


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--json", action="store_true", help="include source and evidence paths for every target")
    parser.add_argument("--run", type=Path, action="append", default=[], help="a compare-touch output directory")
    parser.add_argument("--interactions", type=Path, action="append", default=[],
                        help="interactions.json from compare-catalog, repeat for the other device")
    args = parser.parse_args()
    rows = list(inventory(components.load_catalog()))
    records = catalog_results(args.interactions)
    for row in rows:
        if args.interactions:
            row["catalogTests"] = records.get(row["component"], {})
    calls = dict(shared_calls())
    appkit = appkit_input()
    captures = [r for run in args.run for r in traces(run)]
    if args.json:
        print(json.dumps(dict(components=rows, reviews={k: v[0] for k, v in REVIEWS.items()},
                              directReferences=calls, archivedAppKitInput=appkit, simulatorInput=captures), indent=2))
        return
    scopes = Counter(r["staticFixture"]["scope"] for r in rows)
    print(f"Static SwiftUI plan · {scopes['page']} assigned to pages · "
          f"{scopes['configured']} configured only · {scopes['excluded']} excluded")
    count = sum(bool(r["scripted"]) for r in rows)
    print(f"{len(rows)} components · {count} directed targets across the simulator suites · "
          f"{len(rows)-count} without a directed test here")
    if records:
        passed = sum(map(passed_catalog, records.values()))
        print(f"Catalog XCTest · {passed} of {len(records)} reported targets passed in both appearances on both devices")
        for name, result in records.items():
            if not passed_catalog(result):
                print(f"  {name} · missing or unsuccessful case in at least one run")
    print("The default compare-touch tests request standard/reduced motion. Other studies request light/dark.")
    print("Tab and TabView share a sequence. Scripted gestures alone provide no evidence of execution.")
    print("The tests request separate drags. Rapid taps test immediate re-contact. Re-grip later in recoil remains open.")
    for role, (checks, _) in REVIEWS.items():
        section = [r for r in rows if r["review"] == role]
        print(f"\n{role} ({len(section)}) · {checks}")
        missing = [r["component"] for r in section if not r["scripted"]]
        if missing:
            print("  No direct test · " + ", ".join(missing))
        for row in section:
            for case, gestures in row["scripted"].items():
                mode = {"native": "compare-touch", "catalog": "compare-catalog --interactions",
                        "accepted-paste": "compare-catalog --accepted-paste"}.get(
                    case, "compare-touch --" + case)
                print(f"  {row['component']} · {mode} · {gestures}")
    print("\nShared glass, input and motion · direct references in crates/glassloom/src and ports/web")
    for helper, files in calls.items():
        print(f"  {helper} · {', '.join(files)}")
    if appkit is None:
        print("\nArchived AppKit input unavailable. No Mac recording graded.")
    else:
        print(f"\nArchived macOS {appkit['os']} · {appkit['source']} · event counts by fixture")
        for case, actions in appkit["actions"].items():
            print(f"  {case} · " + ", ".join(f"{action} {n}" for action, n in actions.items()))
    print(f"\nXCTest simulator input · {len(captures)} supplied recordings")
    if captures:
        print("Quiet time runs from down to first displacement or end. Counts describe input only.")
    for run in captures:
        c = run["conditions"]
        events = list(run["contacts"].values())
        print(f"  {c['platform']} {c['os']} · {c['device']} · {c['fixture']} · {c['backdrop']} · "
              f"Reduce Motion {c['reduceMotion']} · {len(events)} contacts · "
              f"{sum(p['quietMs'] >= 400 for p in events)} quiet ≥400 ms · "
              f"{sum(p['moved'] for p in events)} moved · {sum(p['end']=='cancel' for p in events)} cancelled")
        changes = Counter((name, phase) for p in events for name, phases in (p["bindingChanges"] or {}).items()
                          for phase in phases)
        if changes:
            print("    Contacts with binding changes · " + ", ".join(
                f"{name} {phase} {n}" for (name, phase), n in sorted(changes.items())))


if __name__ == "__main__":
    main()
