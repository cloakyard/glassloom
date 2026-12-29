// Compare reusable Canvas symbols with SwiftUI resolved inside drawLayer.
// --baseline paints the same pair of primitives with per-operation alpha.
import assert from "node:assert/strict";
import {readFile} from "node:fs/promises";
import {join, resolve} from "node:path";
import {fileURLToPath} from "node:url";
import sharp from "sharp";
import {chromium, firefox, webkit} from "playwright";
import {tabKey} from "./tab-key.mjs";

const baseline = process.argv.includes("--baseline");
const [dir, captures] = process.argv.slice(2).filter(s => s !== "--baseline");
const modules = dir ? resolve(dir) : fileURLToPath(new URL("../../ports/web", import.meta.url));
const native = captures ? resolve(captures) :
  fileURLToPath(new URL("../../evidence/verification/canvas/swiftui", import.meta.url));
const {hits, os} = JSON.parse(await readFile(join(native,"input.json")));
const src = "data:text/javascript;base64," + (await readFile(join(modules, "canvas.mjs"))).toString("base64");
const raw = p => sharp(p).removeAlpha().raw().toBuffer();

async function mount(page,dir) {
  await page.setContent(`<!DOCTYPE html><html dir="${dir}"><body style="margin:0">
    <canvas role="img" aria-label="Five emblems" style="display:block;width:200px;height:144px"></canvas>
    <div role="group" aria-label="Inspect an emblem"></div>
    <output aria-live="polite"></output></body></html>`);
  await page.evaluate(async ({src,dir,baseline}) => {
    const {mountCanvas} = await import(src);
    const art = document.querySelector("canvas");
    const dark = matchMedia("(prefers-color-scheme: dark)").matches;
    const flip = dir==="rtl" ? [-1,0,0,1,200,0] : [1,0,0,1,0,0];
    const clip = new Path2D();
    clip.ellipse(100,72,96,68,0,0,2*Math.PI);
    const marks = [[0,0,44,32],[18,12,38,32]];
    const colors = [dark ? "#bf80ff" : "#4080ff", "#ff8040"];
    let phase = 0, blendMode = "normal", paints = 0, frames = 0;
    const symbol = {width:56,height:44,hitPath:new Path2D(),paint(ctx) {
      paints++;
      for (const [i,r] of marks.entries()) {
        ctx.fillStyle = colors[i];
        ctx.fillRect(...r);
      }
    }};
    for (const r of marks) symbol.hitPath.rect(...r);
    const scene = mountCanvas(art,{width:200,height:144,draw(d) {
      frames++;
      const c = d.context;
      c.fillStyle = dark ? "#204080" : "#bfdfff";
      c.fillRect(0,0,200,144);
      const shift = phase * 9;
      const stamps = [
        [1,0,0,1,12+shift,18], [1,0,0,1,52+shift,36], [0,1,-1,0,154-shift,60],
        [-1,0,0,1,184,22+shift], [1,.15,-.125,1,40-shift,88]
      ];
      d.transformed(flip,layer => layer.clipped(clip,group => {
        for (const [id,[a,b,c,d,x,y]] of stamps.entries()) {
          group.translated(x,y,stamp=>stamp.transformed([a,b,c,d,0,0],ink=>{
            if (baseline) {
              const g=ink.context;
              g.globalAlpha=0.75;
              g.globalCompositeOperation=blendMode==="normal"?"source-over":blendMode;
              paints++;
              for (const [i,r] of marks.entries()) {
                const path=new Path2D();
                path.rect(...r);
                ink.fill(path,colors[i],{id});
              }
            } else {
              ink.symbol(symbol,0,0,{id,opacity:.75,blendMode});
              if (ink.context.globalAlpha!==1 || ink.context.globalCompositeOperation!=="source-over")
                throw Error("Symbol style leaked");
            }
          }));
        }
      }));
    }});
    const label=id=>"Emblem "+(id+1);
    function select(id) {
      document.querySelector("output").textContent=id===null ? "Outside" : label(id);
    }
    art.addEventListener("pointerdown", e=>{
      const id=scene.hitTest(e.clientX,e.clientY);
      select(id);
      window.contact=[e.pointerType,e.isTrusted,id];
    });
    for (let i=0;i<5;i++) {
      const button=document.createElement("button");
      button.style.cssText="width:110px;min-height:44px";
      button.textContent=label(i);
      button.onclick=()=>select(i);
      document.querySelector("[role=group]").append(button);
    }
    window.render=(mode,step)=>{
      blendMode=mode;
      phase=step;
      scene.redraw();
      const box=art.getBoundingClientRect();
      const probes=Array.from({length:450},(_,i)=>
        scene.hitTest(box.x+i%25*8+4.27,box.y+Math.floor(i/25)*8+4.39)??-1);
      return {png:art.toDataURL().split(",")[1],probes};
    };
    window.stats=()=>({frames,paints});
    window.scene=scene;
    window.next=()=>new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(()=>resolve())));
    await next();
  },{src,dir,baseline});
}

async function compare(png,file,scale) {
  const [a,b]=await Promise.all([raw(Buffer.from(png,"base64")),raw(join(native,file+".png"))]);
  const stride=200*scale*3;
  assert.equal(a.length,144*scale*stride);
  assert.equal(a.length,b.length);
  let sum=0,peak=0,flat=0,outliers=0,flatPeak=0;
  for (let i=0; i<a.length; i+=3) {
    let uniform=i>=stride && i<a.length-stride && i%stride!==0 && i%stride!==stride-3;
    let diff=0;
    for (let c=i;c<i+3;c++) {
      const d=Math.abs(a[c]-b[c]);
      sum+=d;
      diff=Math.max(diff,d);
      if (uniform) {
        for (const dy of [-stride,0,stride]) for (const dx of [-3,0,3]) {
          if (Math.abs(b[c+dy+dx]-b[c])>1) uniform=false;
        }
      }
    }
    peak=Math.max(peak,diff);
    if (uniform) {
      flat++;
      flatPeak=Math.max(flatPeak,diff);
      if (diff>3) outliers++;
    }
  }
  const mae=+(sum/a.length).toFixed(4);
  if (!baseline) {
    assert(mae<.3,file+" mean "+mae);
    assert(outliers/flat<.002,file+" interior "+outliers+"/"+flat);
  }
  return {mae,peak,flat,flatPeak,outliers};
}

async function actions(page,dir) {
  const canvas=page.getByRole("img",{name:"Five emblems",exact:true});
  assert(await canvas.isVisible());
  const b=await canvas.boundingBox();
  const tab=await tabKey(page);
  const choices=page.getByRole("group",{name:"Inspect an emblem"}).getByRole("button");
  assert.equal(await choices.count(),5);
  const expected=hits[dir+"-0"];
  for (let id=0;id<5;id++) {
    const index=expected.indexOf(id);
    assert(index>=0);
    await page.keyboard.press(tab);
    const button=choices.nth(id);
    assert(await button.evaluate(el=>document.activeElement===el));
    await page.keyboard.press("Enter");
    assert.equal(await page.getByRole("status").textContent(),"Emblem "+(id+1));
  }
  for (let id=-1;id<5;id++) {
    const indices=expected.flatMap((value,i)=>value===id?[i]:[]);
    const index=indices.find(i=>[-1,1,-25,25].every(d=>expected[i+d]===id))??indices[Math.floor(indices.length/2)];
    const x=b.x+index%25*8+4,y=b.y+Math.floor(index/25)*8+4;
    for (const type of ["mouse","touch"]) {
      if (type==="mouse") await page.mouse.click(x,y);
      else await page.touchscreen.tap(x,y);
      assert.deepEqual(await page.evaluate(()=>contact),[type,true,id<0?null:id]);
      assert.equal(await page.locator("output").textContent(),id<0?"Outside":"Emblem "+(id+1));
    }
  }
}

// A stale symbol must not survive a version, painter or backing-size change.
// Explicit redraws are synchronous, repeated observer deliveries are passive.
async function lifetime(page) {
  const got = await page.evaluate(async src=>{
    const {mountCanvas}=await import(src);
    const art=document.createElement("canvas");
    art.style.cssText="position:fixed;left:0;top:0;width:120px;height:80px";
    document.body.append(art);
    const states=[], invalid=[];
    let paints=0,frames=0, color="red", active=true;
    const mark={width:40,height:32,version:0,hitPath:new Path2D(),paint(ctx) {
      paints++;
      ctx.fillStyle=color;
      ctx.fillRect(0,0,40,32);
    }};
    mark.hitPath.rect(-10,-10,28,52);
    const scene=mountCanvas(art,{width:120,height:80,minRasterScale:2,draw(d) {
      frames++;
      d.symbol(mark,20,10,{id:"primary"});
      d.symbol(mark,68,10);
      d.symbol(mark,20,10,{opacity:0,id:"hidden"});
      if (active) {
        const bad=id=>{ throw Error(id); };
        for (const thunk of [
          ()=>d.symbol(mark,0,0,{opacity:1.4}),
          ()=>d.symbol(mark,0,0,{blendMode:"absent"}),
          ()=>d.symbol({...mark,height:0},0,0),
          ()=>d.symbol({...mark,paint:()=>bad("paint")},0,0),
        ]) {
          try { thunk(); invalid.push("missing"); }
          catch (e) { invalid.push(e.message==="paint" ? "paint" : e.name); }
        }
        active=false;
      }
    }});
    function read() {
      const scale=art.width/120;
      const pixel=x=>[...art.getContext("2d").getImageData(x*scale,18*scale,1,1).data];
      states.push({frames,paints,color:pixel(24),stamp:pixel(72)});
    }
    await next();
    for (let i=0;i<12;i++) dispatchEvent(new Event("resize"));
    read();
    const regions=[scene.hitTest(18,16),scene.hitTest(24,16),scene.hitTest(42,16)];
    mark.hitPath.rect(18,0,22,32);
    regions.push(scene.hitTest(42,16));
    color="lime";
    scene.redraw();
    regions.push(scene.hitTest(42,16));
    read();
    mark.version++;
    scene.redraw();
    read();
    const original=mark.paint;
    mark.paint=ctx=>{color="blue";original(ctx);};
    scene.redraw();
    read();
    art.style.width="180px";
    dispatchEvent(new Event("resize"));
    await next();
    read();
    art.style.display="none";
    scene.redraw();
    art.style.display="block";
    dispatchEvent(new Event("resize"));
    await next();
    read();
    scene.destroy();
    scene.redraw();
    dispatchEvent(new Event("resize"));
    regions.push(scene.hitTest(40,16));
    art.remove();
    return {states,invalid,regions,frames,paints};
  },src);
  assert.deepEqual(got.invalid,["RangeError","RangeError","TypeError","paint"]);
  assert.deepEqual(got.regions,[null,"primary",null,null,"primary",null]);
  assert.deepEqual([got.frames,got.paints],[6,4]);
  assert.deepEqual(got.states.map(s=>s.frames),[1,2,3,4,5,6]);
  assert.deepEqual(got.states.map(s=>s.paints),[1,1,2,3,4,4]);
  for (const [i,state] of got.states.entries()) {
    assert.deepEqual(state.color,i<2?[255,0,0,255]:i===2?[0,255,0,255]:[0,0,255,255]);
    assert.deepEqual(state.stamp,state.color);
  }
  return {frames:got.frames,paints:got.paints,invalid:got.invalid,regions:got.regions};
}

const report={os,baseline,engines:{}};
for (const engine of [chromium,firefox,webkit]) {
  const browser=await engine.launch();
  const cases=report.engines[engine.name()]={version:browser.version(),cases:{}};
  try {
    for (const scale of [1,2]) for (const dir of ["ltr","rtl"]) {
      const page=await browser.newPage({viewport:{width:540,height:430},deviceScaleFactor:scale,hasTouch:true,
        colorScheme:scale===1?"light":"dark", reducedMotion:scale===1?"no-preference":"reduce"});
      const errors=[];
      page.on("pageerror",e=>errors.push(e.message));
      await mount(page,dir);
      const row=cases.cases[dir+"-"+scale]={metrics:[],hits:0,redraws:0};
      for (const mode of ["normal","multiply","screen","difference"]) {
        const previous=[];
        for (const step of [0,1,2,1,0]) {
          const key=dir+"-"+step;
          const {png,probes}=await page.evaluate(([mode,step])=>render(mode,step),[mode,step]);
          const mistakes=probes.flatMap((v,i)=>v===hits[key][i]?[]:[i,v,hits[key][i]]);
          if (mistakes.length) throw Error(engine.name()+key+" "+JSON.stringify(mistakes.slice(0,15)));
          row.hits+=probes.length;
          if (previous[step]) {assert(png===previous[step]);row.redraws++;}
          else {
            previous[step]=png;
            const file=mode+"-"+key+"-"+scale;
            row.metrics.push({file,...await compare(png,file,scale)});
          }
        }
      }
      row.paint=await page.evaluate(()=>stats());
      if (!baseline) assert.deepEqual(row.paint,{frames:21,paints:1});
      await actions(page,dir);
      await page.evaluate(()=>scene.destroy());
      if (!baseline) row.lifetime=await lifetime(page);
      assert.deepEqual(errors,[]);
      await page.close();
    }
  } finally {await browser.close();}
}
console.log(JSON.stringify(report,null,2));
