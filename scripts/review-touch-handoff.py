#!/usr/bin/env python3
"""Make a self-contained comparison of the stationary and scrolling SwiftUI probes."""
import argparse
import base64
import json
from pathlib import Path
import runpy

from PIL import Image

HERE = Path(__file__).resolve().parent
checks = runpy.run_path(str(HERE / "verify-touch-handoff.py"))


def read(root):
    data = {}
    for device in ("iPhone", "iPad"):
        records = json.loads((root / f"{device}.json").read_text())
        for theme in ("light", "dark"):
            record = records[theme]
            checks["check"](theme, record)
            checks["check_optics"](record)
            settings = record["conditions"]
            if (settings["platform"] != {"iPhone": "iOS", "iPad": "iPadOS"}[device]
                    or not settings["os"].startswith("Version ")):
                raise ValueError(f"Expected {device} simulator records for {theme}")
            scale = settings["scale"]
            path = root / f"{device}-{theme}.png"
            with Image.open(path) as img:
                if img.size != (480 * scale, 288 * scale):
                    raise ValueError(f"Unexpected crop sheet dimensions in {path}")
                img.verify()
            record["sheet"] = "data:image/png;base64," + base64.b64encode(path.read_bytes()).decode()
        data[device] = records
    return data


PAGE = r'''<!doctype html>
<html lang="en">
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Glassloom · Touch and scrolling</title>
<style>
:root{color-scheme:light;--bg:#f1f2f7;--fg:#191a20;--muted:#545967;--panel:white;--line:#dfe1e9;--accent:#006c67;--blue:#0468c7;--soft:#e8f2fc}
:root.dark{color-scheme:dark;--bg:#131419;--fg:#f6f7ff;--muted:#bdc1d0;--panel:#22242c;--line:#42444f;--accent:#67dfcf;--blue:#82befe;--soft:#1c3957}
*{box-sizing:border-box}body{background:var(--bg);color:var(--fg);font:16px/1.38 -apple-system,BlinkMacSystemFont,system-ui,sans-serif;max-width:1136px;padding:28px;margin:auto}
header,.lead,.row,.choices,.picker,.captions{display:flex;align-items:center;justify-content:space-between;gap:12px;flex-wrap:wrap}
header strong{display:flex;align-items:center;gap:9px}svg,b{color:var(--accent)}
small,summary,p,dt,.captions{font-size:.9rem;color:var(--muted)}p{margin:6px 0}
h1,h2,h3{letter-spacing:-.035em;line-height:1.1;margin:0}h1{font-size:clamp(2rem,4vw,2.9rem)}h2{font-size:1.45rem}h3{font-size:1.1rem}.lead{margin:25px 0 17px}
select,button{appearance:none;font:inherit;color:inherit;background:var(--panel);min-height:44px;border:0;border-radius:22px;padding:0 17px;cursor:pointer}
select{appearance:auto;max-width:100%;border:1px solid var(--line);padding:0 12px;border-radius:12px}
button[aria-pressed=true]{background:var(--fg);color:var(--bg)}
:is(button,select,summary):focus-visible{outline:3px solid var(--blue);outline-offset:3px}
.choices{gap:5px}.choices button{font-weight:550;font-size:.93rem}.toggle{display:flex;background:var(--panel);border-radius:26px;padding:3px;gap:1px}
.grid{display:grid;grid-template-columns:1fr 1fr;gap:14px}section,article{padding:21px;border-radius:26px;background:var(--panel);min-width:0}
article .row{margin-bottom:16px}.crop{aspect-ratio:480/72;width:100%;border-radius:15px;overflow:hidden}
.crop img{display:block;width:100%}.captions{gap:0;font-size:.81rem;margin:7px 0 14px}.captions span{text-align:center;flex:1}
article p{border-top:1px solid var(--line);padding-top:13px;margin-bottom:0;line-height:1.5}
section{margin-top:14px}section>p{max-width:90ch;margin:12px 0 18px}.picker{gap:6px;flex-wrap:nowrap;min-width:0}
.picker button{background:var(--soft);color:var(--blue);width:44px;padding:0;font-size:1.45rem}
.picker select{min-width:0;flex:1}dl{display:grid;grid-template-columns:repeat(5,1fr);margin:20px 0;gap:10px}
dd{margin:4px 0 0;letter-spacing:-.03em;font-weight:550;font-size:1.26rem;font-variant-numeric:tabular-nums}
.bar{height:40px;background:var(--bg);border-radius:14px;position:relative;margin:24px 7px 4px}
.dot{position:absolute;top:50%;transform:translate(-50%,-50%);border-radius:50%;width:14px;height:14px;background:var(--accent);border:2px solid var(--panel)}
.mark{position:absolute;bottom:0;height:100%;border-inline-start:2px dashed var(--blue)}
.key{display:flex;gap:6px;align-items:center;font-size:.83rem;color:var(--muted);flex-wrap:wrap}
.key:before{content:"";display:block;width:10px;height:10px;border-radius:50%;background:var(--accent)}
.key:after{content:"";height:12px;border-left:2px dashed var(--blue);order:1;margin-left:10px}.key span{order:2}
#events{line-height:1.6;font-variant-numeric:tabular-nums;color:var(--fg);margin-top:13px}
details{margin:18px 4px}summary{cursor:pointer;font-weight:550}details p{max-width:100ch}
@media(max-width:850px){body{padding:17px}section,article{padding:17px}.grid{grid-template-columns:1fr}dl{grid-template-columns:repeat(3,1fr)}.crop{max-height:none}.picker{width:100%}}
@media(max-width:560px){body{padding:13px}.lead{margin-top:18px}.choices{width:100%}.toggle{flex:1}.choices button{flex:1;padding:0 9px;font-size:.87rem}
.grid{gap:10px}article,section{padding:15px;border-radius:22px}dl{grid-template-columns:1fr 1fr}dt,small{font-size:.82rem}.captions{font-size:.76rem}header{gap:4px}.row{gap:7px}}
</style>
<header><strong><svg aria-hidden="true" width="27" height="22" viewBox="0 0 27 22" fill="none" stroke="currentColor" stroke-width="2.1" stroke-linecap="round"><path d="M1 12h3c3 0 2-10 6-10s3 18 6 18 2-8 6-8h4"/></svg>Glassloom</strong><small id="os"></small></header>
<div class="lead"><h1>Touch and scrolling</h1>
<div class="choices"><div class="toggle" aria-label="Device" role="group"><button id="iPhone">iPhone</button><button id="iPad">iPad</button></div>
<div class="toggle" aria-label="Appearance" role="group"><button id="light">Light</button><button id="dark">Dark</button></div></div></div>
<main>
<div class="grid" id="sheets"></div>
<section>
<div class="row"><h2>Contact trace</h2><div class="picker"><button id="prev" aria-label="Previous contact">‹</button>
<select id="contact" aria-label="Choose a recorded contact"></select><button id="next" aria-label="Next contact">›</button></div></div>
<p>Both upward stepper drags began at about 100 ms. Compare contacts 31 and 34 to see how much the page moved when the faster drag reached 10 pt earlier.</p>
<div aria-live="polite"><dl id="measure"></dl><div class="bar" id="bar" aria-hidden="true"></div>
<div class="row"><small>Down</small><div class="key">Step or action<span>First 10 pt of travel</span></div><small>Lift</small></div>
<p id="events"></p></div>
</section></main>
<details><summary>Reading the recordings</summary>
<p>The four strips use native simulator movie frames. The buttons show separate 233 ms holds at contacts 6 and 12. Contacts 30 and 48 start on opposite stepper halves and reverse while held. The captions below each strip describe other gestures on the same control.</p>
<p>Zero is the first UIKit contact sample. The dotted marker uses the first input sample at least 10 pt away. Dots show stepper binding writes and observed button actions at lift. A write delivered after the final input sample sits at the right edge. The trace lists its recorded time. Scroll displacement uses the final observed position after lift.</p>
<p>The fast sequences came from XCTest. No movie frame separated those taps. The simulator can show which callbacks arrived, but cannot establish how glass reacts to a physical finger catching the button during its return.</p>
</details>
<script type="application/json" id="data">CAPTURES</script>
<script>
const data=JSON.parse(document.getElementById("data").textContent);
const $=id=>document.getElementById(id);
let device="iPhone", theme=matchMedia("(prefers-color-scheme:dark)").matches?"dark":"light", index=29;
const controls={fixed:"Fixed button",scrolling:"Scrolling button",plus:"Stepper from +",minus:"Stepper from −",background:"Page"};
const gestures={double:"double tap",triple:"triple tap",shortHold:"short hold",tap:"tap",coordinateDouble:"coordinate taps",
 hold:"hold",early:"fast swipe",slow:"slow swipe",held:"swipe after hold",delayed:"delayed swipe",recovery:"recovery tap",
 reverse:"hold and reverse",cross:"cross",reset:"reset scroll"};
const ms=n=>n.toFixed(1)+" ms",pt=n=>n.toFixed(1)+" pt";
const change=pair=>pair[1]-pair[0];
const displacement=c=>c.scroll.at(-1)-c.scroll[0];
function render(){
  document.documentElement.classList.toggle("dark",theme==="dark");
  for(const id of ["iPad","iPhone","light","dark"])$(id).setAttribute("aria-pressed",id===device||id===theme);
  const run=data[device][theme], c=run.contacts;
  $("os").textContent=run.conditions.platform+" "+run.conditions.os.split(" ")[1]+" · Simulator · "+run.conditions.scale+"×";
  $("sheets").replaceChildren();
  for(const [row,pos] of [5,11,29,47].entries()){
    const btn=row<2,contact=c[pos],name=controls[contact.control],card=document.createElement("article");
    const labels=btn?["Rest","Held","Released"]:["Rest","Held","Reversed"];
    const pictures=run.frames[row];
    let result,detail;
    if(btn){
      const double=c.slice(pos-5,pos-3).reduce((n,k)=>n+change(k.actions),0);
      const triple=c.slice(pos-3,pos).reduce((n,k)=>n+change(k.actions),0);
      const sample=run.optics[pos],peak=Math.max(...sample.press.map(pair=>pair[1]));
      result=pt(sample.beforePt)+" → "+pt(peak);
      detail="<b>"+double+" of 2</b> taps fired in the double tap and <b>"+triple+" of 3</b> in the triple tap.";
    }else{
      const hold=c[pos-2],quick=c[pos+1],slow=c[pos+4];
      result="First repeat "+ms(hold.steps[0][0]);
      detail="The fast swipe scrolled <b>"+pt(displacement(quick))+"</b>. The slow swipe scrolled <b>"+pt(displacement(slow))+"</b>.";
    }
    card.innerHTML='<div class="row"><h3>'+name+'</h3><small>'+result+'</small></div>'+
      '<div class="crop"><img alt="'+name+' at '+labels.join(", ").toLowerCase()+'"></div>'+
      '<div class="captions">'+labels.map((l,i)=>'<span title="Movie frame '+pictures[i]+'">'+l+'</span>').join("")+'</div><p>'+detail+'</p>';
    const img=card.querySelector("img");
    img.src=run.sheet;img.style.transform="translateY(-"+row*25+"%)";
    $("sheets").append(card);
  }
  $("contact").replaceChildren(...c.map((r,i)=>new Option((i+1)+" · "+controls[r.control]+" · "+gestures[r.gesture]+(r.tapCount>1?" "+r.tapCount:""),i)));
  show(index);
}
function show(n){
  const run=data[device][theme], count=run.contacts.length;
  index=(n+count)%count;
  $("contact").value=index;
  const c=run.contacts[index],actions=change(c.actions),duration=c.durationMs;
  const measures=[["Contact",ms(duration)],["First 10 pt",c.tenPtMs===null?"—":ms(c.tenPtMs)],
    ["Scroll",pt(displacement(c))],["Button actions",actions],["Stepper value",c.quantity.join(" → ")]];
  $("measure").innerHTML=measures.map(([label,value])=>"<div><dt>"+label+"</dt><dd>"+value+"</dd></div>").join("");
  $("bar").replaceChildren();
  function mark(time,style){
    const item=document.createElement("i");item.className=style;
    item.style.left=Math.min(100,100*time/duration)+"%";$("bar").append(item);
  }
  if(c.tenPtMs!==null)mark(c.tenPtMs,"mark");
  if(actions)mark(duration,"dot");
  for(const [time] of c.steps)mark(time,"dot");
  const line=c.steps.length?c.steps.map(([time,value])=>ms(time)+" → "+value).join("　 ·　 "):
      actions?"Button fired at lift.":c.control==="background"?"The fixture reset the page.":"No control action.";
  $("events").textContent=line+(c.tapCount>1?"　Contact "+c.tapCount+" arrived "+ms(c.deliveryGapMs)+" after the previous lift.":"");
}
for(const id of ["iPhone","iPad"])$(id).onclick=()=>{device=id;render()};
for(const id of ["dark","light"])$(id).onclick=()=>{theme=id;render()};
$("prev").onclick=()=>show(index-1);$("next").onclick=()=>show(index+1);
$("contact").onchange=()=>show(+$("contact").value);
render();
</script></html>'''


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=HERE.parent/"evidence/interaction/apple-27/handoff")
    parser.add_argument("--output", type=Path, default=HERE.parent/"target/handoff.html")
    args = parser.parse_args()
    if args.output.suffix.lower() != ".html":
        parser.error("Supply an HTML destination")
    payload = json.dumps(read(args.root), separators=(",", ":"), allow_nan=False).replace("<", r"\u003c")
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(PAGE.replace("CAPTURES", payload), encoding="utf-8")
    print(args.output)


if __name__ == "__main__":
    main()
