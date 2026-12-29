// Replay pinned bars inside a nested scroller. Compare two SwiftUI windows
// at the recorded scale, followed by a separate scaled compositor check.
import assert from "node:assert/strict";
import {readFile} from "node:fs/promises";
import {join, resolve} from "node:path";
import {fileURLToPath} from "node:url";
import {build} from "esbuild";
import sharp from "sharp";
import {chromium, firefox, webkit} from "playwright";
import {tabKey} from "./tab-key.mjs";

const baseline = process.argv.includes("--baseline");
const [packageDir,referenceDir] = process.argv.slice(2).filter(s=>s!=="--baseline");
const dir = name=>fileURLToPath(new URL("../../"+name,import.meta.url));
const modules = packageDir ? resolve(packageDir) : dir("ports/web");
const archive = referenceDir ? resolve(referenceDir) : dir("evidence/verification/safe-area/swiftui");
const {outputFiles} = await build({stdin:{contents:`
  export {mountLazyCollection} from "./collections.mjs";
  export {scrollEdgeLayer} from "./surface.mjs";`, resolveDir:modules},
  bundle:true,write:false,format:"esm"});
const bundle="data:text/javascript;base64,"+Buffer.from(outputFiles[0].contents).toString("base64");
const raw=img=>sharp(img).removeAlpha().raw().toBuffer({resolveWithObject:true});
const keys=["vStart","hEnd","vEnd","hStart"];

async function mount(page,dir) {
  await page.setContent(`<!DOCTYPE html><html dir="${dir}"><body>
    <aside><div class="scene"></div><div style="height:480px"></div></aside>
  </body></html>`);
  await page.addStyleTag({path:join(modules,"layout.css")});
  await page.addStyleTag({content:`
    :root {color-scheme: light dark}
    body {margin:0}
    aside {width:424px;height:320px;overflow:auto;padding-top:32px;box-sizing:border-box}
    aside,main {scrollbar-width:none}
    .scene {position:relative;width:424px;height:320px;background:#404040;display:flex;gap:8px}
    section {position:relative;flex:none}
    main {width:100%;height:100%}
    button {position:absolute;border:0;margin:0;padding:0;appearance:none;
      font:12px system-ui;color:white;background:#6b6b6b;touch-action:manipulation}
    button:focus-visible {outline:2px solid white;outline-offset:-4px}`});
  await page.evaluate(async path=>{
    const {mountLazyCollection,scrollEdgeLayer}=await import(path);
    const outer=document.querySelector("aside"), scene=outer.firstChild;
    outer.scrollTop=32;
    const hits=[];
    const items=Array.from({length:24},(_,i)=>({id:String(i)}));
    const strips=["v","h"].map(prefix=>{
      const h=prefix==="h";
      const host=scene.appendChild(document.createElement("section"));
      host.style.cssText=h?"width:320px;height:96px":"width:96px;height:320px";
      const root=host.appendChild(document.createElement("main"));
      root.tabIndex=-1;
      root.ariaLabel=h?"Columns":"Rows";
      const dimension=h?"width":"height";
      function bar(key) {
        const button=host.appendChild(document.createElement("button"));
        button.textContent=key;
        button.ariaLabel=prefix+key;
        button.style.cssText=h?"height:100%;top:0":"width:100%;inset-inline-start:0";
        button.style[(h?"insetInline":"insetBlock")+key]="0px";
        button.style[dimension]="44px";
        button.onclick=()=>hits.push(prefix+key);
        return button;
      }
      const startBar=bar("Start"), endBar=bar("End");
      const reader=mountLazyCollection(root,{items,axis:h?"horizontal":"vertical",
        cellWidth:h?48:96, cellHeight:h?96:48,gap:0,startBar,endBar,create(_,i){
          const cell=document.createElement("div");
          cell.style.background="rgb("+(24+9*i)+",120,"+(220-8*i)+")";
          cell.onclick=()=>hits.push(prefix+i);
          return cell;
        }});
      return {reader,root,startBar,endBar,prefix,dimension,h};
    });
    window.go=async ({step,frames})=>{
      for (const {reader,startBar,endBar,prefix,dimension,h} of strips) {
        startBar.style[dimension]=frames[prefix+"Start"][h?2:3]+"px";
        endBar.style[dimension]=frames[prefix+"End"][h?2:3]+"px";
        if (step==="middle"||step==="center") reader.scrollTo("8","center");
        if (step==="end"||step==="last") reader.scrollTo("23","end");
        if (step==="restored") reader.scrollTo("0","start");
      }
      await new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(resolve)));
      const boxes={};
      for (const {reader,root,startBar,endBar,prefix} of strips) {
        for (const [name,node] of [["Start",startBar],["End",endBar],["pane",root],
          ...[0,8,23].map(i=>[String(i),reader.get(String(i))])]) {
          if (!node) continue;
          const r=node.getBoundingClientRect();
          boxes[prefix+name]=[r.x,r.y,r.width,r.height];
        }
      }
      return {boxes,scroll:outer.scrollTop};
    };
    window.flush=()=>hits.splice(0);
    window.study={strips,outer,scrollEdgeLayer};
  },bundle);
}

function compare(native,web,frames){
  assert.equal(web.info.width,native.info.width);
  assert.equal(web.info.height,native.info.height);
  // Compare the artwork and outer bar paint. Exclude the label glyphs,
  // focus ring, and a 1 pt AppKit separator along the inward bar edge.
  const bars=keys.map(key=>frames[key]);
  let compared=0, different=0, worst=0;
  for (let y=0; y<320; y+=.5) for (let x=0; x<424; x+=.5) {
    if (bars.some(([a,b,w,h])=>x>=a-1 && x<a+w+1 && y>=b-1 && y<b+h+1 &&
        (x<a+5 || x>=a+w-5 || y<b+5 || y>=b+h-5 ||
        (Math.abs(x-a-w/2)<=20 && Math.abs(y-b-h/2)<=12)))) continue;
    const i=(y*2*848+x*2)*3;
    let delta=0;
    for (let channel=0;channel<3;channel++) delta=Math.max(delta,Math.abs(native.data[i+channel]-web.data[i+channel]));
    worst=Math.max(worst,delta);
    if (delta>1) different++;
    ++compared;
  }
  return {compared, different, worst};
}

async function keyboard(page) {
  const tab=await tabKey(page);
  await page.locator("main").first().focus();
  for (const name of ["vStart","vEnd","hStart","hEnd"]) {
    await page.keyboard.press(tab);
    const button=page.getByRole("button",{name,exact:true});
    assert(await button.evaluate(el=>document.activeElement===el),name+" keyboard focus");
    await page.keyboard.press("Enter");
  }
  const order=await page.evaluate(()=>flush());
  assert.deepEqual(order,["vStart","vEnd","hStart","hEnd"]);
  return order;
}

// A transformed canvas changes the displayed gradient length. Scroll
// offsets remain local. Measure coverage across the same logical scanline.
async function edges(page,rtl) {
  const trials=await page.evaluate(rtl=>{
    const {strips,scrollEdgeLayer}=study;
    const results=[];
    for (const {root,startBar,endBar,h} of strips) {
      const parent=root.parentElement;
      const art=parent.appendChild(document.createElement("canvas"));
      art.width=root.clientWidth; art.height=root.clientHeight;
      art.style.cssText="position:absolute;inset:0;width:100%;height:100%";
      const paint=art.getContext("2d",{willReadFrequently:true});
      const coordinate=h?"scrollLeft":"scrollTop";
      const limit=h?root.scrollWidth-root.clientWidth:root.scrollHeight-root.clientHeight;
      const length=h?art.width:art.height;
      for (const edge of ["start","end"]) {
        const settings={style:"soft"};
        const end=edge==="end";
        const effect=scrollEdgeLayer(end?endBar:startBar, root,
          {axis:h?"horizontal":"vertical",edge,profile:()=>settings});
        const sample=(depth,scale,options={})=>{
          parent.style.transform="scale("+scale+")";
          root[coordinate]=(h&&rtl?-1:1)*(end?limit-depth:depth);
          paint.clearRect(0,0,art.width,art.height);
          effect.backdrop(art,{dark:rtl,live:true,reduced:false,...options});
          const line=h?paint.getImageData(0,4,length,1).data:paint.getImageData(4,0,1,length).data;
          const alpha=Array.from({length},(_,i)=>line[i*4+3]);
          if (end!==(h&&rtl)) alpha.reverse();
          return alpha;
        };
        for(const depth of [0,11,22,33,44,33,22,11,0]) {
          const a=sample(depth,1), b=sample(depth,2), c=sample(depth,.5);
          const delta=values=>Math.max(...values.map((v,i)=>Math.abs(v-a[i])));
          const worst=Math.max(delta(b),delta(c));
          if (Math.abs(a[0]-depth/44*.82*255)>5 || a.slice(44).some(Boolean)) throw Error("Wrong fade or direction");
          results.push({axis:h?"horizontal":"vertical",edge,depth,worst});
        }
        if(sample(44,1,{reduced:true}).some(Boolean)) throw Error("Reduced transparency painted");
        settings.style="hard";
        if(sample(44,1).some(Boolean)||!effect.enabled()) throw Error("Missing hard edge");
        settings.style="hidden";
        if(sample(44,1).some(Boolean)||effect.enabled()) throw Error("Edge remained visible");
      }
      parent.style.transform="";
      art.remove();
    }
    return results;
  },rtl);
  const wrong=trials.filter(t=>t.worst>1);
  if (!baseline) assert.deepEqual(wrong,[]);
  return {samples:trials.length,failures:wrong.length,maxAlphaError:Math.max(...trials.map(t=>t.worst))};
}

async function reverse(page,rtl){
  const result=await page.evaluate(rtl=>{
    const {strips,outer}=study;
    let checks=0, worst=0;
    for(const {reader,root,startBar,endBar,h,dimension} of strips){
      reader.scrollTo("8","center");
      const position=()=>{
        const cell=reader.get("8").getBoundingClientRect();
        const frame=root.getBoundingClientRect();
        return h?cell.left-frame.left:cell.top-frame.top;
      };
      const initial=position();
      for(const dx of [4,8,12,16,20,24,28,32,28,24,20,16,12,8,4,0]) {
        outer.scrollTop=32+dx/2;
        startBar.style[dimension]=(44+dx)+"px";
        endBar.style[dimension]=(44+dx/2)+"px";
        reader.refresh();
        if (outer.scrollTop!==32+dx/2) throw Error("Moved the outer viewport");
        const delta=Math.abs(position()-initial-(h&&rtl?dx/2:dx));
        worst=Math.max(worst,delta);
        checks++;
      }
    }
    return {checks,worst,scroll:outer.scrollTop};
  },rtl);
  if (!baseline) assert.equal(result.worst,0);
  assert.equal(result.scroll,32);
  return result;
}

async function replay(browser,dir) {
  const rtl=dir==="rtl";
  const page=await browser.newPage({viewport:{width:424,height:320},hasTouch:true,deviceScaleFactor:2,
    colorScheme:rtl?"dark":"light",reducedMotion:rtl?"reduce":"no-preference"});
  const errors=[];
  page.on("pageerror",e=>errors.push(e.message));
  await mount(page,dir);
  const reference=JSON.parse(await readFile(join(archive,dir+".json")));
  const states=[];
  for(const {step,frames,hits} of reference.states){
    const {boxes,scroll}=await page.evaluate(s=>go(s),{step,frames});
    assert.equal(scroll,32);
    const edge=["bare","soft","hard","return"].includes(step);
    const result={step};
    if(!edge){
      const expected=await raw(join(archive,dir+"-"+step+".png"));
      const photo=await raw(await page.screenshot());
      Object.assign(result,compare(expected,photo,frames));
      if (!baseline) assert.equal(result.different,0,dir+JSON.stringify(result));
    }
    for(const key of keys){
      assert.deepEqual(boxes[key],frames[key],key);
      const button=page.getByRole("button",{name:key,exact:true});
      if (rtl) await button.tap();
      else await button.click();
    }
    const activated=await page.evaluate(()=>flush());
    assert.deepEqual(activated,hits);
    assert.deepEqual(hits,keys);
    const index=["first","wide","normal","restored"].includes(step) ? "0" :
      ["end","collapsed","last","grow"].includes(step) ? "23" : "8";
    result.worstFrame=0;
    for(const key of ["v","h"]){
      const name=key+index;
      assert.deepEqual(boxes[key+"pane"],frames[key+"pane"]);
      assert(boxes[name],name+" absent in "+step);
      result.worstFrame=Math.max(result.worstFrame,...frames[name].map((value,i)=>Math.abs(value-boxes[name][i])));
    }
    if(!baseline) assert.equal(result.worstFrame,0,dir+" "+step+" "+JSON.stringify(boxes));
    states.push(result);
  }
  const order=await keyboard(page);
  const reversal=await reverse(page,rtl), fade=await edges(page,rtl);
  assert.deepEqual(errors,[]);
  await page.close();
  return {dir,states,order,reversal,fade};
}

// Record the actual effect of each requested SwiftUI style rather than
// assuming the hidden sample is an untinted reference on this OS.
async function nativeEdges(dir) {
  const lines={};
  for (const step of ["bare","soft","hard","return"]) {
    const {data,info}=await raw(join(archive,dir+"-"+step+".png"));
    assert.equal(info.width,848);
    assert.equal(info.height,640);
    function column(x,y) {
      const p=3*(y*848+(dir==="rtl"?847-x:x));
      return Array.from(data.subarray(p,p+3));
    }
    const scan=vertical=>Array.from({length:640},(_,i)=>
      vertical?column(12,i):column(i+208,12));
    lines[step]={vertical:scan(true),horizontal:scan(false)};
  }
  const measurements={};
  for (const axis of ["vertical","horizontal"]) {
    measurements[axis]={};
    for (const step of ["bare","hard","return"]) {
      const delta=lines[step][axis].map((rgb,i)=>Math.max(...rgb.map(
        (v,c)=>Math.abs(v-lines.soft[axis][i][c]))));
      measurements[axis][step]={changedPixels:delta.filter(Boolean).length,
        maxChannelError:Math.max(...delta)};
    }
  }
  return measurements;
}

const output={swiftui:{ltr:await nativeEdges("ltr"),rtl:await nativeEdges("rtl")}};
for (const engine of [chromium,webkit,firefox]) {
  const browser=await engine.launch();
  try {
    const ltr=await replay(browser,"ltr"),rtl=await replay(browser,"rtl");
    output[engine.name()]={version:browser.version(),ltr,rtl};
  } finally { await browser.close(); }
}
console.log(JSON.stringify(output,null,2));
