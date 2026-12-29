// Pass a versioned Web module directory to replay an extracted package.
// Append --baseline only when recording an older build.
import assert from "node:assert/strict";
import {readFile} from "node:fs/promises";
import {join,resolve} from "node:path";
import {fileURLToPath} from "node:url";
import {build} from "esbuild";
import {chromium,webkit,firefox} from "playwright";
import {quiet,withTouch} from "./inspect/contact.mjs";

const root=process.argv[2]?resolve(process.argv[2]):fileURLToPath(new URL("../../ports/web",import.meta.url));
const baseline=process.argv[3]==="--baseline";
const {outputFiles}=await build({entryPoints:[join(root,"calendar.mjs")],bundle:true,write:false,format:"iife",globalName:"calendar"});
const css=await readFile(join(root,"layout.css"),"utf8");
function setup({dir,multiple,mode}) {
  window.fixture?.picker.destroy();
  const pane=document.querySelector("section"), host=pane.firstChild;
  pane.scrollTop=pane.scrollLeft=0;
  const changes=[], first="2024-01-31", next="2024-01-08";
  const options=date=>({value:multiple?[date]:date,anchor:date});
  const mount=multiple?calendar.mountMultiDatePicker:calendar.mountDatePicker;
  const picker=mount(host,{...options(first),dir,label:"Arrival",onChange:v=>changes.push(String(v))});
  const grid=host.querySelector(".gl-calendar-days");
  const day=grid.querySelector('[data-date="2024-01-18"]');
  picker.reveal(first);
  const box=day.getBoundingClientRect(), x=box.left+box.width/2, y=box.top+box.height/2;
  const sign=dir==="ltr"?-1:1;
  const point=(type,dx,dy=0,id=4)=>new PointerEvent("pointer"+type,{pointerId:id,pointerType:"touch",
    isPrimary:true,bubbles:true,cancelable:true,button:0,buttons:type==="up"?0:1,clientX:x+sign*dx,clientY:y+dy});
  const tap=mode.startsWith("tap");
  function start() {
    day.dispatchEvent(point("down",0));
    if (tap) return;
    const path={turn:[[20],[24,48]],batch:[[20],[24,48]],tie:[[10,10]],pan:[[0,-12]],other:[[0,40,8]]}[mode]??[];
    const history=path.map(args=>point("move",...args));
    const move=point("move",100);
    if (mode==="turn") for (const sample of history) grid.dispatchEvent(sample);
    else if (history.length) Object.defineProperty(move,"getCoalescedEvents",{value:()=>history});
    grid.dispatchEvent(move);
  }
  const frames=()=>new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(resolve)));
  async function interrupt() {
    switch (mode) {
      case "reveal": picker.reveal(next); break;
      case "update": picker.update(options(next)); break;
      case "focus": case "tapFocus": document.querySelector("input").focus(); break;
      case "scroll": pane.scrollTop=24; break;
      case "scrollBack": pane.scrollTop=24; await frames(); pane.scrollTop=0; break;
      case "resize": grid.style.width="225px"; break;
      case "resizeBack": grid.style.width="225px"; await frames(); grid.style.width=""; break;
      case "mirror": grid.dir=dir==="ltr"?"rtl":"ltr"; break;
      case "mirrorBack": grid.dir=dir==="ltr"?"rtl":"ltr"; grid.removeAttribute("dir"); break;
      case "same": picker.element.dir=dir; break;
      case "tapDisable": day.disabled=true; break;
      case "tapToggle": day.disabled=true;day.disabled=false;break;
      case "tapRemount": { const next=day.nextSibling; day.remove(); grid.insertBefore(day,next); break; }
      case "tapReplace": day.addEventListener("focus",()=>picker.update(options(next)),{once:true});break;
    }
  }
  function finish() {
    grid.dispatchEvent(point("up",tap?0:100));
  }
  function read() {
    const focused=document.activeElement;
    const result=[picker.cursor,String(picker.value),focused.dataset.date??focused.tagName,changes.splice(0)];
    pane.scrollTop=0;
    grid.removeAttribute("dir");
    grid.style.width="";
    picker.update(options(first),{resetPage:true});
    picker.reveal(first);
    return result;
  }
  function retry() {
    const node=grid.querySelector('[data-date="2024-01-18"]');
    node.dispatchEvent(point("down",0));
    grid.dispatchEvent(point("move",100));
    grid.dispatchEvent(point("up",100));
    return [picker.cursor,String(picker.value),changes.splice(0)];
  }
  window.fixture={picker,start,interrupt,finish,read,retry,changes};
  return {tap,x,y,end:x+sign*100};
}

// Only browser-routed touches can prove that the parent scrolled. Both
// axes are scrollable. A vertical pan must never select or page a day.
async function nativePan(page,touch,dir,multiple) {
  const results={};
  for (const mode of ["page","vertical","delegate","disabled"]) {
    const {x,y}=await page.evaluate(setup,{dir,multiple,mode});
    await page.evaluate(mode=>{
      const pane=document.querySelector("section");
      pane.firstChild.style.width="1000px";
      fixture.picker.update({swipe:mode!=="delegate",disabled:mode==="disabled"});
      fixture.cancelled=false;
      fixture.picker.element.addEventListener("pointercancel",()=>{fixture.cancelled=true});
    },mode);
    const vertical=mode==="vertical";
    await touch.start(x,y);
    await touch.move(x-(vertical?0:100),y-(vertical?100:0));
    // Settle the finger so the next contact cannot stop a native fling.
    await page.waitForTimeout(180);
    await touch.lift();
    const result=results[mode]=await quiet(page,()=>page.evaluate(()=>{
      const pane=document.querySelector("section"), {picker,cancelled,changes}=fixture;
      return {x:pane.scrollLeft>0,y:pane.scrollTop>0,cursor:picker.cursor,
        value:String(picker.value),changes,cancelled};
    }));
    if (!baseline) {
      const first="2024-01-31", turn=mode==="page";
      assert.deepEqual(result,{x:!vertical && !turn,y:vertical,cancelled:!turn,
        cursor:turn?(dir==="ltr"?"2024-02-29":"2023-12-31"):first,value:first,changes:[]},
        JSON.stringify({dir,multiple,mode,result}));
    }
  }
  await page.evaluate(()=>{document.querySelector("main").style.width=""});
  return results;
}

// A disabled ancestor keeps its descendants focusable. Verify keyboard
// navigation and detail-zero activations before and after reenabling it.
async function panel(page,dir,multiple) {
  const results={};
  for (const command of ["arrow","header","day"]) {
    await page.evaluate(setup,{dir,multiple,mode:command});
    await page.evaluate(()=>document.querySelector("main").setAttribute("aria-disabled","true"));
    const activate=()=>command==="arrow"?page.keyboard.press(dir==="ltr"?"ArrowLeft":"ArrowRight"):
      page.evaluate(command=>document.querySelector(command==="header"?".gl-calendar-forward":
        '[data-date="2024-01-18"]').click(),command);
    await activate();
    const blocked=await page.evaluate(()=>{
      document.querySelector("main").removeAttribute("aria-disabled");
      return fixture.read();
    });
    await activate();
    const active=await page.evaluate(()=>fixture.read());
    const first="2024-01-31", date="2024-01-18";
    const cursor={arrow:"2024-01-30",header:"2024-02-29",day:date}[command];
    const value=command==="day"?(multiple?date+","+first:date):first;
    assert.deepEqual(active,[cursor,value,cursor,command==="day"?[value]:[]]);
    if (!baseline) assert.deepEqual(blocked,[first,first,first,[]]);
    results[command]={blocked,active};
  }
  return results;
}

const rows=[];
for (const engine of [chromium,webkit,firefox]) {
  const browser=await engine.launch();
  try {
    const page=await browser.newPage({hasTouch:true,viewport:{width:390,height:844},deviceScaleFactor:2});
    const errors=[];
    page.on("pageerror",error=>errors.push(error.message));
    await page.setContent(`<!doctype html><meta name="viewport" content="width=device-width,initial-scale=1">
      <style>${css} section{overflow:auto;height:410px}main{height:1000px}</style><input><section><main></main></section>`);
    await page.addScriptTag({content:outputFiles[0].text});
    async function run(touch) {
      for (const dir of ["ltr","rtl"]) {
        await page.emulateMedia({colorScheme:dir==="ltr"?"light":"dark",reducedMotion:dir==="ltr"?"no-preference":"reduce"});
        for (const multiple of [false,true]) {
          const row={engine:engine.name(),version:browser.version(),dir,multiple,input:touch?"browser":"synthetic",cases:{}};
          for (const mode of ["key","reveal","focus","scroll","scrollBack","resize","resizeBack","mirror","mirrorBack",
            "tapDisable","tapToggle","tapRemount","tapFocus","tapReplace","update","escape","same","swipe","tap",
            ...touch?[]:["turn","batch","tie","pan","other"]]) {
            const {tap,x,y,end}=await page.evaluate(setup,{dir,multiple,mode});
            if (touch) {
              await touch.start(x,y);
              if (!tap) await touch.move(end,y);
            } else await page.evaluate(()=>fixture.start());
            if (mode==="key") await page.keyboard.press(dir==="ltr"?"ArrowLeft":"ArrowRight");
            else if (mode==="escape") await page.keyboard.press("Escape");
            else await page.evaluate(()=>fixture.interrupt());
            if (touch) await touch.lift();
            else await page.evaluate(()=>fixture.finish());
            const {out,retry}=await page.evaluate(()=>({out:fixture.read(),retry:fixture.retry()}));
            row.cases[mode]=out;
            assert.deepEqual(retry,["2024-02-29","2024-01-31",[]],JSON.stringify({mode,row,retry}));
            if (!baseline) {
              const first="2024-01-31", other="2024-01-08", chosen="2024-01-18";
              const cursor=["swipe","same","other"].includes(mode)?"2024-02-29":
                ["update","reveal","tapReplace"].includes(mode)?other:mode==="key"?"2024-01-30":mode==="tap"?chosen:first;
              const value=["update","tapReplace"].includes(mode)?other:mode==="tap"?(multiple?chosen+","+first:chosen):first;
              const focus=["focus","tapFocus"].includes(mode)?"INPUT":cursor;
              assert.deepEqual(out,[cursor,value,focus,mode==="tap"?[value]:[]],JSON.stringify({mode,row}));
            }
          }
          if (touch) row.scroll=await nativePan(page,touch,dir,multiple);
          else row.panel=await panel(page,dir,multiple);
          rows.push(row);
        }
      }
    }
    if (engine===chromium) await withTouch(page,run);
    await run();
    assert.deepEqual(errors,[]);
  } finally { await browser.close() }
}
console.log("[\n"+rows.map(row=>"  "+JSON.stringify(row)).join(",\n")+"\n]");
