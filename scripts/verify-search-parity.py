"""Regrade search completion, recovery, keyboard geometry and rapid tab changes."""
import argparse
import itertools
import json
from pathlib import Path
import runpy

HERE = Path(__file__).resolve().parent
EVIDENCE = HERE.parent / "evidence"
ROOT = EVIDENCE / "interaction/search"
CONVERGENCE = ROOT.parent / "convergence"
PROOF = EVIDENCE / "verification/search-parity"
ENGINES = ("chromium", "firefox", "webkit")
THEMES = ("light", "dark")


def load(name):
    return runpy.run_path(str(HERE / (name + ".py")))


def read(path):
    return json.loads(path.read_text())


def desktop(search):
    windows = load("verify-windows-search-scroll")
    toolbar = load("verify-toolbar-search")
    composition = load("verify-toolbar-composition")
    speech = load("verify-toolbar-speech")
    toolbar["native"](toolbar["ROOT"] / "swiftui")
    scores = {"mac": [], "windows": [], "linux": []}
    for theme in THEMES:
        mac = search["mac"](ROOT, theme)
        assert mac == read(ROOT / "results.json")[theme]
        scores["mac"].append(mac["score"])
        folder = ROOT / "windows" / theme
        win = windows["search"](folder, theme)
        assert win == read(folder / "results.json") and win["access"]["states"] == 9
        scores["windows"].append(win["score"])
        folder = ROOT / "linux" / theme
        linux = search["linux"](folder, theme)
        assert linux == read(folder / "results.json")
        scores["linux"].extend(run["score"] for run in linux.values())
        for platform in ("mac", "windows"):
            toolbar["replay"](toolbar["ROOT"] / platform / theme / "search", 1, platform)
        composition["grade"](composition["ROOT"] / "mac" / theme / "composition", True, 1, theme == "dark")
        for scale in (1, 2):
            toolbar["replay"](toolbar["ROOT"] / "linux/wayland" / theme / str(scale), scale, "linux")
            composition["grade"](composition["ROOT"] / "wayland" / theme / str(scale), False, scale, theme == "dark")
    for scale in (1, 1.25, 1.5, 2):
        toolbar["replay"](toolbar["ROOT"] / "linux/x11" / str(scale), scale, "linux")
    spoken = sum(speech["grade"](toolbar["ROOT"] / "speech" / f"{backend}-{scale}", backend, scale, client="search")
                 for backend, scale in itertools.product(("x11", "wayland"), (1, 2)))
    result = {}
    for platform, entries in scores.items():
        for score in entries:
            assert score["native_submits"] == 3 and score["glassloom_submits"] == 2
            assert score["different_scope_highlights"] == ["water", "filtered", "narrow", "miss", "delete", "submit", "clear"]
        result[platform] = dict(library_states=sum(s["query_scope_results_and_focus"] for s in entries),
                                toolbar_states=len(entries) * len(toolbar["EDITS"]),
                                **{k: max(s[k] for s in entries) for k in entries[0] if k.startswith("max_")})
    result["linux"]["orca"] = spoken
    return result


def mobile():
    apple = CONVERGENCE / "search-apple"
    assert load("check-search-tabs")["measure"]() == (apple / "expansion.csv").read_text()
    release = load("check-search-return")
    assert not release["grade"](read(release["PROOF"] / "after.json"))
    result = {}
    for device in ("phone", "pad"):
        ref = read(apple / f"{device}.json")
        report = read(CONVERGENCE / "search-mobile/compact" / f"{device}.json")
        assert report["runtime"] == "27.3" and report["submitted"] == "Lake Cove"
        states = report["frames"]
        assert ref["focused"]["Find places"]["focused"]
        assert ref["focused"]["keyboard"]["rect"] == states["editing"]["keyboard"]
        assert states["editing"]["field"] == states["typed"]["field"]
        assert states["start"]["search"] == states["returned"]["search"]
        def errors(a, b):
            return [round(x-y, 2) for x, y in zip(a, b, strict=True)]
        start = errors(states["start"]["search"], ref["start"]["Search" if device == "phone" else "Search tab"]["rect"])
        selected = errors(states["selected"]["field"], ref["selected"]["Find places" if device == "phone" else "Search"]["rect"])
        editing = errors(states["editing"]["field"], ref["focused"]["Find places"]["rect"])
        if device == "phone":
            assert start == selected == [0]*4
            assert editing == errors(states["editing"]["close"], ref["focused"]["Close"]["rect"])
            assert editing == [0, -states["editing"]["accessory"][3], 0, 0] == [0, -68, 0, 0]
        else:
            assert start == [-.2, -4, .5, 8] and selected == [-4, -4, 8, 8]
            assert editing == [0]*4 and states["selected"]["field"] == states["outside"]["field"]
        result[device] = dict(start_delta=start, selected_delta=selected, editing_delta=editing)
    return result


def submissions(search, folder):
    report = read(folder / "submission.json")
    site = read(folder / "browser.json")
    assert set(report["reports"]) == set(site) == set(ENGINES)
    native = read(ROOT / "results.json")["light"]["swiftui"]["frames"]
    for engine, trace in report["reports"].items():
        for (name, query), state in zip(search["STATES"].items(), trace["states"], strict=True):
            scope, rows, submits = search["expected"](name, False)
            options = [search["PLACES"][i] for i in rows[:native[name]["visible_suggestions"]]]
            selected = [options[search["HIGHLIGHT"][name]]] if name in search["HIGHLIGHT"] else []
            assert state == dict(name=name, query=query, scope=scope, count=len(rows), submits=submits,
                                 presented=name not in search["CLOSED"], expanded=bool(options), options=options,
                                 selected=selected, highlight=selected[0] if selected else None), state
        assert trace["final"] == [dict(query="Lagoon", scope=0, completion="Lagoon"),
                                  dict(query="la", scope=1, completion=None),
                                  dict(query="Lake", scope=1, completion="Lake")]
        host = site[engine]
        assert host["version"] == trace["version"] and host["library"]["states"] == len(native)
        assert host["toolbar"]["accepted"] == ["Lagoon", "Lyon", "Lake", "Lake"]
        assert host["toolbar"]["compared"] == 43 and host["touch"] and host["recovery"]
    return report["package"]


def web(folder, package):
    replay = read(folder / "trajectory.json")
    assert replay["package"] == package and replay["samples"] == [38]*3
    assert [row["engine"] for row in replay["browsers"]] == list(ENGINES)
    maxima, means = [], []
    for browser in replay["browsers"]:
        for trial in (browser["edges"], *browser["repeats"]):
            assert set(trial) == {"leadingLeft", "leadingRight", "searchLeft", "searchRight"}
            for result in trial.values():
                assert result["count"] == 38 and 0 <= result["mae"] <= result["max"]
                maxima.append(result["max"])
                means.append(result["mae"])
        for direction in ("ltr", "rtl"):
            actions = browser["820"][direction]["actions"]["touchscreen"]
            for name in ("restore16", "restore290", "regrip290", "regrip355"):
                assert actions[name] == ["selected", "trips"]
            assert actions["regrip16"] == actions["regrip600"] == ["editing", "trips"]
            assert actions["restore600"] == ["tabs", "trips"]
        for width, hz in itertools.product(("402", "820"), ("60", "120")):
            updates = browser["updates"][width][hz]
            assert updates["sameStyle"] == updates["sameTarget"] == 0
    assert len(maxima) == 36 and max(maxima) < 37 and max(means) < 5.1
    disabled = [json.loads(line) for line in (folder / "disabled.jsonl").read_text().splitlines()]
    assert len(disabled) == 12
    assert {(r["engine"], r["mode"], r["reducedMotion"]) for r in disabled} == set(
        itertools.product(ENGINES, ("touch", "keyboard"), ("no-preference", "reduce")))
    for row in disabled:
        assert row["stage"] == "selected" and not row["inert"]
        assert row["focus"] == ("outside" if row["mode"] == "keyboard" else "")
    return dict(package=package, browsers=len(ENGINES), max_edge_error=max(maxima),
                max_edge_mae=max(means), disabled_exits=len(disabled))


def verify(folder):
    search = load("verify-search")
    return dict(desktop=desktop(search), mobile=mobile(), web=web(folder, submissions(search, folder)))


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Run with assertions enabled")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check-recorded", action="store_true")
    parser.add_argument("--web", type=Path, default=PROOF)
    args = parser.parse_args()
    result = verify(args.web)
    if args.check_recorded:
        assert result == read(PROOF / "results.json")
    elif args.web == PROOF:
        (PROOF / "results.json").write_text(json.dumps(result, indent=2)+"\n")
    print(result)
