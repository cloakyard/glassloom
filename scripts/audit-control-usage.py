#!/usr/bin/env python3
"""Inventory desktop Rust references. Pass --write to refresh desktop.json."""
import argparse
import json
import re
import runpy
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CRATE = ROOT / "crates/glassloom"
OUTPUT = ROOT / "evidence/performance/control-usage/desktop.json"
APPS = set("almanac atlas daybreak dispatch folio notebook palette postcard quill studio waypoints".split())
SHAPES = "Rectangle RoundedRectangle UnevenRoundedRectangle Circle Ellipse Capsule".split()
# Avoid counting navigation helpers as buttons, every menu as overflow, etc.
SIGNALS = {
    "Button": "GlassButton::new",
    "SettingsLink": "GlassSettingsWindow+GlassButton::new(.show_settings)",
    "PasteButton": "GlassFieldClipboard.has_text",
    "NewDocumentButton": "GlassDocumentGroup+NewDraft",
    "ImportFromDevicesCommands": "GlassCommandGroup+TakePhoto",

    "Menu": "GlassMenu::new",
    "contextMenu": "GlassMenu.on_context_menu",
    "ToolbarOverflowMenu": "GlassAdaptiveToolbar GlassToolbar::titled GlassToolbar::search GlassToolbar::adaptive",
    "DefaultToolbarItem": "GlassDefaultToolbarItem GlassToolbar.default_item",
    "ShareLink": "GlassShareLink",
    "sheet": "GlassSheet::present",
    "alert": "GlassSheet::alert",
    "confirmationDialog": "GlassSheet::destructive_confirmation",
    "badge": "GlassListRow.badge",
    "OutlineGroup": "GlassListRow.children([",
    "DisclosureGroup": "GlassListRow.children([",
    "ForEach": "GlassListSection.rows",
    "GlassEffectContainer": " ".join("GlassSurface." + name for name in
        ("horizontal_group", "vertical_group", "horizontal_pair", "circle_trio", "circle_trio_with_gaps")),
    "DefaultGlassEffectShape": "GlassSurface::default_shape GlassSurface::default_shape_at_strength",
    **{name: "GlassShape::" + name for name in SHAPES},
}
# A qualified call or a method on a receiver whose type could be inferred.
BUILDERS = set("divider spacer bottom_accessory scopes suggestions visibility_toggle "
               "launch_scene review relative".split())
PROXIES = set("InspectorCommands ToolbarCommands ToolbarItem toolbar ToolbarOverflowMenu OutlineGroup DisclosureGroup "
              "LazyHGrid LazyVGrid LazyHStack LazyVStack contextMenu ForEach".split())
LEXEMES = re.compile(r"""//[^\n]*|/\*.*?\*/|'(?:\\.|[^'\\])'|r(#+)".*?"\1""" r'|"(?:\\.|[^"\\])*"', re.S)
TESTS = re.compile(r'^#\[cfg\(test\)\]\s*(?:pub\s+)?mod\s+\w+\s*(?:;|\{.*?^\})', re.M | re.S)
IMPORTS = re.compile(r'\buse\s+[^;]+;')
TOKEN = re.compile(r'\bGlass\w+(?:::\w+)?|\.\w+(?=\s*\()')
DEFINITION = re.compile(r'\b(?:struct|enum|type|trait)\s+(Glass\w+)\b')
BUTTON_CALLBACK = re.compile(r'\bGlassButton::new\s*\([^,();{}]*,[^,();{}]*,\s*(?:move\s*)?\|[^|]*\|')
CALL_TOKEN = re.compile(r'[()]|\.\s*show_settings\s*(?=\()')
MODULE = re.compile(r'^\s*#\[path\s*=\s*"([^"]+\.rs)"\]\s*mod\s+\w+;', re.M)
INCLUDE = re.compile(r'^\s*include!\(\s*"([^"]+\.rs)"\s*\)', re.M)


def opens_settings(text):
    """Recognize a direct button callback in the stripped, alias-expanded source."""
    for callback in BUTTON_CALLBACK.finditer(text):
        # Nested calls such as link.update(...) belong to the callback. A
        # sibling menu handler or a later modifier must not count as a link.
        depth = 1
        for token in CALL_TOKEN.finditer(text, callback.end()):
            if token[0].startswith("."):
                return True
            depth += 1 if token[0] == "(" else -1
            if not depth:
                break
    return False


def collect(files, name=None, owners=None):
    refs = set()
    for path in files:
        text = TESTS.sub(" ", LEXEMES.sub(" ", path.read_text()))
        aliases = re.findall(r"\b(Glass\w+)\s+as\s+(\w+)", text)
        text = IMPORTS.sub(" ", text)
        for symbol, alias in aliases:
            text = re.sub(rf"\b{alias}\b", symbol, text)
        if "show_settings" in text and opens_settings(text):
            refs.add("GlassButton::new(.show_settings)")
        # A plain .children call often belongs to a GPUI div, e.g. in library.
        if re.search(r"\.children\(\s*\[", text):
            refs.add(".children([")
        if owners is not None:
            for symbol in DEFINITION.findall(text):
                owners[symbol].add(name)
        # Host actions distinguish these recipes from any command group or open document.
        refs.update(re.findall(r"\b(?:TakePhoto|NewDraft)\b", text))
        # GlassContainerShape::relative takes a color. GPUI's no-argument
        # layout modifier can appear alongside unrelated container geometry.
        refs.update(TOKEN.findall(re.sub(r"\.relative\s*\(\s*\)", " ", text)))
    refs.update({s.split("::")[0] for s in refs if "::" in s})
    return refs


def example_sources(main):
    """Follow shared Rust scenes from each consumer, including nested imports."""
    pending, files = [main], set()
    while pending:
        path = pending.pop()
        if path in files or not path.is_relative_to(main.parent):
            continue
        files.add(path)
        text = path.read_text()
        for rel in MODULE.findall(text) + INCLUDE.findall(text):
            pending.append((path.parent / rel).resolve())
    return files


def consumers():
    starters = runpy.run_path(str(ROOT / "scripts/install"))["STARTERS"]
    groups = {key: {} for key in ("starters", "apps", "studies", "tests", "modules")}
    owners = defaultdict(set)
    base = CRATE / "examples"
    for main in sorted(base.glob("*.rs")):
        name = main.stem
        slug = name.replace("_", "-")
        if slug in starters:
            files = [base / f for f in starters[slug] if f.endswith(".rs")]
            groups["starters"][slug] = collect([main, *files])
        else:
            group = "apps" if name in APPS else "studies"
            groups[group][name] = collect(example_sources(main))
    if groups["apps"].keys() != APPS or groups["starters"].keys() != starters.keys():
        raise ValueError("Review starter and app classifications")
    for test in sorted((CRATE / "tests").glob("*.rs")):
        groups["tests"][test.stem] = collect([test])
    modules = defaultdict(list)
    src = CRATE / "src"
    for path in sorted(src.rglob("*.rs")):
        if path.name != "tests.rs" and "tests" not in path.relative_to(src).parts:
            modules[Path(path.relative_to(src).parts[0]).stem].append(path)
    for name, files in modules.items():
        groups["modules"][name] = collect(files, name, owners)
    return groups, owners


def matches(signal, refs):
    if "+" in signal:
        return all(symbol in refs for symbol in signal.split("+"))
    if "." in signal:
        owner, method = signal.split(".")
        return owner in refs and "." + method in refs
    return signal in refs


def view_commands():
    # Notebook constructs the whole View menu. Follow its actual group composition.
    source = LEXEMES.sub(" ", (CRATE / "src/commands.rs").read_text())
    body = re.search(r"pub fn view\(\) -> Self \{(.*?)\}", source, re.S)
    if not body:
        raise ValueError("Review the GlassCommandMenu::view factory")
    return set(re.findall(r"\.group\((GlassCommandGroup::\w+)\(\)\)", body[1]))


def classify(name, rust, view_groups):
    signals = SIGNALS.get(name, rust.replace(",", "")).split()
    if rust in view_groups:
        return "proxy", [rust, "GlassCommandMenu::view"]
    if name.startswith("Lazy"):
        suffix = ".lanes" if name.endswith("Grid") else ".items"
        signals = [s + suffix for s in signals]
    for signal in signals.copy():
        owner, _, method = signal.partition("::")
        if method in BUILDERS:
            signals.append(owner + "." + method)
    proxy = name in PROXIES or any("." in s or "+" in s for s in signals)
    return ("proxy" if proxy else "symbol"), signals


def inventory():
    groups, owners = consumers()
    view_groups = view_commands()
    rows = []
    for section in json.loads((ROOT / "docs/swiftui-components.json").read_text()):
        for entry in section["items"]:
            if not entry.get("rust"):
                continue
            name = entry["name"]
            kind, signals = classify(name, entry["rust"], view_groups)
            symbols = set(re.findall(r"Glass\w+", entry["rust"]))
            if not symbols <= owners.keys():
                raise ValueError(f"Check missing definitions for {symbols - owners.keys()}")
            row = dict(name=name, group=section["title"], priority=entry["priority"],
                       rust=entry["rust"], kind=kind, signals=signals,
                       owners=sorted(set.union(*(owners[s] for s in symbols))))
            for channel, consumers_by_name in groups.items():
                if not signals:
                    row[channel] = None
                    continue
                row[channel] = []
                for key, refs in sorted(consumers_by_name.items()):
                    for signal in signals:
                        owner = re.split(r"::|[.+]", signal)[0]
                        if channel == "modules" and key in owners[owner]:
                            continue
                        if matches(signal, refs):
                            row[channel].append(key)
                            break
            rows.append(row)
    return {"consumers": {k: sorted(v) for k, v in groups.items()}, "entries": rows}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true")
    args = parser.parse_args()
    report = inventory()

    def dump(data):
        return json.dumps(data, ensure_ascii=False)

    text = ('{\n  "consumers": ' + dump(report["consumers"]) + ',\n  "entries": [\n    '
            + ',\n    '.join(map(dump, report["entries"])) + '\n  ]\n}\n')
    if args.write:
        OUTPUT.parent.mkdir(parents=True, exist_ok=True)
        OUTPUT.write_text(text)
    elif not OUTPUT.exists() or OUTPUT.read_text() != text:
        raise SystemExit("Desktop inventory changed. Review and regenerate with --write.")
    rows = report["entries"]
    print(len(rows), "catalog rows")
    print(len({s for r in rows for s in re.findall(r"Glass\w+", r["rust"])}),
          "mapped types in", len({m for r in rows for m in r["owners"]}), "modules")
    counts = [len(r["starters"]) + len(r["apps"]) for r in rows if r["signals"]]
    print("Apps and starters", sum(n > 1 for n in counts), "repeated,",
          counts.count(1), "single,", counts.count(0), "unmatched")
    for channel, keys in report["consumers"].items():
        print(channel, len(keys), "consumers,", sum(bool(r[channel]) for r in rows), "rows referenced")
    print("Unresolved", [r["name"] for r in rows if r["kind"] == "unresolved"])


if __name__ == "__main__":
    main()
