// Compare native SwiftUI displacement and selection with a source or extracted Web module.
import assert from "node:assert/strict";
import {readFile} from "node:fs/promises";
import {join,resolve} from "node:path";
import {fileURLToPath} from "node:url";
import {build} from "esbuild";
import sharp from "sharp";
import {chromium,webkit,firefox} from "playwright";
import {tabKey} from "./tab-key.mjs";

const baseline = process.argv.includes("--baseline");
const repo=fileURLToPath(new URL("../../",import.meta.url));
const [moduleDir,nativeDir]=process.argv.slice(2).filter(arg=>!arg.startsWith("--"));
const dir=resolve(moduleDir??join(repo,"ports/web"));
const native=resolve(nativeDir??join(repo,"evidence/verification/disclosure/swiftui"));
const text=file=>readFile(join(native,file),"utf8");
const read=async file=>JSON.parse(await text(file));
const css=await readFile(join(dir,"layout.css"),"utf8");
const {outputFiles}=await build({entryPoints:[join(dir,"collections.mjs")],bundle:true,
    write:false,format:"iife",globalName:"gl",loader:{".wgsl":"text"}});
const steps=(await readFile(join(repo,"reference/interaction/sidebar-deep.steps"),"utf8")).trim().split("\n");
const access=await read("access.json");
assert.deepEqual(access.map(s=>s.find(r=>r.name==="Folders" && r.role==="AXDisclosureTriangle").value),[false,true,false]);
assert.deepEqual(access.map(s=>s.some(r=>r.name==="Folder contents")),[false,true,false]);

async function reference(theme) {
  const trace=await read(theme+".json");
  assert.deepEqual(trace.changes.map(c=>c[1]),[1,0,1,0,1,0]);
  assert(trace.samples.length>35 && trace.scale===2);
  const conditions=await read(theme+"/conditions.json");
  assert(conditions.keyWindow && conditions.scale===2);
  const frames={};
  for(const line of (await text(theme+"/state.txt")).trim().split("\n")){
    const [name,id]=line.split(" ");
    const {data,info}=await sharp(join(native,theme,name+".png")).removeAlpha().raw().toBuffer({resolveWithObject:true});
    assert.equal(info.width,1040);
    // Extract the selected row at a column that avoids labels and badges.
    const ys=[];
    for(let y=0;y<384;y++){
      const p=(y*1040+340)*3;
      if(data[p]<45 && data[p+1]>50 && data[p+2]>165) ys.push(y);
    }
    assert.equal(ys.length,64,name);
    const y=(ys[0]+ys.at(-1)+1)/4;
    const xs=[];
    for(let x=0;x<248;x++) {
      const p=(Math.round(2*y)*1040+x)*3;
      if (data[p]>195 && data[p+1]<90) xs.push(x);
    }
    assert(xs.length>=22,name);
    frames[name]={id,x:(xs[0]+xs.at(-1)+1)/4,y};
  }
  return {trace,frames};
}
async function setup(page,markup){
  await page.setContent('<style>body{margin:0;font:13px system-ui}html{color-scheme:light dark}</style>'+markup);
  await page.addStyleTag({content:css});
  await page.addScriptTag({content:outputFiles[0].text});
}
function replay({trace,baseline}){
  // The former fallback was a plain details element with no return animation.
  let now=0,id=0,peak=0;
  const queue=new Map();
  Object.defineProperty(performance,"now",{value:()=>now,configurable:true});
  const request=window.requestAnimationFrame,cancel=window.cancelAnimationFrame;
  window.requestAnimationFrame=callback=>{queue.set(++id,callback); peak=Math.max(queue.size,peak); return id};
  window.cancelAnimationFrame=id=>queue.delete(id);
  const details=document.querySelector("details");
  const trigger=document.querySelector("button"),panel=document.querySelector("article");
  const api=!baseline && gl.mountDisclosure(trigger,panel);
  let step=2;
  const errors=[],instant=[];
  function tick(time) {
    now=time;
    const frames=[...queue.values()];
    queue.clear();
    for(const cb of frames) cb(now);
  }
  const position=()=>document.querySelector("footer").getBoundingClientRect().top;
  const start=position();
  const stages=[];
  for(const [time,y] of trace.samples) {
    if(time<trace.changes[2][0]) continue;
    while(step<trace.changes.length && trace.changes[step][0]<=time) {
      const [change,open]=trace.changes[step++];
      now=change;
      if(baseline) details.open=!!open;
      else api.setExpanded(!!open);
      stages.push(position());
    }
    tick(time);
    const current=position();
    errors.push(Math.abs(current-y));
    instant.push(current);
  }
  tick(now+1600);
  const result={start,samples:errors.length,mean:+(errors.reduce((a,b)=>a+b,0)/errors.length).toFixed(3),
    peak:+Math.max(...errors).toFixed(3),frames:peak,rest:position(),idle:queue.size,stages,
    height:Math.max(...instant)-start};
  if(api) api.destroy();
  delete performance.now;
  window.requestAnimationFrame=request;
  window.cancelAnimationFrame=cancel;
  return result;
}
async function panel(page,trace,reduced){
  const box='<div style="width:180px;height:96px;background:#25bf59;margin:auto"></div>';
  const markup=baseline ? '<details><summary style="height:40px">Folders</summary>'+box+'</details>'
   : '<button>Folders</button><article hidden>'+box+'</article>';
  await setup(page,'<section style="padding:20px;width:264px">'+markup+
    '<footer style="background:#e53333;height:12px;width:180px"></footer></section>');
  const result=await page.evaluate(replay,{trace,baseline});
  assert.equal(result.start,60);
  assert.equal(result.rest,60);
  assert.equal(result.idle,0);
  assert.equal(result.height,96);
  if(!baseline) {
    assert.equal(result.frames,reduced?0:1);
    if(reduced) assert.deepEqual(result.stages,[156,60,156,60]);
    else assert(result.mean<3 && result.peak<15,JSON.stringify(result));
  }
  return result;
}

async function outline(page,frames) {
  await setup(page,'<div id="outer" style="height:220px;width:290px;overflow:auto"><div style="padding:24px 10px 400px">'+
    '<main style="height:192px;width:248px;scrollbar-width:none" aria-label="Folders"></main></div></div>');
  await page.evaluate(()=>{
    let nested={id:"7",name:"Leaf"};
    for(let i=6;i>0;i--) nested={id:String(i),name:"Level "+i,children:[nested]};
    const root=document.querySelector("main");
    window.sections=[{id:"folders",name:"Library",items:[nested,{id:"8",name:"Notes"}]}];
    window.api=gl.mountTree(root,{sections,selection:"1"});
    for(const title of root.querySelectorAll(".gl-name")){
      title.style.display="flex";
      const marker=document.createElement("span");
      marker.style.cssText="flex:none;width:12px;height:12px;background:tomato";
      title.prepend(marker);
    }
    document.querySelector("#outer").scrollTop=14;
  });
  const root=page.getByRole("tree",{name:"Folders"});
  let dx=0, dy=0;
  for(const line of steps){
    const [name,key,y]=line.split(":");
    if(y) await root.click({position:{x:+key,y:+y}});
    else await page.keyboard.press("Arrow"+key[0].toUpperCase()+key.slice(1));
    const state=await root.evaluate(root=>{
      const item=document.activeElement;
      const box=item.querySelector(".gl-name span").getBoundingClientRect();
      const area=root.getBoundingClientRect();
      return {x:box.x-area.x+6,y:item.getBoundingClientRect().top-area.top+item.offsetHeight/2,
        id:item.dataset.key,level:item.ariaLevel,outer:document.querySelector("#outer").scrollTop,
        stops:root.querySelectorAll('[tabindex="0"]').length,
        selection:api.value.selection,selected:item.ariaSelected};
    });
    const ref=frames[name];
    assert.equal(state.outer,14,name);
    assert.equal(state.stops,1);
    assert.equal(state.id,ref.id,name);
    assert.equal(state.selection,ref.id,name);
    assert.equal(state.selected,"true");
    assert.equal(state.level,state.id==="8"?"1":state.id);
    dx=Math.max(dx,Math.abs(state.x-ref.x));
    dy=Math.max(dy,Math.abs(state.y-ref.y));
  }
  if(!baseline) assert(dx<=.5 && dy<=.5,JSON.stringify({dx,dy}));
  const overflow=await root.evaluate(tree=>{
    tree.style.cssText="height:192px;width:162px;font-size:26px";
    let node=sections[0].items[0];
    while(node.children) node=node.children[0];
    node.name="Wiederherstellungsordner";
    node.badge=99999;
    api.update(sections,{selection:"7",expanded:["1","2","3","4","5","6"]});
    return [tree.scrollWidth-tree.clientWidth,document.activeElement.dataset.key];
  });
  assert.equal(overflow[1],"7");
  if(!baseline) assert.equal(overflow[0],0);
  await page.evaluate(()=>api.destroy());
  return {steps:steps.length,dx,dy,overflow:overflow[0]};
}
async function interactive(page,theme) {
  await page.emulateMedia({reducedMotion:"no-preference"});
  await setup(page,'<form style="width:264px;padding:20px"><button>Folders</button>'+
    '<article hidden><div style="margin:auto;width:180px;height:96px;background:#26bf59"></div></article>'+
    '<footer style="width:180px;height:12px;background:#e63333"></footer></form>');
  await page.evaluate(()=>{
    const [button,content]=document.querySelectorAll("button,article");
    window.content=content;
    window.events=[];
    window.api=gl.mountDisclosure(button,content,{onChange:value=>events.push(value)});
  });
  const button=page.getByRole("button",{name:"Folders"});
  const key=await tabKey(page);
  async function compare(name,open){
    assert.equal(await button.getAttribute("aria-expanded"),String(open));
    assert.equal(await page.locator("article").isVisible(),open);
    const expected=join(native,theme+"-"+name+".png");
    const actual=await page.screenshot({clip:{x:0,y:0,width:304,height:224}});
    const coordinates=async image=>{
      const {data,info}=await sharp(image).removeAlpha().raw().toBuffer({resolveWithObject:true});
      const result=[[],[]];
      for(let y=0;y<info.height;y++) for(let x=0;x<info.width;x++){
        const i=(y*info.width+x)*3;
        if(data[i]>190 && data[i+1]<95) result[0].push(i);
        if(data[i]<110 && data[i+1]>150 && data[i+2]<160) result[1].push(i);
      }
      return result.map(p=>[p.length,p.at(0),p.at(-1)]);
    };
    assert.deepEqual(await coordinates(actual),await coordinates(expected));
  }
  await compare("closed",false);
  await page.mouse.move(26,40);
  await page.mouse.down();
  await page.mouse.move(300,195);
  await page.mouse.up();
  assert.equal(await button.getAttribute("aria-expanded"),"false");
  await page.mouse.click(26,40);
  await page.waitForFunction(()=>!content.hasAttribute("data-gl-revealing"));
  await compare("opened",true);
  await button.press("Space");
  await page.waitForFunction(()=>content.hidden);
  // The native capture used a pointer. Verify keyboard focus before removing its ring for the pixel comparison.
  assert(await button.evaluate(el=>el===document.activeElement));
  await button.blur();
  await compare("returned",false);
  await page.evaluate(()=>{
    content.innerHTML='<input aria-label="Name" value="Draft"><button>More</button><div hidden>Extra</div>';
    const next=content.querySelector("button");
    window.nested=gl.mountDisclosure(next,next.nextElementSibling,{animated:false});
  });
  await button.press("Enter");
  await page.keyboard.press(key);
  const input=page.getByRole("textbox",{name:"Name"});
  assert(await input.evaluate(node=>node===document.activeElement));
  await input.fill("Keep me");
  assert.equal(await page.evaluate(()=>content.hasAttribute("data-gl-revealing")),false);
  const more=page.getByRole("button",{name:"More"});
  await more.click();
  assert.equal(await more.getAttribute("aria-expanded"),"true");
  await input.focus();
  const closed=await page.evaluate(()=>{
    const button=document.querySelector("button");
    const unique=button.getAttribute("aria-controls")===content.id &&
      content.querySelector("button").getAttribute("aria-controls")!==content.id;
    api.setExpanded(false);
    return [button===document.activeElement,content.inert,unique];
  });
  assert.deepEqual(closed,[true,true,true]);
  assert(await page.evaluate(()=>{content.querySelector("input").focus();return document.activeElement===document.querySelector("button")}));
  await page.emulateMedia({reducedMotion:"reduce"});
  await page.waitForFunction(()=>content.hidden);
  assert.equal(await input.count(),0);
  // Holding Return must open the panel once, even without an animation.
  await button.focus();
  for (let i=0;i<4;i++) await page.keyboard.down("Enter");
  await page.keyboard.up("Enter");
  assert.equal(await input.inputValue(),"Keep me");
  assert.equal(await more.getAttribute("aria-expanded"),"true");
  assert.equal(await page.evaluate(()=>content.hasAttribute("data-gl-revealing")),false);
  assert.deepEqual(await page.evaluate(()=>events),[true,false,true,true]);
  const restored=await page.evaluate(()=>{
    const button=document.querySelector("button");
    button.setAttribute("aria-disabled","true");
    button.click();
    button.removeAttribute("aria-disabled");
    const active=api.expanded;
    nested.destroy();
    api.destroy();
    api.destroy();
    api.setExpanded(true);
    return [active,content.hidden,content.id,button.getAttribute("aria-expanded"),button.getAttribute("type"),events.length];
  });
  assert.deepEqual(restored,[true,true,"",null,null,4]);
  return {frames:3,changes:4,draft:true,restored:true};
}

async function touch(browser,theme) {
  const page=await browser.newPage({hasTouch:true,viewport:{width:390,height:844},
    deviceScaleFactor:2,reducedMotion:"reduce",colorScheme:theme});
  try {
    await setup(page,'<section dir="rtl" style="width:208px;font-size:26px">'+
      '<button>المجلدات</button><article hidden>Nested</article><main aria-label="Folders"></main></section>');
    const coarse=await page.evaluate(()=>{
      gl.mountDisclosure(document.querySelector("button"),document.querySelector("article"));
      window.api=gl.mountTree(document.querySelector("main"),{selection:"one", sections:[{id:"library", name:"المكتبة",
        items:[{id:"one",name:"المجلد",children:[{id:"two",name:"الدليل"}]}]}]});
      return matchMedia("(any-pointer: coarse)").matches;
    });
    const button=page.getByRole("button");
    await button.tap();
    assert.equal(await button.getAttribute("aria-expanded"),"true");
    const branch=page.getByRole("treeitem",{name:"المجلد"});
    const arrow=branch.locator(".gl-disclosure");
    await arrow.tap();
    assert.equal(await branch.getAttribute("aria-expanded"),"true");
    const child=page.getByRole("treeitem",{name:"الدليل"});
    await child.tap();
    assert.equal(await child.getAttribute("aria-selected"),"true");
    await arrow.tap();
    assert.equal(await child.count(),0);
    assert.equal(await page.evaluate(()=>api.value.selection),"two");
    assert.equal(await branch.evaluate(el=>el===document.activeElement),true);
    await page.keyboard.press("ArrowLeft");
    assert.equal(await child.evaluate(el=>el===document.activeElement),true);
    await page.keyboard.press("ArrowRight");
    assert.equal(await branch.evaluate(el=>el===document.activeElement),true);
    const sizes=await Promise.all([button,arrow,child].map(async el=>{
      const rect=await el.boundingBox();
      return [rect.width,rect.height];
    }));
    if(coarse) assert(sizes.flat().every(size=>size>=44),JSON.stringify(sizes));
    return {coarse,taps:4,restored:true,minimum:Math.min(...sizes.flat())};
  } finally { await page.close(); }
}

const reports=[];
const refs={light:await reference("light"),dark:await reference("dark")};
for(const engine of [chromium,webkit,firefox]){
  const browser=await engine.launch();
  try{
    for(const theme of ["light","dark"]){
      const page=await browser.newPage({deviceScaleFactor:2,colorScheme:theme});
      const errors=[];
      page.on("pageerror",error=>errors.push(error.message));
      const {trace,frames}=refs[theme];
      const tree=await outline(page,frames);
      const normal=await panel(page,trace,false);
      await page.emulateMedia({reducedMotion:"reduce"});
      const reduced=await panel(page,trace,true);
      const input=baseline?undefined:await interactive(page,theme);
      const mobile=baseline?undefined:await touch(browser,theme);
      assert.deepEqual(errors,[]);
      reports.push({engine:engine.name(),version:browser.version(),theme,tree,normal,reduced,input,mobile});
      await page.close();
    }
  } finally { await browser.close(); }
}
console.log(JSON.stringify(reports,null,2));
