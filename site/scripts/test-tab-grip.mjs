// Use the same contact coordinates in separate moves, one coalesced packet
// and a lift with no preceding move. No display timing is inferred here.
import assert from "node:assert/strict";
import {readFile} from "node:fs/promises";
import {join} from "node:path";
import {fileURLToPath} from "node:url";
import {build} from "esbuild";
import {chromium,firefox,webkit} from "playwright";

const root=process.argv[2] ?? fileURLToPath(new URL("../../ports/web/",import.meta.url));
const baseline=process.argv[3]==="--baseline";
const {outputFiles}=await build({entryPoints:[join(root,"navigation.mjs")],bundle:true,write:false,
  format:"iife",globalName:"controls",loader:{".wgsl":"text"}});
const css=await Promise.all(["layout","editor"].map(file=>readFile(join(root,file+".css"),"utf8")));

function exercise() {
  const frames=new Map();
  let now=performance.now()+500,serial=0;
  Object.defineProperty(performance,"now",{value:()=>now});
  Object.defineProperty(document.timeline,"currentTime",{get:()=>now});
  window.requestAnimationFrame=fn=>{frames.set(++serial,fn);return serial;};
  window.cancelAnimationFrame=id=>frames.delete(id);
  function tick(delay) {
    now+=delay;
    const batch=[...frames.values()];
    frames.clear();
    for (const fn of batch) fn(now);
  }
  const result={lifts:0,wrong:{},heldMoves:0,invalidations:0,rectReads:0,missedStarts:0,
    outsideMoves:0,outsideReads:0,outsidePaints:0};
  const failed=name=>result.wrong[name]=(result.wrong[name] ?? 0)+1;
  for (const dir of ["ltr","rtl"]) for (const pointerType of ["touch","pen","mouse"]) {
    function fixture(selected="a",disableFirst=false) {
      document.body.innerHTML='<nav style="width:308px" dir="'+dir+'"><div data-gl-section="views" role="tablist">'+
        ["a","b","c"].map(id=>'<button id="'+id+'" role="tab" aria-controls="p'+id+'">'+id+'</button>').join("")+
        '</div></nav><main id="pa"></main><main id="pb"></main><main id="pc"></main>';
      let paints=0;
      const changes=[];
      const bar=document.querySelector("nav"), b=bar.querySelector("#b");
      if (disableFirst) bar.querySelector("#a").disabled=true;
      const dock=controls.mountTabDock(bar,{selection:selected,onChange:key=>changes.push(key),
        adaptive:{invalidate:()=>paints++}});
      const box=b.getBoundingClientRect();
      const point=(type,dx,dy)=>new PointerEvent(type,{pointerType,pointerId:12,isPrimary:true,button:0,
        buttons:type==="pointerup" || type==="click" ? 0 : 1,bubbles:true,cancelable:true,detail:type==="click"?1:0,
        clientX:box.left+box.width/2+dx,clientY:box.top+box.height/2+dy});
      function send(type,dx=0,dy=0,via) {
        const e=point(type,dx,dy);
        Object.defineProperty(e,"timeStamp",{value:now});
        if (via) Object.defineProperty(e,"getCoalescedEvents",{value:()=>[
          {clientX:box.left+box.width/2+via[0],clientY:box.top+box.height/2+via[1],timeStamp:now-8}]});
        b.dispatchEvent(e);
      }
      send("pointerdown");
      return {dock,changes,bar,send,paints:()=>paints};
    }
    for (const [name,via,dx,dy,accept] of [
      ["vertical",null,1,14,false],["reverse",null,1,-14,false],
      ["boundary",null,1,6,true],["tie",null,8,8,true],
      ["turn",[8,0],1,14,true],["scroll",[1,-8],8,0,false],
      ["tie-turn",[-8,-8],1,-14,true],["edge-turn",[1,6],8,0,true],
    ]) for (const mode of ["move","packet","lift"]) {
      const {dock,changes,bar,send}=fixture();
      now+=80;
      if (via && mode!=="packet") send("pointermove",...via);
      now+=8;
      if (mode!=="lift") send("pointermove",dx,dy,mode==="packet" ? (via ?? [1,-3]) : null);
      if (changes.length || dock.value!=="a") throw Error("Committed before lift");
      send("pointerup",dx,dy);
      send("click",dx,dy);
      const expected=accept ? "b" : "a";
      if (dock.value!==expected || changes.join()!==(accept ? "b" : "") ||
          document.querySelector('[role="tab"][aria-selected=true]').id!==expected ||
          document.getElementById("p"+expected).hidden ||
          bar.matches("[data-gl-pressed],[data-gl-tracking]")) failed(name);
      result.lifts++;
      dock.destroy();
    }
    const {dock,changes,bar,send,paints}=fixture("b");
    tick(1200);
    tick(16);
    if (frames.size) throw Error("Held tab did not settle");
    let reads=0;
    for (const el of [bar,...bar.querySelectorAll("button")]) {
      const rect=el.getBoundingClientRect.bind(el);
      el.getBoundingClientRect=()=>{reads++;return rect();};
    }
    const before=paints();
    for (let i=0;i<120;i++) {
      send("pointermove",i%5-2,i%11-5);
      tick(8);
      result.heldMoves++;
    }
    result.invalidations+=paints()-before;
    result.rectReads+=reads;
    send("pointermove",3);
    if (!bar.hasAttribute("data-gl-tracking")) result.missedStarts++;
    send("pointercancel");
    send("pointerup");
    if (changes.length || dock.value!=="b" || bar.matches("[data-gl-pressed],[data-gl-tracking]"))
      throw Error("Cancelled grip survived lift");
    dock.destroy();
    if (!matchMedia("(prefers-reduced-motion: reduce)").matches) continue;
    // Follow a valid preview out of the row or over a disabled slot.
    // Only re-entry onto a live, unmoved destination may commit at lift.
    for (const exit of ["outside","disabled","reenter","shift"]) {
      const {dock,bar,send,changes,paints}=fixture("b",true);
      const buttons=[...bar.querySelectorAll("button")];
      const [a,b,c]=buttons.map(el=>el.getBoundingClientRect());
      const dx=rect=>rect.left+rect.width/2-b.left-b.width/2;
      function check(id,expected) {
        const rect=dock.indicator.getBoundingClientRect();
        if (Math.abs(rect.left-expected.left)>.1 || Math.abs(rect.width-expected.width)>.1 ||
            bar.querySelector("[data-gl-highlight]")?.id!==id || dock.value!=="b" || changes.length)
          throw Error("Invalid reduced-motion preview on "+exit);
      }
      send("pointermove",dx(c));
      check("c",c);
      const x=exit==="disabled" ? dx(a) : dx(c), y=exit==="disabled" ? 0 : 90;
      send("pointermove",x,y);
      check("b",b);
      let reads=0;
      for (const el of [bar,...buttons]) {
        const rect=el.getBoundingClientRect.bind(el);
        el.getBoundingClientRect=()=>{reads++;return rect();};
      }
      const before=paints();
      for (let i=0;i<60;i++) {
        tick(8);
        send("pointermove",x+i%5,y+i%6);
        result.outsideMoves++;
      }
      result.outsideReads+=reads;
      result.outsidePaints+=paints()-before;
      check("b",b);
      const reenter=exit==="reenter" || exit==="shift";
      if (reenter) {
        send("pointermove",dx(c));
        check("c",c);
      }
      if (exit==="shift") bar.style.transform="translateX(4px)";
      send("pointerup",reenter ? dx(c) : x,reenter ? 0 : y);
      const commit=exit==="reenter";
      if (dock.value!==(commit ? "c" : "b") || changes.join()!==(commit ? "c" : "") ||
          bar.matches("[data-gl-pressed],[data-gl-tracking]") || bar.querySelector("[data-gl-highlight]"))
        throw Error("Invalid reduced-motion lift on "+exit);
      dock.destroy();
    }
  }
  return result;
}

for (const engine of [chromium,firefox,webkit]) {
  const browser=await engine.launch();
  try {
    const total={};
    for (const width of [390,820]) for (const reducedMotion of ["reduce","no-preference"]) {
      const page=await browser.newPage({viewport:{width,height:844},reducedMotion});
      const errors=[];
      page.on("pageerror",e=>errors.push(e.message));
      await page.setContent("<!doctype html><style>"+css.join("\n")+"</style><body></body>");
      await page.addScriptTag({content:outputFiles[0].text});
      const r=await page.evaluate(exercise);
      await page.close();
      assert.deepEqual(errors,[]);
      for (const [name,count] of Object.entries({...r,...r.wrong})) {
        if (name!=="wrong") total[name]=(total[name]??0)+count;
      }
    }
    console.log(engine.name(),browser.version(),JSON.stringify(total));
    if (!baseline) assert.deepEqual(total,{lifts:576,heldMoves:2880,invalidations:0,rectReads:0,missedStarts:0,
      outsideMoves:2880,outsideReads:2880,outsidePaints:0});
  } finally {await browser.close();}
}
