// Browser actions must agree with the glass face, even across a host update.
// Optional positional argument: an extracted, versioned Web module directory.
import assert from "node:assert/strict";
import {readFile} from "node:fs/promises";
import {join,resolve} from "node:path";
import {fileURLToPath} from "node:url";
import {build} from "esbuild";
import {chromium,firefox,webkit} from "playwright";
import {withTouch} from "./inspect/contact.mjs";

const baseline=process.argv.includes("--baseline");
const packets=process.argv.includes("--packets");
const path=process.argv.slice(2).find(arg=>!arg.startsWith("--"));
const root=path?resolve(path):fileURLToPath(new URL("../../ports/web/",import.meta.url));
const {outputFiles}=await build({entryPoints:[join(root,"button.mjs")],
  bundle:true,write:false,format:"iife",globalName:"glass",loader:{".wgsl":"text"}});
const css=await readFile(join(root,"layout.css"),"utf8");

async function install(page,navigation) {
  await page.setContent(`<!doctype html><meta name="viewport" content="width=device-width,initial-scale=1">
    <style>${css} body {margin:36px} button span {width:132px;height:44px}</style>
    <form id="post"><section><button type="submit" name="action" form="post" value="save"><span>Save</span></button></section></form><form id="other"></form>`);
  await page.addScriptTag({content:outputFiles[0].text});
  return page.evaluate(navigation=>{
    const button=document.querySelector("button"), panel=button.parentElement, face=button.firstElementChild;
    const events=[];
    button.addEventListener("click",event=>events.push(event.isTrusted?"native":"explicit"));
    button.form.onsubmit=event=>{event.preventDefault();events.push("submit")};
    document.querySelector("#other").onsubmit=event=>{event.preventDefault();events.push("other")};
    const controller=glass.mountGlassButton(button,{navigation});
    const box=button.getBoundingClientRect();
    const pressure=()=>Number(face.style.getPropertyValue("--gl-pressure"));
    window.fixture={button,panel,controller,events,pressure};
    return [box.left+box.width/2,box.top+box.height/2];
  },navigation);
}

const trials=["plain","same","disabled","inert","hidden","aria","escape","pagehide","cancel",
  "form","type","command","endpoint","owner","lift","repaint","fresh"];
async function run(page,kind,center) {
  const [x,y]=center;
  const results={};
  for(const mode of trials) {
    async function press({start,lift}) {
      await start(x,y);
      await page.evaluate(()=>new Promise(requestAnimationFrame));
      const down=await page.evaluate(()=>fixture.pressure());
      if(mode==="escape") await page.keyboard.press("Escape");
      else await page.evaluate(({mode,kind})=>{
        const {button,panel,controller}=fixture;
        switch(mode) {
          case "same": panel.setAttribute("aria-disabled","false");panel.setAttribute("aria-disabled","false");break;
          case "disabled": button.disabled=true;button.disabled=false;break;
          case "inert": panel.inert=true;panel.inert=false;break;
          case "hidden": panel.hidden=true;panel.hidden=false;break;
          case "aria": panel.setAttribute("aria-disabled","true");panel.removeAttribute("aria-disabled");break;
          case "pagehide": dispatchEvent(new Event("pagehide"));break;
          case "cancel": controller.cancel();break;
          case "form": button.setAttribute("form","other");break;
          case "type": button.type="reset";button.type="submit";break;
          case "command": button.value="delete";break;
          case "endpoint": button.form.action="/archive";break;
          case "owner": button.form.id="detached";document.forms[1].id="post";break;
          case "lift": button.addEventListener(kind==="space"?"keyup":"pointerup",()=>{
            button.value="delete";
          },{once:true});break;
          case "repaint": button.value="save";button.type="submit";break;
        }
      },{mode,kind});
      await page.evaluate(()=>new Promise(requestAnimationFrame));
      const held=await page.evaluate(()=>fixture.pressure());
      await lift();
      await page.evaluate(()=>new Promise(requestAnimationFrame));
      results[mode]=await page.evaluate(({down,held})=>({
        pressure:[down,held,fixture.pressure()],actions:fixture.events.splice(0)
      }),{down,held});
      if (["form","command","endpoint","owner","lift"].includes(mode)) await page.evaluate(()=>{
        const {button,panel}=fixture;
        panel.parentNode.id="post";
        panel.parentNode.removeAttribute("action");
        document.forms[1].id="other";
        button.setAttribute("form","post");
        button.value="save";
      });
    }
    if(kind==="touch") await withTouch(page,press);
    else if(kind==="mouse") await press({
      start:async(x,y)=>{await page.mouse.move(x,y);await page.mouse.down()},lift:()=>page.mouse.up()
    });
    else await press({
      start:async()=>{await page.locator("button").focus();await page.keyboard.down("Space")},
      lift:()=>page.keyboard.up("Space")
    });
  }
  return results;
}

// The native action still owns valid re-entry, focus and explicit clicks.
// One physical key or pointer must not donate a second release to the other.
async function handoff(page,[x,y]) {
  const sample={};
  async function read(name) {
    await page.evaluate(()=>new Promise(requestAnimationFrame));
    sample[name]=await page.evaluate(()=>fixture.events.splice(0));
  }
  await page.mouse.move(x,y);
  await page.mouse.down();
  await page.mouse.move(x+145,y);
  await page.mouse.move(x,y);
  await page.mouse.up();
  await read("reentry");
  await page.mouse.down();
  await page.mouse.move(x+145,y);
  await page.mouse.up();
  await read("outside");
  await page.locator("button").focus();
  await page.keyboard.down("Enter");
  await page.keyboard.down("Enter");
  await page.keyboard.down("Enter");
  await page.keyboard.up("Enter");
  await read("return");
  await page.keyboard.press("Enter");
  await read("retry");
  await page.keyboard.down("Space");
  await page.mouse.click(x,y);
  await page.keyboard.up("Space");
  await read("pointerTakesOver");
  await page.mouse.down();
  await page.locator("button").focus();
  await page.keyboard.press("Space");
  await page.mouse.up();
  await read("spaceTakesOver");
  await page.mouse.down();
  await page.evaluate(()=>{fixture.controller.cancel();fixture.button.click()});
  await page.mouse.up();
  await read("explicit");
  await page.mouse.click(x,y);
  await read("fresh");
  if(!baseline) for(const [name,actions] of Object.entries(sample))
    assert.deepEqual(actions,name==="outside"?[]:[name==="explicit"?"explicit":"native","submit"],
      name+" "+JSON.stringify(actions));
  return sample;
}

// Supply the same interrupted pen stroke as individual moves and as
// one hardware packet. Offer a compatibility click in either case.
async function packetOwnership(page,center) {
  const results=await page.evaluate(async ([clientX,clientY])=>{
    const {button,events,pressure}=fixture;
    const frame=()=>new Promise(requestAnimationFrame);
    const report={};
    for(const name of ["barrel","barrelPacket","eraser","eraserPacket","other","malformed",
      "unavailable","mouse","touch","fresh"]) {
      const pointerType=["mouse","touch"].includes(name)?name:"pen";
      const init={clientX,clientY,pointerType,pointerId:21,isPrimary:true,bubbles:true,cancelable:true};
      const send=(type,buttons,packet)=>{
        const event=new PointerEvent(type,{...init,buttons,detail:type==="click"?1:0});
        if(packet) Object.defineProperty(event,"getCoalescedEvents",{value:packet});
        return button.dispatchEvent(event);
      };
      let reads=0;
      const point={...init,timeStamp:performance.now(),buttons:1};
      const chord={...point,buttons:name.startsWith("eraser")?33:3};
      send("pointerdown",1);
      await frame();
      const down=pressure();
      if(name==="barrel" || name==="eraser") send("pointermove",chord.buttons);
      send("pointermove",1,()=>{
        reads++;
        if(name==="unavailable") throw Error("No history");
        if(name==="other") return [{...chord,pointerId:45},{...chord,pointerType:"touch"},point];
        if(name==="malformed") return [null,{...chord,clientX:NaN},point];
        return name==="fresh"?[point]:[point,chord,point];
      });
      await frame();
      const held=pressure();
      send("pointerup",0);
      const accepted=send("click",0);
      await frame();
      report[name]={reads,pressure:[down,held,pressure()],accepted,actions:events.splice(0)};
    }
    return report;
  },center);
  if(!baseline) for(const [name,result] of Object.entries(results)) {
    const valid=!/^(barrel|eraser)/.test(name);
    const reads=Number(!["barrel","eraser","touch","mouse"].includes(name));
    assert.deepEqual(result,{reads,pressure:[1,Number(valid),0],accepted:valid,
      actions:valid?["explicit","submit"]:[]},name+" "+JSON.stringify(result));
  }
  return results;
}

// Chromium dispatches real pen presses, moves, releases and compatibility clicks.
// Only the optional intermediate history packet is injected.
async function trustedPen(page,[x,y]) {
  const client=await page.context().newCDPSession(page);
  const results={};
  try {
    for(const chord of [3,33,1]) {
      await page.evaluate(chord=>{
        fixture.moves=0;
        window.addEventListener("pointermove",event=>{
          if(!event.isTrusted || event.pointerType!=="pen" || event.buttons!==1) return;
          fixture.moves++;
          const {pointerId,pointerType,clientX,clientY,timeStamp}=event;
          Object.defineProperty(event,"getCoalescedEvents",{value:()=>[
            {pointerId,pointerType,clientX,clientY,timeStamp,buttons:chord},event
          ]});
        },{capture:true,once:true});
      },chord);
      const send=(type,button,buttons,x)=>client.send("Input.dispatchMouseEvent",
        {type,x,y,pointerType:"pen",button,buttons,clickCount:button==="none"?0:1});
      await send("mousePressed","left",1,x);
      await send("mouseMoved","none",1,x+2);
      await send("mouseReleased","left",0,x+2);
      const row=await page.evaluate(()=>({moves:fixture.moves,actions:fixture.events.splice(0)}));
      if(!baseline) assert.deepEqual(row,{moves:1,actions:chord===1?["native","submit"]:[]});
      results[chord]=row;
    }
    // Lift the revoked finger on either side of the winning release.
    // Its compatibility click must neither submit nor steal that release.
    for(const pointerType of ["mouse","pen"]) for(const fingerFirst of [true,false]) {
      const send=down=>client.send("Input.dispatchMouseEvent",{x,y,pointerType,
        type:down?"mousePressed":"mouseReleased",button:"left",buttons:+down,clickCount:1});
      await withTouch(page,async({start,lift})=>{
        await start(x,y);
        await send(true);
        if(fingerFirst) await lift();
        if(!baseline) assert.deepEqual(await page.evaluate(()=>fixture.events),[]);
        await send(false);
        if(!fingerFirst) await lift();
      });
      const actions=await page.evaluate(()=>fixture.events.splice(0));
      if(!baseline) assert.deepEqual(actions,["native","submit"],pointerType+" takeover, finger first "+fingerFirst);
      results[pointerType+(fingerFirst?"Last":"First")]=actions;
    }
  } finally {await client.detach()}
  return results;
}

// In a plain line of text the anchor must own its whole painted face,
// including the parts above and below the font's line box.
async function linkEdges(page,navigation) {
  await page.evaluate(navigation=>{
    const row=document.body.appendChild(document.createElement("div"));
    row.innerHTML='<a href="#try"><span>Try Glassloom</span></a>';
    const link=row.firstElementChild;
    glass.mountGlassButton(link,{navigation});
    link.onclick=e=>{e.preventDefault(); if(e.isTrusted) fixture.events.push("link")};
    fixture.events.length=0;
  },navigation);
  const {x,y,width,height}=await page.locator("a > span").boundingBox();
  assert(height>=44);
  const actions=[];
  for(const at of [y+3,y+height-3]) {
    await page.mouse.click(x+width/2,at);
    actions.push(await page.evaluate(()=>fixture.events.splice(0)));
    await page.touchscreen.tap(x+width/2,at);
    actions.push(await page.evaluate(()=>fixture.events.splice(0)));
  }
  if(!baseline) assert.deepEqual(actions,[["link"],["link"],["link"],["link"]]);
  return actions;
}

const report={};
for(const engine of [chromium,webkit,firefox]) {
  const browser=await engine.launch();
  try {
    const record=report[engine.name()]={version:browser.version()};
    for(const navigation of [false,true]) {
      const variant=record[navigation?"navigation":"standalone"]={};
      const page=await browser.newPage({viewport:{width:390,height:844},deviceScaleFactor:2,hasTouch:true,
        reducedMotion:"reduce",colorScheme:navigation?"dark":"light"});
      const center=await install(page,navigation);
      const sample=await packetOwnership(page,center);
      if(engine===chromium) sample.trustedPen=await trustedPen(page,center);
      if(packets) {
        Object.assign(variant,sample);
        await page.close();
        continue;
      }
      for(const kind of engine===chromium?["mouse","space","touch"]:["mouse","space"]) {
        const rows=variant[kind]=await run(page,kind,center);
        if(!baseline) for(const [mode,row] of Object.entries(rows)) {
          const valid=["plain","same","repaint","fresh"].includes(mode);
          assert.deepEqual(row,{pressure:[1,Number(valid||mode==="lift"),0],actions:valid?["native","submit"]:[]},
            engine.name()+" "+kind+" "+mode+" "+JSON.stringify(row));
        }
      }
      variant.handoff=await handoff(page,center);
      variant.linkEdges=await linkEdges(page,navigation);
      await page.close();
    }
  } finally {await browser.close()}
}
console.log(JSON.stringify(report,null,2));
