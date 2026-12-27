"""Embed two real button reversals and corresponding queue-only measurements."""
from argparse import ArgumentParser
from base64 import b64encode
from itertools import groupby
import json
import os
from pathlib import Path
import sys
from urllib.parse import quote

import numpy as np
from PIL import Image

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[3]
BASE = REPO/"evidence/interaction/apple-27"
OUT = REPO/"target/button-order.html"
TRIAL = "light/layer/brick-2"
sys.dont_write_bytecode = True
sys.path.insert(0, str(REPO/"scripts"))
from button_order import VERIFY, reference, positions_for, audit


def href(path):
    return quote(os.path.relpath(path.resolve(), OUT.parent))


def read(folder, name, reverse, chart):
    report = json.loads((folder/"order.json").read_text())
    assert report == audit(folder, queue_only=report["queue_only"]), "Run the order check again"
    assert report["reversed"] == reverse
    assert len(report["runs"]) == 24 and report["summary"]["layer"]["trials"] == 8
    trial = report["runs"][TRIAL]
    root = folder/TRIAL
    trace = json.loads((root/"timeline.json").read_text())
    assert trace["schedule"] == "layer" and not trace["dark"] and trace["scale"] == 2
    assert trace["os"] == report["os"] and trace["input"] == "wheel"
    assert [e["offset"] for e in trace["events"]] == VERIFY["OFFSETS"].tolist()
    # Read exactly the prepacked, lossless atlas. Never repack the source recordings.
    ids = np.fromfile(root/"frame-index.bin", "<u2")
    atlas = root/"frames.webp"
    times = trace["frames_ms"]
    assert len(ids) == len(times)
    with Image.open(atlas) as image:
        assert image.width == 2240 and image.height % 80 == 0
        tiles = np.asarray(image).reshape(-1,80,10,224,3).transpose(0,2,1,3,4).reshape(-1,80,224,3)
    offsets, _ = positions_for(tiles[:int(ids.max())+1], chart, root)
    positions = offsets[ids].tolist()
    changes = {ms:n for n,ms in VERIFY["changes"](positions,times)}
    windows = []
    step = 0
    for ms,offset,tile in zip(times,positions,ids,strict=True):
        step = changes.get(ms,step)
        windows.append(dict(ms=ms, step=step, offset=offset, tile=int(tile)))
    rows = sorted((d for d in trace["drawables"] if d.get("presented_ms",0)>0),
                  key=lambda r:r["presented_ms"])
    metal = []
    for stamp, group in groupby(rows,key=lambda r:r["presented_ms"]):
        items = list(group)
        metal.append(dict(ms=stamp, step=items[0]["step"] if len({r["step"] for r in items})==1 else None,
                          draws=[dict(step=r["step"],id=r["id"],tx=r["transaction"],
                                      encoded=r["encoded_ms"],offset=-r["image_x_px"]/2) for r in items]))
    assert sum(len(s["draws"]) for s in metal) == trial["metal"]["presented"]
    assert sum(r["transaction"] for r in trace["drawables"]) == trial["metal"]["transactions"]
    cases = {}
    for anchor in (79,92):
        origin = trace["events"][anchor-1]["ms"]
        case = dict(origin=origin)
        for key, points in (("metal",metal),("window",windows)):
            sample = [dict(p,t=p["ms"]-origin) for p in points if -16 <= p["ms"]-origin <= 64]
            for i,row in enumerate(sample):
                prior = sample[i-1] if i else None
                row["stale"] = bool(prior and prior["step"] is not None and row["step"] is not None
                                    and prior["step"]>row["step"])
            case[key] = sample
        cases[anchor] = case
    return dict(name=name, os=report["os"], raw=href(folder/"order.json"),
                trace=href(root/"timeline.json"), summary=report["summary"]["layer"],
                grade=trial["verdict"], cases=cases, queue=report["queue_only"],
                atlas="data:image/webp;base64,"+b64encode(atlas.read_bytes()).decode(),
                pairs=dict(metal=trial["metal"]["reversals"],window=trial["stream_reversals"]))


HTML = r'''<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="color-scheme" content="light dark"><title>One point back · Glassloom</title>
<style>
:root{font:16px/1.5 -apple-system,BlinkMacSystemFont,system-ui,sans-serif;color-scheme:light dark;--bg:#f2f5fa;--surface:white;--ink:#122237;--muted:#52647b;--rule:#dbe4ed;--blue:#0064bc;--violet:#8050ba;--red:#bc3134;--bluefill:#e8f2ff;--rose:#fff0ef;--faint:#f4f7fb}
@media(prefers-color-scheme:dark){:root{--bg:#0c1017;--surface:#181f29;--ink:#f4f7fc;--muted:#b2c1d3;--rule:#364459;--blue:#77c1ff;--violet:#cfa3ff;--red:#ff9b9a;--bluefill:#123456;--rose:#40232c;--faint:#202936}}
*{box-sizing:border-box}body{margin:auto;max-width:1232px;padding:30px clamp(14px,3vw,40px) 48px;background:var(--bg);color:var(--ink);font-variant-numeric:tabular-nums}
h1,h2,p,figure{margin:0}h1{font-size:clamp(33px,5vw,54px);letter-spacing:-.047em;line-height:1.06;margin:13px 0}h2{font-size:21px;letter-spacing:-.028em}
p,small,.muted{color:var(--muted)}small{font-size:13px}.intro{max-width:78ch;font-size:17px}a{color:var(--blue);font-weight:550;text-decoration-thickness:1px;text-underline-offset:3px}
header,.row,.nav,.legend{display:flex;align-items:center;justify-content:space-between;gap:10px;flex-wrap:wrap}header{font-size:14px}header b{letter-spacing:.07em}
.nav{margin:25px 0 12px}.switch{display:flex;gap:3px;border-radius:28px;background:var(--surface);padding:4px;box-shadow:0 1px 4px #172e5324}
button{font:inherit;font-size:15px;font-weight:600;min-height:44px;color:var(--blue);background:transparent;cursor:pointer;border:0;padding:8px 17px;border-radius:24px}
button[aria-pressed=true]{color:white;background:#065eb8}button:disabled{opacity:.35;cursor:default}button:hover:not(:disabled,[aria-pressed=true]){background:var(--bluefill)}
:focus-visible{outline:3px solid var(--blue);outline-offset:3px}.scrub{display:flex;align-items:center;gap:10px}
.scrub button{width:44px;font-size:20px;background:var(--surface);padding:0;flex-shrink:0}input{accent-color:var(--blue);min-width:0;width:100%;height:44px;cursor:pointer}
output{font-size:15px;font-weight:600;min-width:92px;text-align:right}.legend{justify-content:flex-start;font-size:13px;color:var(--muted);margin:4px 0 18px;gap:8px 17px}
#focus{border-left:3px solid var(--red);padding-left:12px;color:var(--ink);margin:16px 0;max-width:90ch}
#cards{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,326px),1fr));gap:14px}
article,.table{background:var(--surface);border:1px solid var(--rule);border-radius:22px;overflow:hidden}
article{padding:18px;min-width:0}article h2{font-size:19px}article svg{width:100%;display:block;max-height:238px;overflow:visible}
svg text{fill:var(--muted);font-size:12px;font-family:inherit}svg line{stroke:var(--rule)}
.tag{font-size:13px;font-weight:600;color:var(--muted)}.red{color:var(--red)}.blue{color:var(--blue)}.violet{color:var(--violet)}
.read{border-radius:15px;padding:12px;background:var(--faint);font-size:14px;min-height:126px}
.read.stale{background:var(--rose)}.read b{font-size:19px;letter-spacing:-.02em}.read p{margin-top:5px}
.crop{width:224px;height:80px;margin:12px auto 0;border-radius:9px;max-width:100%;background-repeat:no-repeat}
.links{display:flex;gap:20px;margin-top:10px;font-size:14px}.links a{display:inline-flex;align-items:center;min-height:44px}
section{margin-top:27px}.table{overflow-x:auto;margin:12px 0}table{width:100%;border-collapse:collapse;white-space:nowrap;font-size:14px}
td,th{padding:12px;text-align:right;border-bottom:1px solid var(--rule)}th{font-size:13px;color:var(--muted);font-weight:600}th:first-child,td:first-child{position:sticky;left:0;text-align:left;background:var(--surface);padding-left:18px;font-weight:600}tr:last-child td{border:none}
footer p,section p{font-size:14px;max-width:94ch;margin:8px 0}
@media(min-width:800px){#cards:has(article:only-child){max-width:530px}}
@media(max-width:650px){body{padding-top:18px}.nav{gap:12px}.switch{width:100%}.switch button{flex:1;padding:7px 5px;font-size:14px}article{padding:14px}.scrub{gap:5px}.intro{font-size:16px}header b{font-size:12px}.legend{font-size:12px;gap:8px}#focus{font-size:15px}}
</style></head><body>
<header><b>GLASSLOOM &nbsp; / &nbsp; FRAME ORDER</b><span class="muted">Mac · Local wheel · 2×</span></header>
<h1>One point back</h1>
<p class="intro">A moving backdrop briefly stepped backward under a glass button. The final still looked correct. <span id="comparison">Inspect two moments on the return leg, one recorded sample at a time.</span></p>
<main>
<div class="nav">
<div class="switch" role="group" aria-label="Return step"><button data-step="79">79 → 78</button><button data-step="92">92 → 91</button></div>
<div class="switch" role="group" aria-label="Observation"><button data-clock="metal">Metal presentation</button><button data-clock="window">Window crop</button></div>
<button id="jump">Jump to reversal</button>
</div>
<p id="focus"></p>
<div class="row"><strong id="heading"></strong><small>Light appearance · Input hint · Brick trial 2</small></div>
<div class="scrub"><button id="prev" aria-label="Previous baseline observation">←</button><input id="cursor" aria-label="Baseline observation" type="range" min="0" step="1"><button id="next" aria-label="Next baseline observation">→</button><output for="cursor" id="stamp"></output></div>
<div class="legend" id="legend"></div><div id="cards"></div>
<p class="muted" style="margin-top:10px;font-size:14px">Use the arrow keys to move through the earlier recording one sample at a time. Each run shows its last observation at or before the cursor, relative to its own wheel command. A position can lag without reversing. No positions are interpolated.</p>
<section><h2>All eight trials with a hint per input</h2>
<p>Each run group includes four trials per appearance and 96 commands per trial. Reversing the launch order changes which GPUI schedule ran first. All traces used the same outward and return motion.</p>
<div class="table" role="region" aria-label="Ordering and coverage across two appearances" tabindex="0">
<table><thead><tr><th>Run group</th><th>Transactions</th><th>Metal reversals</th><th>Mixed ties</th><th>Window reversals</th><th>Window steps</th><th>Window p95</th><th>Metal p95</th><th>Returned</th></tr></thead><tbody id="summary"></tbody></table></div>
</section></main>
<footer>
<p id="device"></p>
<p>Steps 1–48 move outward. Steps 49–96 return in one-point increments. Each window sample is matched against the exposed brick photograph. Window timestamps and Metal presentation timestamps measure different stages, so the same position cannot identify a specific drawable.</p>
<p>Only positive Metal presentation timestamps appear in the plot. A reversal is a strict backward step between successive unambiguous observations. Mixed ties have distinct steps at the same Metal time. Percentiles use the first observation of each available step, including tied timestamps. Missing positions contribute no latency sample.</p>
<p>This short, scripted test exercises a redraw hint on every wheel command. It does not measure physical touch latency, panel scanout or ordinary button taps.</p>
</footer>
<script>
const runs=__RUNS__, el=id=>document.getElementById(id), ms=x=>x.toFixed(3), rel=x=>(x>=0?'+':'−')+ms(Math.abs(x))+' ms';
let anchor=79, clock='metal';
const active=r=>r.cases[anchor], points=r=>active(r)[clock], baseline=()=>points(runs[0]);
const degrees=p=>p.draws?p.draws.map(d=>d.step):[p.step];
const label=r=>r.name;
if(runs.length===3&&runs.slice(1).every(r=>r.summary.transactions===0)&&runs[0].summary.transactions>0)
 el('comparison').textContent='The earlier version mixed transaction and command-buffer presentations. Both new runs used the command buffer alone. Compare the same two moments on the return leg.';
runs.forEach((r,i)=>document.documentElement.style.setProperty('--atlas-'+i,'url('+r.atlas+')'));
el('device').textContent=[...new Set(runs.map(r=>'macOS '+r.os.replace(/^Version /,'')))].join(' · ')+' · Simulated local wheel events in a 2× Mac window.';
el('summary').innerHTML=runs.map(r=>{const s=r.summary;return `<tr><td>${label(r)}</td><td>${s.transactions}/${s.submitted}</td><td>${s.metal.reversals}</td><td>${s.metal.ambiguous_stamps}</td><td>${s.stream.reversals}</td><td>${s.stream.positions}/${s.requested}</td><td>${ms(s.stream.p95_ms)} ms</td><td>${ms(s.metal.p95_ms)} ms</td><td>${s.correct_returns}/${s.trials}</td></tr>`}).join('');
function chart(rows,selected,time,low,high){
 const x=t=>33+(t+16)*271/80, y=n=>18+(high-n)*122/(high-low);
 let body='';
 for(let n=low;n<=high;n++)body+=`<line x1="33" x2="304" y1="${y(n)}" y2="${y(n)}"/><text x="24" y="${y(n)+4}" text-anchor="end">${n}</text>`;
 for(let n=-16;n<=64;n+=16)body+=`<text x="${x(n)}" y="161" text-anchor="middle">${n}</text>`;
 body+=`<line x1="${x(0)}" x2="${x(0)}" y1="6" y2="146" style="stroke:var(--muted);stroke-dasharray:3 4"/><line x1="${x(time)}" x2="${x(time)}" y1="6" y2="146" style="stroke:var(--ink);stroke-width:1.5"/>`;
 for(const p of rows){
  const a=x(p.t);
  for(const n of new Set(degrees(p))){
   const b=y(n), tx=p.draws?.some(r=>r.step===n&&r.tx), color=p.stale?'red':tx?'violet':'blue';
   body+=`<g transform="translate(${a},${b})" fill="var(--${color})"><title>Step ${n} · ${rel(p.t)}${p.stale?' · Reversal':''}</title>`;
   if(p===selected||p.stale)body+=`<circle r="9" fill="var(--surface)" stroke="var(--${p.stale?'red':'ink'})" stroke-width="2"/>`;
   body+=tx?'<path d="M0 -6 6 0 0 6 -6 0Z"/>':'<circle r="4.6"/>';body+='</g>'
  }
 }
 return `<svg viewBox="0 0 322 176" role="img" aria-label="Step by relative milliseconds. Observed sequence ${rows.map(p=>degrees(p).join(' and ')).join(', ')}">${body}</svg>`
}
function readout(r,p){
 if(!p)return '<div class="read">No earlier sample in view.</div>';
 let info=`<div class="read ${p.stale?'stale':''}"><div class="row"><b class="${p.stale?'red':''}">${p.step===null?'Mixed tie':'Step '+p.step}</b><span>${rel(p.t)}</span></div>`;
 if(clock==='metal'){
  info+=p.draws.map(d=>`<p><strong>${d.tx?'Transaction':'Command buffer'} #${d.id}</strong> · ${d.offset} pt<br>Encoded ${ms(d.encoded)} ms<br>Presented ${ms(p.ms)} ms</p>`).join('')
 }else{
  info+=`<p>${p.offset} pt · Sampled ${ms(p.ms)} ms</p><div class="crop" role="img" aria-label="Actual 224 by 80 window crop at ${p.offset} points" style="background-image:var(--atlas-${runs.indexOf(r)});background-position:${-224*(p.tile%10)}px ${-80*Math.floor(p.tile/10)}px"></div>`
 }
 return info+'</div>'
}
function render(){
 const slider=el('cursor'),time=baseline()[+slider.value].t, values=runs.flatMap(r=>points(r).flatMap(degrees));
 el('prev').disabled=slider.value==='0';el('next').disabled=slider.value===slider.max;
 el('stamp').value=rel(time);slider.setAttribute('aria-valuetext',rel(time)+' from command '+anchor);
 el('cards').innerHTML=runs.map(r=>{
  const rows=points(r),p=rows.findLast(x=>x.t<=time);
  return `<article><div class="row"><h2>${label(r)}</h2><span class="tag ${r.grade==='regressed'?'red':'blue'}">${r.grade}</span></div>
  <small>Command ${anchor} at ${ms(active(r).origin)} ms</small>
  ${chart(rows,p,time,Math.min(...values),Math.max(...values))}
  ${readout(r,p)}<div class="links"><a href="${r.raw}">Order report ↗</a><a href="${r.trace}">Timeline ↗</a></div></article>`
 }).join('')
}
function selectMoment(){
 document.querySelectorAll('[data-step]').forEach(b=>b.setAttribute('aria-pressed',+b.dataset.step===anchor));
 document.querySelectorAll('[data-clock]').forEach(b=>b.setAttribute('aria-pressed',b.dataset.clock===clock));
 const m=runs[0].pairs[clock].find(p=>p.steps[0]===anchor);
 const rows=baseline(),i=rows.findIndex(p=>p.stale&&p.step===anchor-1);
 el('cursor').max=rows.length-1;el('cursor').value=i;
 el('heading').textContent='Time relative to command '+anchor;
 el('legend').innerHTML=(clock==='metal'?'<span class="blue">● Command buffer</span><span class="violet">◆ Transaction</span>':'<span class="blue">● Captured position</span>')+'<span class="red">◉ Reversal</span><span>┊ Input</span><span>│ Cursor</span>';
 if(clock==='metal'){
  const a=m.drawables[0][0],b=m.drawables[1][0];
  el('focus').textContent=`The older command buffer #${b.id} was encoded ${ms(m.encoding_lead_ms)} ms before transaction #${a.id}. It appeared ${ms(m.gap_ms)} ms later, moving the backdrop from ${a.offset_pt} to ${b.offset_pt} pt.`
 }else{
  el('focus').textContent=`The baseline window returned to step ${anchor-1} just ${ms(m.gap_ms)} ms after step ${anchor}. The next capture at or beyond step ${anchor} followed ${ms(m.next_at_or_beyond_ms)} ms later. The crops below are actual captured pixels.`
 }
 render()
}
for(const b of document.querySelectorAll('[data-step]'))b.onclick=()=>{anchor=+b.dataset.step;selectMoment()};
for(const b of document.querySelectorAll('[data-clock]'))b.onclick=()=>{clock=b.dataset.clock;selectMoment()};
el('jump').onclick=selectMoment;el('cursor').oninput=render;
el('prev').onclick=()=>{el('cursor').stepDown();render()};el('next').onclick=()=>{el('cursor').stepUp();render()};selectMoment();
</script></body></html>'''

if __name__=="__main__":
    parser = ArgumentParser(description=__doc__)
    if not __debug__:
        parser.error("Run with assertions enabled")
    parser.add_argument('--baseline-only',action='store_true')
    parser.add_argument('--forward',type=Path,default=BASE/'ordered-input/button')
    parser.add_argument('--reverse',type=Path,default=BASE/'ordered-input/button-reverse')
    args=parser.parse_args()
    chart=reference("brick")
    runs=[read(BASE/'mac-0.3/button','Before',False,chart)]
    for key in ('metal','window'):
        for pair in runs[0]['pairs'][key]:
            start,end=pair['steps']
            rows=runs[0]['cases'][start][key]
            assert any(b['stale'] and [a['step'],b['step']]==[start,end]
                       and [round(p['ms'],3) for p in (a,b)]==pair['times_ms'] for a,b in zip(rows,rows[1:]))
    if not args.baseline_only:
        runs.extend([read(args.forward,'After · Forward',False,chart),
                     read(args.reverse,'After · Reverse',True,chart)])
        assert runs[1]['queue'] and runs[2]['queue']
    payload=json.dumps(runs,separators=(',',':'),allow_nan=False).replace('<',r'\u003c')
    OUT.parent.mkdir(exist_ok=True)
    OUT.write_text(HTML.replace('__RUNS__',payload))
    print(OUT, len(runs),'groups',OUT.stat().st_size,'bytes')
