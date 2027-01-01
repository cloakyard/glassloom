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
    // Tint follows the physical end of a horizontal touch. An overpull
    // must never turn the preview into a larger release target.
    for (const side of [-1,1]) for (const blocked of [false,true]) {
      const {dock,changes,bar,send}=fixture("c",blocked);
      const end=side===(dir==="rtl"?1:-1)?"a":"c";
      const expected=pointerType==="touch" && !(blocked && end==="a")?end:"c";
      const preview=()=>bar.querySelector("[data-gl-highlight]")?.id;
      for (const dy of [0,90,0]) {
        send("pointermove",side*200,dy);
        if (preview()!==expected) failed(blocked?"disabledEdge":"edge");
      }
      send("pointerup",side*200);
      if (dock.value!=="c" || changes.length || preview()) failed("outsideLift");
      dock.destroy();
    }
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
      const checkExit=()=>pointerType==="touch" && exit!=="disabled"?check("c",c):check("b",b);
      checkExit();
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
      checkExit();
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

// Compare the same stationary overpull before and after a system motion
// change. A second pass approaches the far edge while motion is off.
// Use Chromium's touch routing so a cancelled drag cannot hide a late tap.
async function restoreMotion(browser,width) {
  const page=await browser.newPage({viewport:{width,height:844},hasTouch:true});
  const results=[];
  try {
    const cdp=await page.context().newCDPSession(page);
    async function touch(type,x) {
      await cdp.send("Input.dispatchTouchEvent",{type,touchPoints:x==null?[]:[{x,y:58}]});
      // Delivery can trail dispatch. Keep the current preference until
      // the dock actually receives this move.
      if (type==="touchMove") await page.waitForFunction(at=>window.grip.x===at,x,{timeout:4000});
    }
    await page.setContent('<!doctype html><style>'+css.join("\n")+'</style><body style="margin:30px"></body>');
    await page.addScriptTag({content:outputFiles[0].text});
    const read=async reduced=>{
      await page.waitForFunction(expected=>{
        const {dock,bar}=window.grip;
        return bar.hasAttribute("data-gl-tracking") && !dock.pressurePending &&
          (expected ? !dock.lift : dock.lift>.99);
      },reduced,{timeout:4000});
      return page.evaluate(()=>{
        const {dock,bar,changes}=window.grip;
        const tabs=[...bar.querySelectorAll("button")].sort((a,b)=>
          a.getBoundingClientRect().left-b.getBoundingClientRect().left);
        const end=window.grip.x<tabs[0].getBoundingClientRect().left ? tabs[0] : tabs.at(-1);
        if (dock.value!=="b" || changes.length || bar.querySelector("[data-gl-highlight]")!==end)
          throw Error("An overpull must preview the far tab without selecting it");
        const {x,width}=dock.indicator.getBoundingClientRect();
        return [x,width,dock.tension].map(n=>+n.toFixed(4));
      });
    };
    // Both touch points lie outside the 308 px rail at x=30.
    for (const dir of ["ltr","rtl"]) for (const [x,opposite] of [[24,342],[342,24]]) {
      let reference;
      for (const exit of ["cancel","outside","reenter","scroll","wheel","translate","select","covered"]) {
        const entry=await page.evaluate(({dir,x,exit})=>{
          window.grip?.dock.destroy();
          document.body.innerHTML='<nav style="width:308px" dir="'+dir+'"><div data-gl-section="views" role="tablist">'+
            ["a","b","c"].map((id,i)=>'<button style="flex:0 0 '+[60,148,92][i]+'px" id="'+id+
              '" role="tab" aria-controls="p'+id+'">'+id+'</button>').join("")+
            '</div></nav><main id="pa"></main><main id="pb"></main><main id="pc"></main>';
          const bar=document.querySelector("nav"),changes=[];
          if (exit==="scroll" || exit==="wheel") {
            const host=document.createElement("div");
            bar.replaceWith(host);
            host.append(bar);
            host.attachShadow({mode:"open"}).innerHTML=
              '<div style="height:90px;overflow:auto"><slot></slot><div style="height:100px"></div></div>';
          }
          const adaptive=exit==="outside" ? {} : {outsideRelease:"select"};
          const dock=controls.mountTabDock(bar,{selection:"b",onChange:k=>changes.push(k),adaptive});
          window.grip={dock,bar,changes};
          bar.addEventListener("pointermove",e=>{
            if (e.isTrusted && e.pointerType==="touch") window.grip.x=e.clientX;
          });
          const boxes=[...bar.querySelectorAll("button")].map(tab=>{
            const {left,width}=tab.getBoundingClientRect();
            return {id:tab.id,center:left+width/2,width};
          }).sort((a,b)=>a.center-b.center);
          return {start:boxes[1],edge:boxes[x<boxes[1].center ? 0 : 2]};
        },{dir,x,exit});
        const {start,edge}=entry;
        await touch("touchStart",start.center);
        await touch("touchMove",exit==="outside" ? opposite : x);
        const held=await read(false);
        if (exit==="cancel") reference=held;
        assert(Math.abs(reference[1]-edge.width)<.05 && Math.abs(held[2])>.1);
        assert.equal(Math.sign(held[2]),Math.sign(reference[2])*(exit==="outside" ? -1 : 1));
        await page.emulateMedia({reducedMotion:"reduce"});
        await read(true);
        if (exit==="outside") await touch("touchMove",x);
        const quiet=await read(true);
        assert.deepEqual(quiet,[edge.center-edge.width/2,edge.width,0]);
        await page.emulateMedia({reducedMotion:"no-preference"});
        const restored=await read(false);
        const matched=reference.every((n,i)=>Math.abs(n-restored[i])<(i===2 ? .002 : .05));
        results.push({width,dir,x,exit,reference,restored,matched});
        if (!baseline) assert(matched,JSON.stringify(results.at(-1)));
        if (["reenter","scroll","wheel","translate"].includes(exit)) await touch("touchMove",edge.center);
        if (exit==="covered") await page.evaluate(center=>{
          const cover=document.createElement("div");
          cover.style.cssText="position:fixed;z-index:100;top:0;height:140px;width:30px;left:"+(center-15)+"px";
          document.body.append(cover);
        },edge.center);
        // The same tab ends up under the finger, but the original grip
        // must have ended as soon as the rail moved away.
        if (exit==="wheel") {
          await page.mouse.move(174,105);
          await page.mouse.wheel(0,45);
          await page.waitForFunction(()=>window.grip.bar.parentElement.shadowRoot.firstChild.scrollTop>0);
          await page.mouse.wheel(0,-45);
          await page.waitForFunction(()=>window.grip.bar.parentElement.shadowRoot.firstChild.scrollTop===0);
        }
        if (exit==="scroll" || exit==="translate") await page.evaluate(async exit=>{
          const {bar}=window.grip, pane=bar.parentElement.shadowRoot?.firstChild;
          if (exit==="scroll") pane.scrollTop=45;
          else bar.style.transform="translateY(24px)";
          const paint=()=>new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r)));
          await paint();
          if (pane) pane.scrollTop=0;
          else bar.style.transform="";
          await paint();
        },exit);
        await touch(exit==="cancel"?"touchCancel":"touchEnd");
        const state=await page.evaluate(()=>{
          const {dock,bar,changes}=window.grip;
          return [dock.value,changes,bar.matches("[data-gl-pressed],[data-gl-tracking]"),
            bar.contains(document.activeElement)?document.activeElement.id:null];
        });
        const commit=exit==="reenter" || exit==="select" && !baseline;
        assert.deepEqual(state,commit?[edge.id,[edge.id],false,edge.id]:["b",[],false,null]);
      }
    }
    assert.deepEqual(await page.pageErrors(),[]);
    return results;
  } finally {await page.close();}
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
    if (engine===chromium) for (const width of [390,820]) {
      const cases=await restoreMotion(browser,width);
      console.log(JSON.stringify({version:browser.version(),cases}));
    }
    console.log(engine.name(),browser.version(),JSON.stringify(total));
    if (!baseline) assert.deepEqual(total,{lifts:576,heldMoves:2880,invalidations:0,rectReads:0,missedStarts:0,
      outsideMoves:2880,outsideReads:2880,outsidePaints:0});
  } finally {await browser.close();}
}
