#!/usr/bin/env python3
"""Make a self-contained comparison of two WebKit Search profiles and their actual control crops."""
import argparse
import base64
from io import BytesIO
import json
import math
from pathlib import Path
import runpy

from PIL import Image, ImageChops

HERE = Path(__file__).resolve().parent
ARCHIVE = HERE.parent / "evidence/interaction/convergence/search-mobile/compact/delivery"
check = runpy.run_path(str(HERE / "check-webkit-search"))
DEVICES = {"phone": ("iPhone-17", 402, 3), "pad": ("iPad-A16", 820, 2)}
VISITS = ("expansion", "submission")


def read(folder, device, *, matched=False):
    model, width, scale = DEVICES[device]
    # Accept the checked-in short names or a pair of fresh simulator runs.
    if (folder / model).is_dir():
        report, frames, sheet = (folder / model / name for name in ("startup.json", "frames.json", "controls.webp"))
    else:
        report, frames, sheet = (folder / (device + ext) for ext in (".json", "-frames.json", ".webp"))
    data = json.loads(report.read_bytes())
    layout = json.loads(frames.read_bytes())
    if matched:
        receipt = json.loads(report.with_name("assets.json").read_bytes())
        check["verify_cache"](receipt)
        data["assets"] = receipt
    states = ["start", "selected", "editing", "typed"]
    if device == "pad":
        states.append("outside")
    states.append("returned")
    if (data["model"] != model or list(layout["frames"]) != states or
            any(data[k] != layout[k] for k in ("model", "runtime", "package", "submitted", "sha256"))):
        raise ValueError(f"Unexpected device or mismatched frame report in {folder}")
    with Image.open(sheet) as image:
        if image.format != "WEBP" or image.size != (width * scale, 96 * scale * len(states)):
            raise ValueError(f"Unexpected control sheet dimensions in {folder}")
        image.load()
    for name in ("expansion", "submission"):
        row = data[name]
        measured = check["startup_metrics"](row["trace"])
        if measured != row["intervals"] or not {"sourceOverlap", "frameCheck"} <= measured.keys():
            raise ValueError(f"Missing or inconsistent WebGL timings in {report}")
    check["verify_visits"](data)
    frames = {key: dict(sorted(row.items())) for key, row in layout["frames"].items()}
    data.update(sheet=base64.b64encode(sheet.read_bytes()).decode(), width=width, frames=frames)
    return data


def differences(pair):
    """Measure raw unscaled crops, including caret pixels. Retain row-local coordinates."""
    before, after = [Image.open(BytesIO(base64.b64decode(run["sheet"]))).convert("RGB") for run in pair]
    image = ImageChops.difference(before, after)
    height = image.height // len(pair[0]["frames"])
    return {state: image.crop((0, i*height, image.width, (i+1)*height)).getbbox()
            for i, state in enumerate(pair[0]["frames"])}


def observations(trace):
    """Use the earliest longest callback interval, measured on the page clock."""
    programs = check["program_observations"](trace)
    if not programs:
        raise ValueError("Expected per-program observations for both visits on both builds")
    times = trace["callbacks"]
    start, end = max(zip(times, times[1:]), key=lambda span: span[1]-span[0])
    return dict(interactiveToArtContext=trace["calls"]["artContext"]["first"]-trace["marks"]["interactive"],
                maxCallbackGap=dict(start=start, end=end, duration=end-start), programs=programs)


def inspect_local(pairs, roots):
    """Recheck a pair of fresh captures using the default simulator server."""
    grader = runpy.run_path(str(HERE / "compare-webkit-search-startup.py"))
    origins = set()
    for device, pair in pairs.items():
        model = DEVICES[device][0]
        reference = json.loads((ARCHIVE.parent / f"{device}.json").read_bytes())["frames"]
        for index, run in enumerate(pair):
            folder = roots[index] / model
            layout = grader["read"](folder, "frames")
            if (run["submitted"] != "Lake Cove" or run["runtime"] != "27.3"
                    or any(row.keys() != reference[state].keys() for state, row in run["frames"].items())
                    or any(not isinstance(rect, list) or len(rect) != 4 or
                           not all(type(v) in (float, int) and math.isfinite(v) for v in rect)
                           or min(rect[2:]) <= 0
                           for row in run["frames"].values() for rect in row.values())):
                raise ValueError(f"Unexpected runtime, destination or control bounds in {folder}")
            check["compare_native"](layout)
            _, responses, visits = grader["timings"](folder, layout)
            rest, _ = grader["samples"](folder, layout)
            run["restMatched"] = rest["matched"]
            # Read both endpoints from the lossless strip. Neither the first tap
            # nor the live mark can say which frame the compositor displayed.
            run["restSamples"] = rest["samples"]
            run["responses"] = responses
            for visit, origin in zip(VISITS, visits):
                if (model, origin) in origins:
                    raise ValueError(f"Reused simulator navigation in {folder}")
                origins.add((model, origin))
                run[visit]["observed"] = observations(run[visit]["trace"])
            if any(run[key] != pairs["phone"][index][key] for key in ("package", "sha256")):
                raise ValueError("Expected matching phone and tablet packages on each side")


def compare(pair):
    """Keep numeric timing and geometry changes available without opening the viewer."""
    first, second = pair
    result = {"packages": [run["package"] for run in pair],
              "runtime": [run["runtime"] for run in pair],
              "pixelBounds": differences(pair),
              "rectangles": [sum(map(len, run["frames"].values())) for run in pair],
              "changedControls": {}}
    for state, before in first["frames"].items():
        after = second["frames"][state]
        changed = sorted(key for key in before.keys() | after.keys() if before.get(key) != after.get(key))
        if changed:
            result["changedControls"][state] = changed
    for visit in VISITS:
        left, right = (run[visit]["intervals"] for run in pair)
        overlap = []
        for run in pair:
            trace = run[visit]["trace"]
            times = [trace[key] for key in ("module", "glsl", "shader")]
            overlap.append(max(0, min(b for _, b in times)-max(a for a, _ in times)))
        result[visit] = {"threeWayOverlapMs": overlap,
                         "changeMs": {k: right[k]-left[k] for k in left if k != "callbacksDuringLink"}}
        if "observed" in first[visit]:
            result[visit]["observed"] = dict(before=first[visit]["observed"], after=second[visit]["observed"])
    if "restMatched" in first:
        result["restMatched"] = [run["restMatched"] for run in pair]
        result["restSamples"] = dict(before=first["restSamples"], after=second["restSamples"])
        result["responses"] = [run["responses"] for run in pair]
    return result


def match_profiles(pairs):
    """Keep the software, workload and network comparable across all four runs."""
    reference = pairs["phone"][0]
    for pair in pairs.values():
        for index, run in enumerate(pair):
            if run["assets"] != reference["assets"]:
                raise ValueError("Expected the same delays and cache policy on both devices and builds")
            if run["runtime"] != reference["runtime"] or run["submitted"] != reference["submitted"]:
                raise ValueError("Expected the same simulator runtime and submitted text across runs")
            if any(run[key] != pairs["phone"][index][key] for key in ("package", "sha256")):
                raise ValueError("Expected matching phone and tablet packages on each side")
    return reference["assets"]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--report", type=Path, help="also write timing, geometry and pixel differences as JSON")
    parser.add_argument("--matched", action="store_true",
                        help="require matching packages per side, runtime, input, response delays and cache reuse")
    for side in ("before", "after"):
        parser.add_argument("--" + side, type=Path)
    args = parser.parse_args()
    base = ARCHIVE.parent / "parallel" if args.matched else ARCHIVE
    roots = [args.before or base / "before", args.after or base / "after"]
    pairs = {d: [read(root, d, matched=args.matched) for root in roots] for d in DEVICES}
    local = not args.matched and any("programs" in run[v]["trace"]
                                     for pair in pairs.values() for run in pair for v in VISITS)
    if args.matched:
        try:
            assets = match_profiles(pairs)
        except ValueError as error:
            parser.error(str(error))
    elif local:
        try:
            inspect_local(pairs, roots)
        except (KeyError, ValueError, OSError) as error:
            parser.error(str(error))
    summary = {"timing": "after minus before, milliseconds", "pixels": "left, top, right, bottom in crop pixels",
               "devices": {d: compare(pair) for d, pair in pairs.items()}}
    for device, pair in pairs.items():
        pair[1]["pixels"] = summary["devices"][device]["pixelBounds"]
        if local and any("snapshots" in run for run in pair):
            summary["devices"][device]["screenshotWindows"] = [run.get("snapshots") for run in pair]
    # Local profiles can contain arbitrary strings. Keep the JSON inert.
    payload = json.dumps(pairs, allow_nan=False, separators=(",", ":")).replace("<", r"\u003c")
    note = ("The simulator server delayed each WebGL module and shader source response by 800 ms. "
            "A cached asset may skip this delay." if not args.before and not args.after
            else "Check response times on both visits. A cached asset can skip the server.")
    if args.matched:
        summary["assets"] = assets
        note = (f"The server delayed the renderer and WGSL responses by {assets['delayMs']} ms each "
                f"and GLSL by {assets['glslDelayMs']} ms. All second visits reused all three cached files.")
    elif local:
        summary["observations"] = "Page clock in ms since navigation. Program order follows link calls."
        note = ("The local server uses default caching with no added delays. Callback times are milliseconds "
                "since navigation. The first successful poll can occur after the program became ready.")
    if args.report:
        if args.output.resolve() == args.report.resolve():
            parser.error("Use separate paths for the HTML viewer and JSON report")
        args.report.write_text(json.dumps(summary, indent=2, allow_nan=False) + "\n")
    args.output.write_text(PAGE.replace("/*SETUP*/", note).replace("/*PROFILES*/", payload), encoding="utf-8")


PAGE = """<!DOCTYPE html>
<html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Glassloom · WebKit Search startup</title>
<style>
:root{color-scheme:light dark;--ink:#122237;--muted:#475972;--paper:#f3f6fa;--card:#fff;--track:#e8eef5;--blue:#0362c4;--teal:#007969}
@media(prefers-color-scheme:dark){:root{--ink:#f3f6fb;--muted:#afbfd2;--paper:#101419;--card:#19212c;--track:#2e3948;--blue:#83b9ff;--teal:#60dbc5}}
*{box-sizing:border-box}
body{max-width:1180px;margin:auto;padding:clamp(12px,3vw,40px);font:16px/1.5 system-ui,sans-serif;color:var(--ink);background:var(--paper)}
small,p,code{color:var(--muted)}small{font-weight:600}h1{font-size:clamp(27px,5vw,40px);letter-spacing:-.04em;margin:0}h2{margin:0;font-size:21px}
p{margin:.55em 0;max-width:76ch}form{display:flex;flex-wrap:wrap;gap:12px;margin:22px 0}label{flex:1 1 200px;font-weight:600}
select{font:inherit;font-weight:400;color:inherit;width:100%;min-height:44px;background:var(--card);border:1px solid var(--muted);padding:6px 10px;border-radius:10px;display:block;margin-top:5px}
main{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,415px),1fr));gap:16px}
article{min-width:0;background:var(--card);padding:clamp(12px,2vw,24px);border-radius:20px;font-variant-numeric:tabular-nums}
code{display:block;font-size:13px;overflow-wrap:anywhere}section{margin:18px 0}
.crop{overflow:hidden;margin:20px auto;background:var(--track)}img{display:block;width:100%}
.sample{display:flex;align-items:center;gap:9px;margin:5px 0;font-size:15px}
.sample span{flex:none;width:19px;height:19px;border-radius:50%;border:1px solid var(--muted)}
.sample[data-fallback=true]{font-weight:650}
.row{display:flex;flex-wrap:wrap;justify-content:space-between;gap:0 12px;margin-top:8px}
.track{position:relative;height:10px;border-radius:5px;background:var(--track);margin:4px 0 12px}
i{position:absolute;display:block;min-width:1px;height:100%;border-radius:5px;background:var(--blue)}
h3{font-size:17px;border-top:1px solid var(--track);padding-top:16px;margin-bottom:8px}
output{display:block;font-weight:650}#difference{font-weight:400;color:var(--muted);margin-bottom:16px}footer{margin-top:22px;font-size:14px}
</style>
<body><small>Glassloom 0.3 · WebGL 2</small>
<h1>Search startup in WebKit</h1>
<p>/*SETUP*/ Both columns share a time scale.</p>
<form>
<label>Simulator<select id="device"><option value="phone">iPhone 17</option><option value="pad">iPad A16</option></select></label>
<label>Timing trace<select id="launch"><option value="expansion">First visit</option><option value="submission">Second visit</option></select></label>
<label>First visit screenshot<select id="state"></select></label>
</form>
<output id="change" aria-live="polite"></output>
<output id="difference" aria-live="polite"></output>
<main><article id="before"></article><article id="after"></article></main>
<footer><p>The first visit records Search expansion. The second submits a result using the software keyboard. Pixel differences use the smallest rectangle containing all changes in the original crop, including the blinking caret.</p>
<p>Live means WebKit exposed the glass canvas. The last validation call can wait on earlier GPU work. Neither event measures the physical display.</p></footer>
<script>
const runs=/*PROFILES*/;
const byId=id=>document.getElementById(id);
const names={start:"Tabs",selected:"Search selected",editing:"Keyboard open",typed:"Text entered",outside:"Outside tap",returned:"Back to tabs"};
function add(parent,tag,text,style){
  const el=document.createElement(tag);
  if(text!=null)el.textContent=text;
  if(style)el.className=style;
  parent.append(el);
  return el;
}
function paint(){
  const pair=runs[byId("device").value], launch=byId("launch").value;
  const select=byId("state"), keys=Object.keys(pair[0].frames), state=keys.includes(select.value)?select.value:"start";
  if(select.options.length!==keys.length){
    select.replaceChildren(...keys.map(k=>new Option(names[k],k)));
    select.value=state;
  }
  const times=pair.map(r=>r[launch].intervals.contextToCompile), max=Math.max(...times,1);
  const local=pair[0][launch].observed;
  const delta=local ? pair[1][launch].intervals.interactiveToLive-pair[0][launch].intervals.interactiveToLive : times[1]-times[0];
  const same=JSON.stringify(pair[0].frames[state])===JSON.stringify(pair[1].frames[state]);
  byId("change").textContent=(delta===0?"Same time":Math.abs(delta)+" ms "+(delta<0?"less":"more")+
    (local?" from interactive to live":" before compilation"))+
    " · "+(same?"Matching control bounds":"Control bounds changed");
  const box=pair[1].pixels[state];
  byId("difference").textContent=box ?
    (box[2]-box[0])+" × "+(box[3]-box[1])+" px difference at ("+box[0]+", "+box[1]+")" : "Identical pixels";
  pair.forEach((data,index)=>{
    const card=byId(index?"after":"before");
    card.replaceChildren();
    add(card,"h2",index?"After":"Before");
    add(card,"code",data.package+" · "+data.runtime);
    const crop=add(card,"div",null,"crop");
    crop.style.aspectRatio=data.width+"/96";
    crop.style.maxWidth=data.width+"px";
    const img=add(crop,"img");
    img.alt=names[state]+" on "+data.model;
    img.src="data:image/webp;base64,"+data.sheet;
    img.style.transform="translateY("+(-100*keys.indexOf(state)/keys.length)+"%)";
    if(launch==="expansion" && data.restSamples){
      for(const [id,label] of [["start","Opening"],["returned","Return"]]){
        const {medianRGB,fallbackColor}=data.restSamples[id];
        const sample=add(card,"div",null,"sample");
        sample.dataset.fallback=String(fallbackColor);
        add(sample,"span").style.backgroundColor="rgb("+medianRGB.join(",")+")";
        sample.append(label+" · "+(fallbackColor?"Solid fallback":"Outside fallback range")+" · RGB "+medianRGB.join(", "));
      }
      add(card,"p",data.restMatched?"Search matched at both ends of the first visit.":
        "Search failed the first visit’s resting pixel check.");
    }
    const {trace,intervals:t,observed}=data[launch], start=trace.calls.webgl2.last;
    const timeline=add(card,"section");
    function row(label,value,parent=card){
      const line=add(parent,"div",null,"row");
      add(line,"span",label);
      add(line,"strong",value+" ms");
    }
    function range(label,[a,b],color){
      row(label,b-a,timeline);
      const track=add(timeline,"div",null,"track"), bar=add(track,"i");
      bar.style.left=(a-start)*100/max+"%";
      bar.style.width=(b-a)*100/max+"%";
      if(color)bar.style.background=color;
      track.title=(a-start)+" to "+(b-start)+" ms after WebGL context";
    }
    range("Renderer module",trace.module);
    range("Generated GLSL",trace.glsl);
    range("Shader source",trace.shader,"var(--teal)");
    row("Renderer and WGSL overlap",t.sourceOverlap);
    const assets=[trace.module,trace.shader,trace.glsl];
    row("All three overlap",Math.max(0,Math.min(...assets.map(p=>p[1]))-Math.max(...assets.map(p=>p[0]))));
    row("Context to compile",t.contextToCompile);
    add(card,"h3","First glass frame");
    row("Link to status",t.lastLinkToFirstStatus);
    row("Frame validation",t.frameCheck);
    row("Interactive to live",t.interactiveToLive);
    if(launch==="expansion" && data.snapshots?.[state]){
      const [a,b]=data.snapshots[state].relativeToLiveMs;
      const interval=b<0 ? (-b)+" to "+(-a)+" ms before" :
        a>0 ? a+" to "+b+" ms after" : "across";
      add(card,"p",names[state]+" screenshot requested "+interval+" the page’s live mark. "+
        "The display may present the frame later.","snapshot");
    }
    if(observed){
      row("Interactive to artwork context",observed.interactiveToArtContext);
      const gap=observed.maxCallbackGap;
      row("Longest callback gap ("+gap.start+"–"+gap.end+" ms)",gap.duration);
      observed.programs.forEach((program,i)=>{
        const title=observed.programs.length===2 ? ["Glass","Artwork"][i] : "Program "+(i+1);
        add(card,"h3",title+" link");
        if(program.polls){
          row("Link to first poll",program.linkToFirstPoll);
          row("First poll to observed ready",program.firstPollToReady);
          row("Time inside "+program.polls+(program.polls===1?" poll":" polls"),program.pollBusy);
          row("Observed ready to status check",program.readyToStatus);
          if(program.flushBusy!==undefined){
            row("Time inside flush",program.flushBusy);
            row("Flush to next poll",program.flushToSecondPoll);
          }
        }else add(card,"p","Shared fence. No per-program polls.");
        row("Time inside status check",program.statusBusy);
      });
    }
    add(card,"h3","Touch");
    row(t.downMinusLive<0?"Press before live":"Press after live",Math.abs(t.downMinusLive));
    row("Lift to selected",t.upToSelected);
  });
}
document.querySelector("form").addEventListener("change",paint);
paint();
</script></body></html>
"""

if __name__ == "__main__":
    main()
