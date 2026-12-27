#!/usr/bin/env python3
"""Build an offline review from compare-slider-motion --stepped and --travel runs.

Supply --stepped and/or --continuous for the original recordings. To compare a
revision, supply its --candidate-stepped and/or --candidate-continuous folder.
Add --paired with a compare-slider-pacing archive to share a reference between builds.
Add --regrip to inspect the return and catch at both buffering depths.
This reads the measured row from each frame. It never packs or changes a run.
"""
import argparse
import base64
import gzip
import io
import json
from pathlib import Path
import runpy

import numpy as np
from PIL import Image

motion = runpy.run_path(str(Path(__file__).with_name("verify-slider-motion.py")))
STEPPED = {"rest": (25, 1), "lift": (25, 1),
           **{f"drag-{i}": (25 if i % 2 else -75, 10) for i in range(8)}, "release": (25, 1)}
MODES = ("swiftui", "smooth", "smooth-double", "layer", "normal", "smooth-reduced")


def measurement_rows(folder, count):
    """Prefer verified compact captures. Fall back to raw 400 × 80 BGRA crops."""
    sections = folder / "sections.png"
    if sections.is_file():
        with Image.open(sections) as image:
            if image.size != (400, count):
                raise ValueError(f"Wrong number or width of sections in {folder}")
            return np.asarray(image.convert("RGB"))
    atlas = folder / "frames.webp"
    if atlas.is_file():
        ids = np.fromfile(folder / "frame-index.bin", dtype="<u2")
        if len(ids) != count:
            raise ValueError(f"Frame index does not match the clock in {folder}")
        # Read only row 32 of each tile. The regular packer also writes
        # when raw frames are present, so do not invoke it here.
        with Image.open(atlas) as image:
            if image.width != 4000 or image.height != 80 * (int(ids.max()) // 10 + 1):
                raise ValueError(f"Unexpected 10-column atlas in {folder}")
            rows = np.asarray(image.convert("RGB"))[32::80].reshape(-1, 400, 3)
            return rows[ids]
    raw = folder / "frames.bgra"
    if raw.is_file():
        pixels = np.memmap(raw, dtype=np.uint8, mode="r")
    else:
        with gzip.open(folder / "frames.bgra.gz", "rb") as stream:
            pixels = np.frombuffer(stream.read(count * 400 * 80 * 4 + 1), dtype=np.uint8)
    if pixels.size != count * 400 * 80 * 4:
        raise ValueError(f"Frame length does not match the clock in {folder}")
    return pixels.reshape(count, 80, 400, 4)[:, 32, :, 2::-1]


def timing(name, event, times, widths, centers):
    """First observed crossing relative to the relevant pointer command, in ms."""
    commands = event["times"]
    start = commands[0]
    if name == "back":
        window = np.flatnonzero((times >= start - 40) & (times <= start + 70))
        if not len(window):
            return None
        return float(times[window[np.argmax(centers[window])]] - start)
    if name in ("lift", "relift", "release", "drop"):
        # Nominal resting and held widths are 19 and 26 pt.
        crossed = widths >= 22.5 if name in ("lift", "relift") else widths <= 22.5
    else:
        start = commands[len(commands) // 2 - 1]
        midpoint = (event["from"] + event["to"]) / 2 - 180
        crossed = centers >= midpoint if event["to"] > event["from"] else centers <= midpoint
    hit = np.flatnonzero((times >= start) & (times < event["end"]) & crossed)
    return float(times[hit[0]] - start) if len(hit) else None


def recording(folder, theme, mode, stepped):
    info = json.loads((folder / "timeline.json").read_text())
    if (info["scale"] != 2 or not info["key"] or info["dark"] != (theme == "dark")
            or info["schedule"] != mode or info["increaseContrast"]
            or info["reduceTransparency"] or info["reduceMotion"]):
        raise ValueError(f"Unexpected 2× window or schedule in {folder}")
    times = np.asarray(info["frames_ms"], dtype=float)
    if len(times) < 2 or not np.isfinite(times).all() or not (np.diff(times) > 0).all():
        raise ValueError(f"Invalid frame order in {folder}")
    plan = STEPPED if stepped else motion["PLAN"]
    if [event["name"] for event in info["events"]] != list(plan):
        raise ValueError(f"Unexpected slider gestures in {folder}")
    rows = measurement_rows(folder, len(times))
    widths, centers = np.asarray([motion["thumb_row"](row) for row in rows]).T
    events = {}
    previous, origin = -np.inf, 205 if stepped else 180
    for event in info["events"]:
        name = event["name"]
        commands = event["times"]
        target, count = plan[name][:2]
        if (event["from"], event["to"], len(commands)) != (origin, 180 + target, count):
            raise ValueError(f"Unexpected {name} command path in {folder}")
        if (not np.isfinite([*commands, event["end"]]).all()
                or not (np.diff(commands) > 0).all() or commands[0] < previous
                or commands[-1] >= event["end"]):
            raise ValueError(f"Invalid command order in {folder}")
        previous, origin = event["end"], event["to"]
        if name == "rest":
            continue
        if not times[0] < commands[0] < times[-1]:
            raise ValueError(f"Missing frames around {name} in {folder}")
        lag = timing(name, event, times, widths, centers)
        events[name] = {"start": commands[0], "last": commands[-1], "end": event["end"],
                        "timing": lag}
    return trace(info["os"], events, times, centers, widths, rows)


def trace(os_version, events, times, centers, widths, rows):
    # Lossless PNG with one row per presentation, including unchanged frames.
    png = io.BytesIO()
    Image.fromarray(rows).save(png, format="PNG")
    return {"os": os_version, "events": events, "frames": np.column_stack((times, centers, widths)).tolist(),
            "pixels": base64.b64encode(png.getvalue()).decode("ascii")}


def study(root, stepped):
    captures = {}
    for order in ("first", "reverse", "reduced"):
        for theme in ("light", "dark"):
            directory = root / order / theme
            for mode in MODES:
                folder = directory if mode == "smooth-reduced" else directory / mode
                if (order == "reduced") != (mode == "smooth-reduced"):
                    continue
                if (folder / "timeline.json").is_file():
                    key = f"{order}/{theme}"
                    captures.setdefault(key, {})[mode] = recording(folder, theme, mode, stepped)
    if not captures:
        raise ValueError(f"No slider recordings in {root}")
    for key, modes in captures.items():
        if not key.startswith("reduced/") and ("swiftui" not in modes or len(modes) < 2):
            raise ValueError(f"Missing paired SwiftUI or GPUI capture in {root / key}")
    return captures


def regrip_trace(verify, folder, theme, mode):
    run, _ = verify["recording"](folder, theme, mode)
    events = {}
    for i, leg in enumerate(run.legs):
        start = leg["catch"]
        events[f"catch-{i}"] = dict(start=start, last=start, end=start + verify["WINDOW_MS"],
                                    gap=leg["gap"], pause=leg["drop"] - run.events[f"drag-{i}"][-1],
                                    minimum=leg["trough"])
    return trace(run.os, events, run.times, run.center, run.width, run.rows)


def shared_reference(root, stepped, regrip=None):
    # In the alternating three-window study the two probes used the same
    # schedule. Build identity comes from the archive, not a mode name.
    hashes = json.loads((root / "builds.json").read_text())
    if not hashes.get("before") or not hashes.get("after") or hashes["before"] == hashes["after"]:
        raise ValueError("Expected two distinct probe builds")
    # Load once per study. The verifier uses the raw frame reader here.
    if regrip:
        verify = runpy.run_path(str(Path(__file__).with_name("verify-slider-regrip.py")))
    style = regrip or ("stepped" if stepped else "continuous")
    mode = "smooth" if style == "regrip" else "smooth-double"

    def read(folder, theme, mode):
        return (regrip_trace(verify, folder, theme, mode) if regrip
                else recording(folder, theme, mode, stepped))

    variants = {"pairedPrior": {}, "pairedCandidate": {}}
    for order in ("first", "reverse"):
        for theme in ("light", "dark"):
            key = f"{order}/{theme}"
            folder = root / style / key
            native = read(folder / "swiftui", theme, "swiftui")
            for name, version in (("pairedPrior", "before"), ("pairedCandidate", "after")):
                variants[name][key] = {
                    "swiftui": native,
                    mode: read(folder / version, theme, mode),
                }
    return variants


def write_report(studies, output):
    versions = {run["os"] for variants in studies.values() for study in variants.values()
                for group in study.values() for run in group.values()}
    if len(versions) != 1:
        raise ValueError("Use a common OS for paired slider recordings")
    # Never parse a capture label as markup, including an embedded script end tag.
    data = json.dumps({"os": versions.pop(), "studies": studies}, separators=(",", ":"),
                      allow_nan=False).replace("<", "\\u003c")
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(PAGE.replace("CAPTURES", data), encoding="utf-8")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("stepped", "continuous"):
        parser.add_argument("--" + name, type=Path)
        parser.add_argument("--candidate-" + name, type=Path)
    parser.add_argument("--paired", type=Path, help="Shared SwiftUI reference from compare-slider-pacing")
    parser.add_argument("--regrip", type=Path, help="Paired interrupted returns from compare-slider-pacing --regrip")
    parser.add_argument("--output", type=Path, default=Path("target/slider-motion.html"))
    args = parser.parse_args()
    if not (args.regrip or args.stepped or args.continuous) or args.output.suffix.lower() != ".html":
        parser.error("Supply a motion study and an HTML destination")
    studies = {}
    for name in ("stepped", "continuous"):
        original, candidate = getattr(args, name), getattr(args, "candidate_" + name)
        if candidate and not original:
            parser.error(f"Provide --{name} with --candidate-{name}")
        if original:
            studies[name] = {"prior": study(original, name == "stepped")}
            if candidate:
                studies[name]["candidate"] = study(candidate, name == "stepped")
            if args.paired:
                studies[name].update(shared_reference(args.paired, name == "stepped"))
    if args.regrip:
        for kind in ("regrip", "regrip-double"):
            studies[kind] = shared_reference(args.regrip, False, kind)
    write_report(studies, args.output)
    print(args.output)


PAGE = r"""<!doctype html>
<html lang="en">
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'; img-src data:">
<title>Glassloom · Slider motion</title>
<style>
*{box-sizing:border-box}
:root{--bg:#f2f2f7;--panel:white;--ink:#19191e;--muted:#585e68;--hair:#dedee5;--accent:#006b68;--focus:#0063c5;
 --prior:#a8490b;--ref:#34353f;--fresh:#4551b4;--wash:#e8f2fc;color-scheme:light;
 font:16px/1.42 -apple-system,system-ui,sans-serif;font-variant-numeric:tabular-nums;background:var(--bg);color:var(--ink)}
:root[data-dark=true]{--bg:#101013;--panel:#1c1c1e;--ink:#fafafa;--muted:#b6b7c1;--hair:#383840;--accent:#58e2d2;--focus:#91c4ff;
 --prior:#ffb477;--ref:#f3f3fc;--fresh:#aeb5ff;--wash:#142d43;color-scheme:dark}
body{max-width:1230px;margin:auto;padding:clamp(16px,3vw,40px)}
h1,h2,p,figure{margin:0}
header,.heading,.row,.scrub,.choice,.meta{display:flex;align-items:center;justify-content:space-between;gap:10px}
header{font-size:.85rem;flex-wrap:wrap;color:var(--muted)}
header strong{display:flex;align-items:center;gap:9px;color:var(--ink);font-weight:650}
header svg{color:var(--accent)}
.heading{margin:14px 0 18px;flex-wrap:wrap}
h1{font-weight:680;letter-spacing:-.05em;font-size:clamp(2rem,4.2vw,2.75rem);line-height:1.12}
h2{font-size:1.15rem;font-weight:625;letter-spacing:-.02em}
small,p,footer{color:var(--muted)}
.heading p{margin-top:5px}
button,select,input,summary{cursor:pointer;color:inherit;font:inherit;touch-action:manipulation}
button,select{appearance:none;min-height:44px;border:0;border-radius:16px;background:none}
button{font-weight:550;padding:0 16px}
button:focus-visible,select:focus-visible,input:focus-visible,summary:focus-visible{outline:3px solid var(--focus);outline-offset:2px}
button:active{color:var(--focus)}
select:disabled{cursor:default;opacity:.8}
.choice{gap:0;background:var(--hair);border-radius:24px;padding:0 3px}
.choice button{position:relative;isolation:isolate;font-size:.9rem}
.choice [aria-pressed=true]:before{content:"";position:absolute;inset:4px 0;z-index:-1;background:var(--panel);box-shadow:0 1px 4px #0001;border-radius:20px}
main,.card{background:var(--panel);border-radius:22px;padding:clamp(15px,2vw,24px)}
.controls{display:grid;grid-template-columns:1fr 1fr .85fr .86fr 1.45fr 1.55fr;gap:9px}
label{display:grid;position:relative;gap:4px;font-size:.78rem;color:var(--muted);font-weight:530;min-width:0}
select{font-size:.91rem;padding:0 26px 0 11px;color:var(--ink);font-weight:460;width:100%;text-overflow:ellipsis;
 min-width:0;border:1px solid var(--hair);box-shadow:0 2px 6px #00000006;background:var(--panel);border-radius:13px}
label:after{content:"";position:absolute;width:6px;height:6px;bottom:20px;right:13px;transform:rotate(45deg);
 border-bottom:1.8px solid;border-right:1.8px solid;pointer-events:none}
.row{flex-wrap:wrap;margin:19px 0 10px}
#chart{display:block;width:100%;height:clamp(205px,28vh,310px);cursor:crosshair;touch-action:pan-y;font-size:12px;user-select:none;overflow:visible}
.scrub{margin-top:6px}
#play{min-width:44px;padding:0;display:grid;place-items:center;border-radius:50%;background:var(--wash);color:var(--focus)}
input{margin:0;min-width:0;flex:1;accent-color:var(--focus);height:44px}
#clock{text-align:right;min-width:78px;font-size:.92rem;font-weight:530}
#lanes{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,240px),1fr));gap:12px;margin:14px 0}
.card{min-width:0;padding:17px}
.card h2{display:flex;align-items:center;gap:8px;font-size:1rem;color:var(--color)}
.card h2:before{content:"";width:22px;border-top:3px solid}
.card.native h2:before{width:9px;height:9px;background:currentColor;border:0;border-radius:50%}
.card.prior:not(.native) h2:before{border-top-style:dashed}
.meta{margin-top:5px;gap:4px;flex-wrap:wrap}
.meta strong{font-size:1.33rem;letter-spacing:-.02em;font-weight:570}
.strip{position:relative;margin:10px 0;border-radius:9px;overflow:hidden;background:var(--bg)}
canvas{display:block;width:100%;height:96px}
.strip i{position:absolute;left:0;right:0;top:var(--line);border-top:1px solid white;box-shadow:0 1px #0009;pointer-events:none}
#notes,footer{font-size:.88rem;margin:8px 3px}
#limit{color:var(--prior);font-weight:550}
summary{color:var(--ink);min-height:44px;padding:11px 0;font-weight:580}
details p{margin-bottom:10px;max-width:100ch}
@media(max-width:1110px){.controls{grid-template-columns:repeat(3,minmax(0,1fr))}#lanes{grid-template-columns:repeat(2,minmax(0,1fr))}.card:only-child,.card.native:first-child:nth-last-child(3){grid-column:span 2}}
@media(max-width:610px){
 .heading p{font-size:.92rem}.heading{margin:13px 0}.choice{width:100%}.choice button{flex:1}
 .controls{grid-template-columns:1fr 1fr}.card{padding:12px}.card h2{font-size:.89rem;gap:5px}
 #lanes{gap:8px}.card h2:before{width:13px}.meta strong{font-size:1.05rem}.meta small{font-size:.74rem}
 .meta{display:grid}.meta:first-of-type{gap:1px}.strip{margin:7px 0}canvas{height:80px}
 #chart{height:211px}.row{margin:14px 0 6px;gap:4px}select{font-size:.86rem}
}
@media(max-width:366px){.card h2{font-size:.8rem}#lanes{grid-template-columns:1fr}.card:only-child,.card.native:first-child:nth-last-child(3){grid-column:auto}}
@media(forced-colors:active){button,select{border:1px solid ButtonText}.choice [aria-pressed=true]{outline:2px solid Highlight}}
</style>
<body>
<header><strong><svg aria-hidden="true" width="27" height="22" viewBox="0 0 27 22" fill="none" stroke="currentColor" stroke-width="2.1" stroke-linecap="round"><path d="M1 12h3c3 0 2-10 6-10s3 18 6 18 2-8 6-8h4"/></svg>Glassloom</strong><span id="system"></span></header>
<div class="heading">
  <div><h1>Slider motion</h1><p>Compare the visible thumb with SwiftUI at the same time after a pointer command.</p></div>
  <div class="choice" role="group" aria-label="Measurement"><button id="distance">Travel</button><button id="width">Width</button></div>
</div>
<main>
  <div class="controls">
    <label>Slider<select id="kind"></select></label>
    <label>Recording<select id="set"></select></label>
    <label>Appearance<select id="theme"></select></label>
    <label>Pass / motion<select id="order"></select></label>
    <label>GPUI tracking<select id="mode"></select></label>
    <label>Gesture<select id="phase"></select></label>
  </div>
  <div class="row"><h2 id="title"></h2><small id="origin"></small></div>
  <svg id="chart" aria-labelledby="title" role="img"></svg>
  <div class="scrub">
    <button id="play" aria-label="Play at one-eighth speed"></button>
    <input id="cursor" type="range" step="1" aria-label="Elapsed time in milliseconds">
    <output id="clock" for="cursor"></output>
  </div>
</main>
<div id="lanes"></div>
<div id="notes"><p id="limit"></p><p id="help"></p></div>
<footer><details><summary>Reading the captures</summary>
<p>These Mac tests sent scripted mouse events to each window separately. Zero marks submission on the host clock. The time of each visible frame comes from ScreenCaptureKit. The fixtures ran at 2×. The two passes alternate launch order. They also swap order between light and dark.</p>
<p>Each strip uses the original horizontal row 4 pt above the track, across a 200 pt crop. The first and last pixels that differ from the left background by more than 15 RGB levels in any channel mark the edges. Their midpoint gives the position. The span gives the width. Edge rounding and changes in shading affect these estimates.</p>
<p>Travel is signed and measured from the last frame before the first drag command. For a reversal the origin is the start of the outward drag. The graph holds each reading until the next captured frame. Lines between levels indicate a new observation. No motion is inferred between frames. The scrubber advances in milliseconds and playback runs at one-eighth speed.</p>
<p>Each SwiftUI trace belongs to the same pass and appearance as the GPUI trace beside it. The command intervals can differ between runs. Shared reference compares both builds with one SwiftUI recording made between them. The full runs each have their own SwiftUI reference. The normal Metal window uses three drawables. Double buffering limits it to two. Choose Reduced under Pass for the stepped GPUI control override.</p>
<p>Direct tracking leaves scheduling to the control by default. The host request option also asks for a frame in the app’s value change callback. The window can combine those requests.</p>
<p>The first timing value belongs to the selected gesture. The median pools that gesture across the available passes and appearances for this tracking mode. For stepped travel it includes all eight drags per pass. A missing crossing contributes no timing estimate. The count shows measured timings out of all attempts.</p>
<p>The slider’s value can update before the thumb moves on screen. This review measures visible motion and does not measure physical input latency, touchscreen behavior, display scanout or accessibility output. A single pass can be affected by capture timing and system load.</p>
</details></footer>
<script id="trace" type="application/json">CAPTURES</script>
<script>
const $=id=>document.getElementById(id);
const {os,studies}=JSON.parse($("trace").textContent);
const chart=$("chart"), cursor=$("cursor");
const displays={regrip:"Re-grip · 3 buffers","regrip-double":"Re-grip · 2 buffers",stepped:"Stepped",continuous:"Continuous",light:"Light",dark:"Dark",first:"First",reverse:"Second",reduced:"Reduced",
  prior:"Original",candidate:"Candidate",both:"Both full runs",shared:"Shared reference",smooth:"Smooth · default","smooth-double":"Smooth · double",
  layer:"Direct · host request",normal:"Direct · default","smooth-reduced":"Reduced motion",
  lift:"Press",slow:"Slow drag",fast:"Fast drag",back:"Reversal",release:"Release",relift:"Second press",drop:"Release in motion"};
for(let i=0;i<6;i++)displays["catch-"+i]="Catch "+(i+1)+(i%2?" · left":" · right");
for(let i=0;i<8;i++)displays["drag-"+i]="Drag "+(i+1)+(i%2?" · right":" · left");
$("system").textContent="macOS "+os.replace(/^Version /,"")+" · Metal";
function choices(id,keys,fallback){
  const el=$(id), old=el.value;
  el.replaceChildren(...keys.map(key=>new Option(displays[key],key)));
  el.value=keys.includes(old)?old:keys.includes(fallback)?fallback:keys[0];
  el.disabled=keys.length===1;
  return el.value;
}
function common(objects){
  return Object.keys(objects[0]).filter(k=>objects.every(obj=>Object.hasOwn(obj,k)));
}
function median(group,mode,id,phase){
  const grip=phase.startsWith("catch-");
  const all=Object.values(group).filter(run=>run[mode]&&run[id]).flatMap(run=>
    Object.entries(run[id].events).filter(([name])=>phase.startsWith("drag-")?name.startsWith("drag-"):name===phase)
      .map(([,event])=>grip?event.minimum:event.timing));
  const scores=all.filter(Number.isFinite).sort((a,b)=>a-b), n=scores.length;
  const value=n?(scores[Math.floor((n-1)/2)]+scores[Math.floor(n/2)])/2:null;
  return '<small>Median · '+n+'/'+all.length+'</small><b>'+(n?value.toFixed(grip?2:1)+(grip?" pt":" ms"):"Unavailable")+'</b>';
}
function last(frames,ms){
  let lo=0,hi=frames.length;
  while(lo<hi){const mid=(lo+hi)>>1;if(frames[mid][0]<=ms)lo=mid+1;else hi=mid}
  return lo-1;
}
let traces=[],start,end,shape,measure="distance",timer,paused=false;
function setup(change=""){
  pause();
  const previousTime=+cursor.value;
  const kind=choices("kind",Object.keys(studies),"continuous");
  const groups=studies[kind], sets=["prior","candidate"].filter(key=>groups[key]);
  const canPair=sets.length===2&&common(sets.map(key=>groups[key])).some(k=>common(sets.map(s=>groups[s][k])).some(m=>m!=="swiftui"));
  const options=canPair?["both",...sets]:sets;
  if(groups.pairedPrior&&groups.pairedCandidate)options.unshift("shared");
  const set=choices("set",options,options[0]),shared=set==="shared";
  const versions=shared?["pairedPrior","pairedCandidate"]:set==="both"?sets:[set];
  const selected=versions.map(key=>groups[key]);
  const pairs=common(selected).filter(k=>common(selected.map(group=>group[k])).some(m=>m!=="swiftui"));
  const theme=choices("theme",[...new Set(pairs.map(k=>k.split("/")[1]))],matchMedia("(prefers-color-scheme:dark)").matches?"dark":"light");
  document.documentElement.dataset.dark=theme==="dark";
  const orders=pairs.filter(key=>key.endsWith("/"+theme)).map(key=>key.split("/")[0]);
  const order=choices("order",orders,"first"), runs=selected.map(group=>group[order+"/"+theme]);
  const mode=choices("mode",common(runs).filter(m=>m!=="swiftui"),"smooth-double");
  const phase=choices("phase",Object.keys(runs[0][mode].events).filter(k=>k!=="out"&&k!=="return"),kind==="continuous"?(studies.regrip?"drop":"back"):kind==="stepped"?"drag-0":"catch-1");
  const grip=phase.startsWith("catch-"),press=phase==="lift"||phase==="relift", release=phase==="release"||phase==="drop", turn=phase==="back";
  if(!change||change==="phase"||change==="kind")measure=grip||press||release?"width":"distance";
  const metric=grip?"Minimum width":turn?"Turn time":press||release?"Half width":"Midpoint delay";
  $("origin").textContent="0 ms · "+(grip?"second mouse down":turn?"first reverse command":press?"mouse down":release?"mouse up":"first drag command");
  $("limit").textContent=order==="reduced"?"This is a GPUI control override. No matching SwiftUI reduced recording is available.":
    shared?"Both builds use the SwiftUI recording captured between them."+(canPair?" Choose Both full runs to compare other tracking modes.":""):"";
  $("help").textContent=(grip?"Each card shows the pause after the drag and the gap before the catch. Minimum width covers release through 220 ms after the catch.":turn?"Turn time is the first captured maximum from 40 ms before to 70 ms after reversal.":
    press||release?"Half width is the first frame across 22.5 pt, halfway between the resting and held widths.":
    "Midpoint delay runs from the command at half travel to the first frame at or past that position.")+
    " Each strip shows the measured pixels. Time runs down and position runs left to right. The white line marks the selected instant.";
  traces=[];
  $("lanes").replaceChildren();
  for(const [index,run] of runs.entries()){
    const original=shared?index===0:versions[index]==="prior", paired=set==="both"||shared;
    for(const id of ["swiftui",mode]){
      const source=run[id];
      if(!source||(shared&&index===1&&id==="swiftui"))continue;
      const native=id==="swiftui", label=(native?"SwiftUI":"GPUI")+(paired&&!(shared&&native)?(original?" · prior":" · new"):"");
      const color=native?(paired&&!original?"fresh":"ref"):(original?"prior":"accent");
      const {events,frames}=source, event=events[phase], anchor=event.start;
      const origin=turn?events.out.start:phase==="drop"?events.return.start:anchor;
      const rest=frames[last(frames,origin-.000001)][1];
      const card=document.createElement("section");
      card.className="card"+(native?" native":"")+(original?" prior":"");
      card.style.setProperty("--color","var(--"+color+")");
      const reading=grip?event.minimum.toFixed(2)+" pt":event.timing===null?"Unavailable":event.timing.toFixed(1)+" ms";
      const interval=grip?'<div class="meta"><small>Pause '+Math.round(event.pause)+' ms</small><small>Gap '+Math.round(event.gap)+' ms</small></div>':"";
      card.innerHTML='<h2>'+label+'</h2><div class="meta"><strong></strong><small></small></div>'+
        '<div class="strip"><canvas width="400" height="200" aria-hidden="true"></canvas><i></i></div>'+
        '<div class="meta"><small>'+metric+'</small><b>'+reading+'</b></div>'+
        '<div class="meta">'+median(selected[index],mode,id,phase)+'</div>'+interval;
      $("lanes").appendChild(card);
      traces.push({frames,rest,anchor,event,color,native,original,source,card});
    }
  }
  const pre=t=>grip?t.event.gap:turn?t.anchor-t.source.events.out.start:phase==="drop"?t.anchor-t.source.events.return.start:0;
  start=-Math.ceil(Math.max(...traces.map(pre))/20)*20-40;
  end=Math.ceil(Math.max(...traces.map(t=>t.event.last-t.anchor))/20)*20+(grip?220:measure==="width"?320:110);
  const first=Math.ceil(Math.max(...traces.map(t=>t.frames[0][0]-t.anchor)));
  const final=Math.floor(Math.min(...traces.map(t=>Math.min(t.frames.at(-1)[0],t.event.end)-t.anchor)));
  start=Math.max(start,first);end=Math.min(end,final);
  cursor.min=start;cursor.max=end;
  cursor.value=change&&change!=="kind"&&change!=="phase"?previousTime:
    grip?20:turn?20:release||press?100:Math.round((traces[0].event.last-traces[0].anchor)*.55);
  for(const t of traces)strip(t,start,end);
  draw();
}
function strip(t,from,to){
  const image=new Image(),canvas=t.card.querySelector("canvas"),context=canvas.getContext("2d");
  context.imageSmoothingEnabled=false;
  image.onload=()=>{
    for(let y=0;y<canvas.height;y++){
      const ms=from+(to-from)*y/(canvas.height-1);
      const row=last(t.frames,t.anchor+ms);
      context.drawImage(image,0,row,400,1,0,y,400,1);
    }
  };
  image.src="data:image/png;base64,"+t.source.pixels;
}
function value(t,row){return measure==="width"?row[2]:row[1]-t.rest}
function draw(){
  $("distance").setAttribute("aria-pressed",measure==="distance");
  $("width").setAttribute("aria-pressed",measure==="width");
  $("title").textContent=measure==="width"?"Thumb width · pt":"Horizontal travel · pt";
  const w=chart.clientWidth,h=chart.clientHeight,L=38,R=w-13,T=12,B=h-26;
  const samples=[];
  for(const t of traces){
    const a=last(t.frames,t.anchor+start),b=last(t.frames,t.anchor+end);
    t.visible=t.frames.slice(a,b+1).map(row=>[row[0]-t.anchor,value(t,row)]);
    for(const [,v] of t.visible)samples.push(v);
  }
  const span=Math.max(...samples)-Math.min(...samples);
  const step=span>96?25:span>55?15:span>24?8:span>8?3:span>4?2:1;
  const low=Math.floor((Math.min(...samples)-step*.12)/step)*step;
  const high=Math.ceil((Math.max(...samples)+step*.12)/step)*step;
  const x=ms=>L+(R-L)*(ms-start)/(end-start),y=v=>T+(B-T)*(high-v)/(high-low);
  shape={x,y,L,R,T,B};
  const text=(a,b,s,anchor)=>'<text x="'+a+'" y="'+b+'" text-anchor="'+anchor+'" fill="var(--muted)">'+s+'</text>';
  let svg='<rect x="'+L+'" y="'+T+'" width="'+(x(0)-L)+'" height="'+(B-T)+'" fill="var(--wash)"/>';
  for(let v=low;v<=high;v+=step)svg+=text(L-7,y(v)+4,v,"end")+'<path d="M '+L+' '+y(v)+' H '+R+'" stroke="var(--hair)"/>';
  const tick=(end-start)/(w-54)>1?200:(end-start)/(w-54)>.53?100:50;
  for(let ms=Math.ceil(start/tick)*tick;ms<=end;ms+=tick)svg+=text(x(ms),B+20,ms,"middle");
  svg+='<path d="M '+x(0)+' '+T+' V '+B+'" stroke="var(--muted)" stroke-dasharray="3 4"/>';
  for(const t of traces){
    const path=t.visible.map(([ms,v],i)=>i?"H "+x(ms)+" V "+y(v):"M "+L+" "+y(v)).join(" ")+" H "+R;
    svg+='<path d="'+path+'" fill="none" stroke="var(--'+t.color+')" stroke-width="'+(t.native?1.35:2.65)+'" '+
      (t.original&&!t.native?'stroke-dasharray="6 4"':'')+'/>';
    if(t.native)for(const [ms,v] of t.visible)if(ms>=start)svg+='<circle cx="'+x(ms)+'" cy="'+y(v)+'" r="2.6" fill="var(--'+t.color+')" stroke="var(--panel)" stroke-width=".6"/>';
  }
  chart.setAttribute("viewBox","0 0 "+w+" "+h);
  chart.innerHTML=svg+'<g id="point"></g>';
  show(+cursor.value);
}
function show(time){
  cursor.value=time;
  const ms=+cursor.value,{x,y,T,B}=shape;
  $("clock").value=ms+" ms";
  let svg='<path stroke="var(--focus)" stroke-width="1.5" d="M '+x(ms)+' '+T+' V '+B+'"/>';
  for(const t of traces){
    const row=t.frames[last(t.frames,t.anchor+ms)],v=value(t,row);
    t.card.querySelector("strong").textContent=v.toFixed(2)+" pt";
    t.card.querySelector("small").textContent="Frame "+(row[0]-t.anchor).toFixed(1)+" ms";
    t.card.style.setProperty("--line",100*(ms-start)/(end-start)+"%");
    svg+='<circle r="4.5" stroke="var(--panel)" stroke-width="1.6" fill="var(--'+t.color+')" cx="'+x(ms)+'" cy="'+y(v)+'"/>';
  }
  $("point").innerHTML=svg;
}
function playIcon(){
  $("play").setAttribute("aria-label",timer?"Pause":"Play at one-eighth speed");
  $("play").innerHTML='<svg viewBox="0 0 24 24" width="21" height="21" fill="currentColor" aria-hidden="true"><path d="'+
    (timer?"M6 4h4v16H6zM14 4h4v16h-4z":"M7 3.8 21 12 7 20.2Z")+'"/></svg>';
}
function pause(keep=false){cancelAnimationFrame(timer);timer=0;paused=keep;playIcon()}
$("play").onclick=()=>{
  if(timer){pause(true);return}
  const first=paused&&+cursor.value<end?+cursor.value:start,clock=performance.now();
  function tick(now){
    const ms=Math.min(end,Math.round(first+(now-clock)/8));
    show(ms);
    if(ms===end)pause();else timer=requestAnimationFrame(tick);
  }
  timer=requestAnimationFrame(tick);playIcon();
};
for(const id of ["kind","set","theme","order","mode","phase"])$(id).onchange=()=>setup(id);
for(const id of ["distance","width"])$(id).onclick=()=>{measure=id;setup(id)};
cursor.oninput=()=>{pause(true);show(+cursor.value)};
function pick(event){
  const p=event.clientX-chart.getBoundingClientRect().left;
  show(Math.round(start+(end-start)*(p-shape.L)/(shape.R-shape.L)));
}
chart.onpointerdown=e=>{if(e.isPrimary&&e.button===0){pause(true);chart.setPointerCapture(e.pointerId);pick(e)}};
chart.onpointermove=e=>{if(chart.hasPointerCapture(e.pointerId))pick(e)};
setup();
new ResizeObserver(draw).observe(chart);
</script>
</body>
</html>
"""


if __name__ == "__main__":
    main()
