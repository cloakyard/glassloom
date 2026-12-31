// Exercise real DOM bounds with a virtual keyboard rectangle. No GPU or OS keyboard needed.
import assert from "node:assert/strict";
import {readFile} from "node:fs/promises";
import {join,resolve} from "node:path";
import {fileURLToPath} from "node:url";
import {build} from "esbuild";
import {chromium,webkit,firefox} from "playwright";

const root=resolve(process.argv[2] ?? fileURLToPath(new URL("../../ports/web/",import.meta.url)));
const baseline=process.argv.includes("--baseline");
const {outputFiles}=await build({stdin:{resolveDir:root,contents:`
  export {mountTabDock} from "./navigation.mjs";
  export {mountTabSearch} from "./tab-search.mjs";
  export {mountIconRail} from "./icon-rail.mjs";
  export {mountSearch} from "./search.mjs";`},
  bundle:true,write:false,format:"iife",globalName:"controls",loader:{".wgsl":"text"}});
const css=await Promise.all(["layout","editor"].map(file=>readFile(join(root,file+".css"),"utf8")));

async function exercise(page,{x,y,dir,zoom}) {
  const sizing=zoom ? `zoom:${y}` : `transform:scale(${x},${y})`;
  await page.setContent(`<style>${css.join("\n")}
    body {margin:0;height:150vh}
    footer,aside {left:0;${sizing}}
    #pane {position:fixed;inset:0;overflow:auto}
    #pane::before {content:"";display:block;height:130%}
    footer {position:absolute;bottom:18px;transform-origin:bottom left;width:402px}
    aside {position:fixed;top:20px;transform-origin:top left}
    #rail {position:absolute;top:0;left:300px;height:220px}
    #matches {width:200px;height:94px;border:3px solid;overflow:auto}
    #matches div {height:44px}
    #panel {position:fixed;top:0;left:0;width:240px;height:400px;overflow:auto;transform-origin:0 0;
      ${sizing}}
    #panel div {height:500px}
    #panel input {display:block;margin-top:286px;height:36px}
  </style>
  <aside dir="${dir}"><input id="query" role="combobox" value="L">
    <div id="matches" role="listbox" aria-label="Results"></div>
    <div id="rail"></div>
  </aside>
  <section id="panel" hidden><input role="combobox" value="Lake"><div id="places" role="listbox"></div><div></div></section>
  <section id="map"></section><section id="trips"></section>
  <div id="pane"><footer dir="${dir}"><main>
    <div data-gl-tab-rail><nav class="gl-destinations"><div data-gl-section="places" role="tablist">
      <button role="tab" id="one" aria-controls="map">Map</button>
      <button role="tab" id="two" aria-controls="trips">Trips</button>
    </div></nav></div>
    <div data-gl-search-field><button type="button"><span>Find</span></button>
      <input id="term" type="search" value="Lake Cove" inert></div>
    <button type="button" data-gl-search-back inert><span>Back</span></button>
    <button type="button" data-gl-search-close inert><span>Close</span></button>
  </main></footer></div>`);
  await page.addScriptTag({content:outputFiles[0].text});
  return page.evaluate(async ({x,y,zoom})=>{
    const get=s=>document.querySelector(s);
    const frame=()=>new Promise(requestAnimationFrame);
    const original=Object.getOwnPropertyDescriptor(navigator,"virtualKeyboard");
    const keys=new EventTarget();
    Object.defineProperty(navigator,"virtualKeyboard",{configurable:true,value:keys});
    const api=window.controls;
    const query=get("#query"), list=get("#matches");
    const search=api.mountSearch(get("aside"),{matches:()=>Array.from({length:8},(_,i)=>({id:i,name:"Lake "+i}))});
    query.focus({preventScroll:true});
    const outside=(container,item)=>{
      const box=container.getBoundingClientRect(), row=item.getBoundingClientRect();
      return Math.max(0,box.top+container.clientTop*y-row.top,
        row.bottom-box.top-(container.clientTop+container.clientHeight)*y);
    };
    if(list.scrollHeight<=list.clientHeight) throw Error("Expected a scrolling listbox");
    let options=0;
    for(const direction of ["ArrowDown","ArrowUp"]) for(let n=0;n<8;n++) {
      query.dispatchEvent(new KeyboardEvent("keydown",{key:direction,cancelable:true,bubbles:true}));
      const row=list.querySelector("[aria-selected=true]");
      const i=direction==="ArrowDown"? n : 6-n;
      if((row??undefined)!==list.children[i] || document.activeElement!==query ||
         query.getAttribute("aria-activedescendant")!==(row?.id??null)) throw Error("Lost search cursor");
      if(row) options=Math.max(options,outside(list,row));
    }
    search.destroy();
    const rail=api.mountIconRail(get("#rail"),{items:Array.from({length:14},(_,i)=>({id:"k"+i,label:"Item "+i})),
      strings:{title:"Tools",browse:"All",search:"Find",close:"Close",count:String},
      icon:()=>document.createElement("span"),onChoose:()=>{}});
    const icons=get(".gl-icons");
    if(!icons.clientHeight || icons.scrollHeight<=icons.clientHeight) throw Error("Expected a scrolling rail");
    let tools=0;
    for(const i of [10,5,1,13]) {
      if(!rail.update("k"+i) || icons.children[i].getAttribute("aria-pressed")!=="true")
        throw Error("Wrong tool selection");
      tools=Math.max(tools,outside(icons,icons.children[i]));
    }
    rail.destroy();
    get("aside").hidden=true;
    const panel=get("#panel"), editor=panel.firstElementChild;
    panel.hidden=false;
    const nested=api.mountSearch(panel,{matches:()=>[]});
    editor.focus({preventScroll:true});
    editor.setSelectionRange(1,3);
    keys.boundingRect=new DOMRect(0,190,innerWidth,innerHeight-190);
    keys.dispatchEvent(new Event("geometrychange"));
    await frame();await frame();
    const clearance=+(190-editor.getBoundingClientRect().bottom).toFixed(3);
    if(editor.selectionStart!==1 || editor.selectionEnd!==3 || document.activeElement!==editor)
      throw Error("Lost editor selection");
    nested.destroy();
    panel.hidden=true;
    keys.boundingRect=new DOMRect();
    const host=get("main"), input=get("#term"), field=get("[data-gl-search-field]");
    const dock=api.mountTabDock(get("nav"),{adaptive:{container:host,breakpoints:{shortHeight:1}}});
    const changes=[];
    const bar=api.mountTabSearch(host,dock,{wideClose:zoom,onChange:state=>changes.push(state)});
    // Step the spring independently of the browser's notification schedule.
    const request=window.requestAnimationFrame,cancel=window.cancelAnimationFrame;
    const pending=new Map();
    let id=0, now=performance.now();
    window.requestAnimationFrame=fn=>{pending.set(++id,fn);return id};
    window.cancelAnimationFrame=id=>pending.delete(id);
    function step(dt) {
      now+=dt;
      const run=[...pending.values()];
      pending.clear();
      for(const fn of run) fn(now);
    }
    const gaps=[],floating=[],scrolled=[];
    bar.focus();
    step(1200);
    input.setSelectionRange(1,6);
    for(const [width,scale,top] of [[402,y,490],[820,y,420],[402,1,450],[402,y,490]]) {
      host.style.width=width+"px";
      if(zoom) host.parentElement.style.zoom=String(scale);
      else host.parentElement.style.transform="scale("+x+","+scale+")";
      if(Math.abs(host.getBoundingClientRect().width-width*(zoom?scale:x))>.1)
        throw Error("Expected a resized host at the requested scale");
      keys.boundingRect=new DOMRect(0,top,innerWidth,innerHeight-top);
      window.dispatchEvent(new Event("resize"));
      step(20);
      if(host.hasAttribute("data-gl-search-wide")!==(width===820)) throw Error("Missing dock resize");
      // Scroll a split pane while the keyboard stays up. Returning to the
      // top must never push the editing field back under the keyboard.
      const pane=get("#pane");
      for(const offset of [80,0]) {
        pane.scrollTop=offset;
        await new Promise(request);
        if(pane.scrollTop!==offset) throw Error("Expected a scrolling host");
        step(20);
        scrolled.push(+(top-field.getBoundingClientRect().bottom).toFixed(3));
        keys.dispatchEvent(new Event("geometrychange"));
      }
      for(let tick=0;tick<4;tick++) {
        keys.dispatchEvent(new Event("geometrychange"));
        gaps.push(+(top-field.getBoundingClientRect().bottom).toFixed(3));
      }
      if(document.activeElement!==input || input.selectionStart!==1 || input.selectionEnd!==6 ||
         input.value!=="Lake Cove" || bar.stage!=="editing") throw Error("Lost edit on resize");
      if(width===820) {
        // Keep the trailing field on screen even when a 2× zoomed pane
        // extends beyond it. A floating keyboard may cover only the rail.
        function move(box) {
          keys.boundingRect=box;
          for(let n=0;n<3;n++) keys.dispatchEvent(new Event("geometrychange"));
          return field.getBoundingClientRect();
        }
        const rest=move(new DOMRect());
        host.style.left=((innerWidth-rest.width)/2-rest.left)/(zoom?scale:x)+"px";
        floating.push(move(new DOMRect(20,700,96,120)).bottom-rest.bottom);
        const edge=(innerWidth-rest.width)/2-30*(zoom?scale:x);
        const closeX=document.querySelector("footer").dir==="rtl" ? innerWidth-edge : edge;
        floating.push(move(new DOMRect(closeX-8,700,16,120)).bottom-(zoom ? 692 : rest.bottom));
        floating.push(700-move(new DOMRect(465,700,120,120)).bottom-8);
        // At the top of a split pane there is room only below the keyboard.
        host.style.top=(60-rest.top)/scale+"px";
        floating.push(move(new DOMRect(465,0,120,180)).top-180-8);
        floating.push(move(new DOMRect(20,0,96,180)).top-60);
        host.style.left=host.style.top="";
      }
    }
    // WKWebView on 27.3 can pan the client by the keyboard height while
    // reporting the same offset on visualViewport. Scroll past one rail.
    const view=visualViewport, pane=get("#pane"), keyboard=keys.boundingRect;
    const pan=396, height=innerHeight-pan, panned=[];
    keys.boundingRect=new DOMRect();
    pane.style.bottom=pan+"px";
    for(const [key,value] of Object.entries({height,offsetTop:pan,pageTop:scrollY}))
      Object.defineProperty(view,key,{value,configurable:true});
    view.dispatchEvent(new Event("resize"));
    for(const offset of [80,0]) {
      pane.scrollTop=offset;
      await new Promise(request);
      step(20);
      if(pane.scrollTop!==offset || document.activeElement!==input ||
          input.selectionStart!==1 || input.selectionEnd!==6) throw Error("Lost panned editor");
      panned.push(+(height-field.getBoundingClientRect().bottom).toFixed(3));
    }
    for(const key of ["height","offsetTop","pageTop"]) delete view[key];
    pane.style.bottom="";
    keys.boundingRect=keyboard;
    view.dispatchEvent(new Event("resize"));
    // Interrupt a compact return, then press Escape while the simulated
    // keyboard is still present. Never commit a different tab or a new query.
    bar.close();
    step(60);
    if(!matchMedia("(prefers-reduced-motion: reduce)").matches && !(bar.editing>0 && bar.editing<1))
      throw Error("Failed to catch a moving field");
    bar.focus();
    step(1200);
    const reentry=+(keys.boundingRect.top-field.getBoundingClientRect().bottom).toFixed(3);
    if(document.activeElement!==input || input.value!=="Lake Cove" || input.selectionStart!==1 ||
       input.selectionEnd!==6) throw Error("Lost edit during return");
    input.dispatchEvent(new KeyboardEvent("keydown",{key:"Escape",cancelable:true,bubbles:true}));
    step(1200);
    if(bar.stage!=="tabs" || get("footer").getBoundingClientRect().bottom!==host.getBoundingClientRect().bottom ||
       get("#one").getAttribute("aria-selected")!=="true" || input.value!=="Lake Cove" ||
       document.activeElement!==field.querySelector("button") || changes.join()!=="editing,tabs,editing,tabs" ||
       scrollY!==0) throw Error("Escape failed to restore tabs");
    bar.destroy();dock.destroy();
    window.requestAnimationFrame=request;
    window.cancelAnimationFrame=cancel;
    if(original) Object.defineProperty(navigator,"virtualKeyboard",original);
    else delete navigator.virtualKeyboard;
    return {gaps,options,tools,clearance,reentry,floating,scrolled,panned};
  },{x,y,zoom});
}
const report={};
for(const engine of [chromium,webkit,firefox]) {
  const browser=await engine.launch();
  try {
    const rows=[];
    const sizes=[[1,1],[.8,.75],[1.125,1.375],[1.25,2],[1.25,1.25,true],[2,2,true]];
    const page=await browser.newPage({viewport:{width:1050,height:844},deviceScaleFactor:2});
    for(const reducedMotion of ["reduce","no-preference"]) {
      await page.emulateMedia({reducedMotion});
      for(const dir of ["ltr","rtl"]) for(const [x,y,zoom=false] of sizes) {
        const row={x,y,zoom,dir,reducedMotion,...await exercise(page,{x,y,dir,zoom})};
        if(!baseline) {
          assert.ok(row.floating.every(e=>Math.abs(e)<.1),JSON.stringify(row));
          assert.ok([...row.gaps,...row.scrolled,...row.panned,row.reentry].every(g=>Math.abs(g-8)<.1),JSON.stringify(row));
          // Fractional CSS zoom rounds scroll offsets and the integer
          // clientTop/clientHeight independently of visible rects. Report
          // the raw error and bound it separately from transformed hosts.
          if(zoom && !Number.isInteger(y)) {
            assert.ok(row.options<=1 && row.tools<=1,JSON.stringify(row));
            assert.ok(row.clearance>=5 && row.clearance<=8,JSON.stringify(row));
          } else {
            assert.ok(row.options<.1 && row.tools<.1,JSON.stringify(row));
            assert.ok(row.clearance>=5.95 && row.clearance<=8,JSON.stringify(row));
          }
        }
        rows.push(row);
      }
    }
    report[engine.name()]={version:browser.version(),rows};
  } finally {await browser.close()}
}
console.log(JSON.stringify(report));
