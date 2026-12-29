// Compare these compositor writes before the glass buttons refract the artwork.
import assert from "node:assert/strict";
import {mkdir,readFile,copyFile} from "node:fs/promises";
import {join,resolve} from "node:path";
import {fileURLToPath} from "node:url";
import sharp from "sharp";
import {build} from "esbuild";
import {chromium,webkit,firefox} from "playwright";
import {tabKey} from "./tab-key.mjs";

const dir = path=>fileURLToPath(new URL("../../"+path,import.meta.url));
const baseline=process.argv.includes("--baseline");
const [modulePath,reference]=process.argv.slice(2).filter(arg=>arg!=="--baseline");
const modules=modulePath ? resolve(modulePath) : dir("ports/web");
const archive=dir("evidence/verification/safe-area/edges/swiftui");
const channels=3, pitch=640*channels;
const indices=[0,1,2,3];

async function readNative(root,mode,pack) {
  const data=JSON.parse(await readFile(join(root,mode+".json"),"utf8"));
  assert(data.keyWindow && !data.reduceMotion && !data.reduceTransparency && !data.increaseContrast);
  assert.equal(data.scale,2);
  assert.equal(data.states.length,54);
  if (!pack) {
    const buffer=await sharp(join(root,mode+".png")).removeAlpha().raw().toBuffer();
    assert.equal(buffer.length,pitch*4*data.states.length);
    return {...data,buffer};
  }
  // Each line is a complete 320 pt cross section, 12 pt in from the
  // side and clear of the button and its shadow. Store losslessly.
  const rows=[];
  for (const [i,{name,frames}] of data.states.entries()) {
    const path=join(root,name+".png");
    const {data:rgb,info}=await sharp(path).removeAlpha().raw().toBuffer({resolveWithObject:true});
    assert.deepEqual([info.width,info.height,info.channels],[1408,640,3]);
    for (const k of indices) {
      const [x,y]=frames[k+"Pane"];
      const row=Buffer.alloc(pitch);
      for(let p=0;p<640;p++){
        const column=2*x+(k===3 ? p : 24), line=2*y+(k===3 ? 24 : p);
        const start=(line*info.width+column)*3;
        rgb.copy(row,p*3,start,start+3);
      }
      rows.push(row);
    }
    if (i===14 || i===41) await copyFile(path,join(pack,name+".png"));
  }
  await copyFile(join(root,mode+".json"),join(pack,mode+".json"));
  await sharp(Buffer.concat(rows),{raw:{width:640,height:rows.length,channels}})
    .png().toFile(join(pack,mode+".png"));
}

if(modulePath==="--pack") {
  const dest=resolve(process.argv[4]);
  await mkdir(dest,{recursive:true});
  for (const mode of ["ltr","rtl"]) await readNative(reference,mode,dest);
  process.exit(0);
}

const {outputFiles}=await build({entryPoints:[join(modules,"surface.mjs")],
  bundle:true,format:"esm",write:false});
const path="data:text/javascript;base64,"+Buffer.from(outputFiles[0].contents).toString("base64");

async function setup(page,dark) {
  await page.setContent('<!doctype html><html dir="'+(dark?"rtl":"ltr")+'"><body style="margin:0"></body></html>');
  await page.evaluate(async({path,dark})=>{
    const {scrollEdgeLayer}=await import(path);
    const art=document.body.appendChild(document.createElement("canvas"));
    art.style.cssText="position:absolute;inset:0;width:704px;height:320px";
    art.width=1408;art.height=640;
    const ctx=art.getContext("2d",{willReadFrequently:true});
    const rect=([x,y,w,h])=>"position:absolute;left:"+x+"px;top:"+y+"px;width:"+w+"px;height:"+h+"px";
    // This reference is the macOS profile, also when testing touch input.
    const settings={safeArea:true,presentation:"desktop"};
    const hits=[];
    const panes=[[44,44],[56,72],[72,56],[44,44]].map(([start,end],k)=>{
      const horizontal=k===3;
      const width=horizontal?320:128, height=horizontal?128:320;
      const left=dark ? 704-128*k-width : 128*k;
      const root=document.body.appendChild(document.createElement("section"));
      root.style.cssText=rect([left,0,width,height])+";overflow:hidden";
      const content=root.appendChild(document.createElement("div"));
      const size=(start+end+768)+"px";
      content.style.cssText="width:"+(horizontal ? size : "100%")+";height:"+(horizontal ? "100%" : size);
      const bars=["start","end"].map((edge,j)=>{
        const length=j ? end : start;
        const x=left+(horizontal && Boolean(j)!==dark ? width-length : 0);
        const y=!horizontal && j ? height-length : 0;
        const button=document.body.appendChild(document.createElement("button"));
        const name=k+(j?"End":"Start");
        button.style.cssText=rect([x,y,horizontal?length:width,horizontal?height:length])+";border:0;padding:0";
        button.ariaLabel=name;
        button.textContent=j?"End":"Start";
        button.onclick=()=>hits.push(name);
        return {edge,button,layer:scrollEdgeLayer(button,root,{edge,
          axis:horizontal?"horizontal":"vertical",profile:()=>settings})};
      });
      return {left,width,height,horizontal,start,end,root,bars,content};
    });
    window.edgeStudy={panes,hits,settings,ctx,art,dark};
  },{path,dark});
}

function render({frames,style,live,reduced=false}) {
  const {panes,settings,ctx,art,dark}=window.edgeStudy;
  const ink=["#217e92","#d87639","#6557a2","#c14e75","#328663","#4666aa"];
  settings.style=style;
  ctx.setTransform(2,0,0,2,0,0);
  ctx.fillStyle=dark ? "#1e1e1e" : "#ffffff";
  ctx.fillRect(0,0,704,320);
  const lines=[];
  for (const [k,pane] of panes.entries()) {
    const {left,width,height,horizontal:h,start,root,content,bars}=pane;
    const [x,y]=frames[k+"Content"];
    if (h) root.scrollLeft=left+(dark?320-start-768:start)-x;
    else root.scrollTop=start-y;
    const box=content.getBoundingClientRect();
    const posX=box.left+(h?(dark?pane.end:start):0);
    const posY=box.top+(h?0:start);
    if (x!==posX || y!==posY) throw Error(JSON.stringify({k,x,y,posX,posY}));
    ctx.save();
    ctx.beginPath(); ctx.rect(left,0,width,height); ctx.clip();
    for (let j=0;j<96;j++) {
      ctx.fillStyle=k===0 ? (dark?"#dcdcdc":"#282828") : ink[Math.floor(j/5)%6];
      ctx.fillRect(h ? x+(dark?95-j:j)*8 : x,h ? y : y+j*8,h?8:128,h?128:8);
    }
    ctx.restore();
    for (const {button,edge,layer} of bars) {
      const box=button.getBoundingClientRect();
      const key=k+(edge==="start"?"Start":"End");
      if (![box.x,box.y,box.width,box.height].every((v,i)=>v===frames[key][i])) throw Error("Misplaced "+key);
      layer.backdrop(art,{dark,live,reduced});
      if (layer.enabled()) throw Error("Unexpected optical pass");
    }
    const values=h ? ctx.getImageData(left*2,24,640,1).data : ctx.getImageData(left*2+24,0,1,640).data;
    lines.push(Array.from(values.filter((_,i)=>i%4!==3)));
  }
  return lines;
}

function measure() { return {pixels:0,sum:0,peak:0}; }
function sample(total,reference,actual,start,stop) {
  for(let i=start*3;i<stop*3;i+=3) {
    let diff=0;
    for(let c=0;c<3;c++){
      const d=Math.abs(reference[i+c]-actual[i+c]);
      total.sum+=d;
      diff=Math.max(diff,d);
    }
    total.peak=Math.max(total.peak,diff);
    total.pixels++;
  }
}
function summarize(t) {
  return {pixels:t.pixels,mean:+(t.sum/(3*t.pixels)).toFixed(3),peak:t.peak};
}

const results=[];
for (const engine of [chromium,firefox,webkit]) {
  const browser=await engine.launch();
  try {
    for (const mode of ["ltr","rtl"]) {
      const dark=mode==="rtl";
      const page=await browser.newPage({viewport:{width:704,height:320},deviceScaleFactor:2,
        colorScheme:dark?"dark":"light",hasTouch:dark,reducedMotion:dark?"reduce":"no-preference"});
      const faults=[];
      page.on("pageerror",e=>faults.push(e.message));
      await setup(page,dark);
      const {states,buffer}=await readNative(reference||archive,mode);
      const metrics={};
      let hits=0,reverse=0;
      const prior=new Map();
      for(const [index,{frames,style,name,hits:native}] of states.entries()) {
        const lines=await page.evaluate(render,{frames,style,live:false});
        if (!baseline) {
          const accelerated=await page.evaluate(render,{frames,style,live:true});
          assert.deepEqual(accelerated,lines,name+" changed when the glass renderer was enabled");
        }
        const key=JSON.stringify([style,frames]);
        if(prior.has(key)) {
          assert.deepEqual(lines,prior.get(key),name+" failed reversal");
          reverse++;
        } else prior.set(key,lines);
        for(const [k,line] of lines.entries()) {
          const native=buffer.subarray((index*4+k)*pitch,(index*4+k+1)*pitch);
          const scope=style+(k===0?"Flat":k===3?"Horizontal":"Bands");
          const metric=metrics[scope]??=measure();
          const start=frames[k+"Start"][k===3?2:3];
          const end=frames[k+"End"][k===3?2:3];
          sample(metric,native,line,0,start*2+16);
          sample(metric,native,line,640-end*2-16,640);
        }
        if(native.length) {
          assert.deepEqual(native,indices.flatMap(i=>[i+"Start",i+"End"]));
          for(const label of native) {
            const button=page.getByRole("button",{name:label,exact:true});
            if(dark) await button.tap(); else await button.click();
          }
          assert.deepEqual(await page.evaluate(()=>edgeStudy.hits.splice(0)),native);
          hits+=native.length;
          const hidden=await page.evaluate(render,{frames,style:"hidden",live:true});
          for (const style of ["soft","hard"]) assert.deepEqual(
            await page.evaluate(render,{frames,style,live:true,reduced:true}),hidden);
        }
      }
      assert.equal(hits,48);
      assert(reverse>=8);
      const next=await tabKey(page);
      const order=indices.flatMap(i=>[i+"Start",i+"End"]);
      await page.evaluate(()=>{
        const start=document.createElement("input");
        document.body.prepend(start);
        start.focus();
      });
      for (const label of order) {
        await page.keyboard.press(next);
        assert.equal(await page.evaluate(()=>document.activeElement.ariaLabel),label);
        await page.keyboard.press("Enter");
      }
      assert.deepEqual(await page.evaluate(()=>edgeStudy.hits),order);
      const summary=Object.fromEntries(Object.entries(metrics).map(([k,v])=>[k,summarize(v)]));
      if (!baseline) {
        for (const [name,check] of Object.entries(summary)) {
          const horizontal=name.endsWith("Horizontal");
          assert(check.mean<=(horizontal ? 1 : 2) && check.peak<=(horizontal ? 2 : 22),
            JSON.stringify({name,mode,check}));
        }
      }
      assert.deepEqual(faults,[]);
      results.push({browser:engine.name(),version:browser.version(),mode,hits,keyboard:order.length,reverse,summary});
      await page.close();
    }
  } finally {await browser.close()}
}
console.log(JSON.stringify(results,null,2));
