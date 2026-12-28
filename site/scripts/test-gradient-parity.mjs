// Cross-check the public package, the production drawing board and the
// SwiftUI reference. Keep stress inputs separate from the native score.
import assert from "node:assert/strict";
import {execFileSync} from "node:child_process";
import {createHash} from "node:crypto";
import {mkdir,readFile,writeFile} from "node:fs/promises";
import {basename,join,resolve} from "node:path";
import {chromium,firefox,webkit} from "playwright";
import sharp from "sharp";
import {tabKey} from "./tab-key.mjs";

const [dir,out,reference="evidence/interaction/gradients"]=process.argv.slice(2);
assert(dir && out, "Pass the extracted glassloom-* module directory and a capture directory");
const moduleRoot=resolve(dir);
const source=await readFile(join(moduleRoot,"drawing.mjs"));
const url=new URL("/showcase/drawing/",process.env.SITE_URL || "http://localhost:4321");
const digest=bytes=>createHash("sha256").update(bytes).digest("hex");
const report={system:process.platform==="darwin" ? ["-productVersion","-buildVersion"].map(k=>execFileSync("sw_vers",[k],{encoding:"utf8"}).trim()).join(" ") : process.platform,
  package:basename(moduleRoot),drawingSha256:digest(source),browsers:{}};

// Reuse the desktop grader, including ICC conversion, seam handling at 1x,
// tile limits and the exact return to the first frame.
const grade=String.raw`
import json,sys,runpy
from pathlib import Path
sys.path.insert(0,"scripts")
grader=runpy.run_path("scripts/check-desktop-gradients.py")
g=grader["GRADE"]
root,folder,theme,scale=sys.argv[1:]
native=Path(root)/theme/"swiftui"
conditions=json.loads((native/"conditions.json").read_text())
assert conditions["scale"]==2 and conditions["keyWindow"]
assert conditions["appearance"]==("NSAppearanceNameDarkAqua" if theme=="dark" else "NSAppearanceNameAqua")
assert not any(conditions[k] for k in ("reduceMotion","reduceTransparency","increaseContrast"))
base=g["inspect"](native,2,theme)
trial=g["inspect"](Path(folder),int(scale),theme)
print(json.dumps(dict(native=conditions,tiles=grader["grade"](base,trial,int(scale)))))
`;

function checkPackage({shifted,faded,dark,scale}) {
  // Use the SwiftUI fixture dimensions. Composite the package separately
  // onto a clean canvas before comparing the production backdrop pixels.
  const art=document.querySelector(".board canvas");
  const ctx=art.getContext("2d"), width=160*scale, height=112*scale;
  const center=shifted ? [.25,.75] : [.5,.5];
  const ramp=extracted.createGradient([[0,0x2454ed,faded ? .2 : 1],
    [shifted ? .68 : .36,dark ? 0x35d699 : 0x17beb7,faded ? .85 : 1],[1,0xff6040,faded ? .45 : 1]]);
  const make=()=>{
    const tile=document.createElement("canvas");
    tile.width=width;
    tile.height=height;
    return tile.getContext("2d");
  };
  const background=make();
  background.fillStyle=dark?"#192336":"#eef1f8";
  return [
    {type:"linear",from:[Number(shifted),.5],to:[Number(!shifted),.5]},
    {type:"radial",center,outer:76},
    {type:"angular",center,start:shifted?-45:0},
    {type:"linear",from:[.15,.75],to:[.85,.25]},
    {type:"radial",center,inner:20,outer:54},
    {type:"angular",center,start:45,sweep:240},
  ].map((geometry,i)=>{
    const paint=make();
    paint.putImageData(ramp(160,112,scale,geometry),0,0);
    background.fillRect(0,0,width,height);
    background.drawImage(paint.canvas,0,0);
    const expected=background.getImageData(0,0,width,height).data;
    const actual=ctx.getImageData(scale*(24+i%3*176),scale*(i<3?40:168),width,height).data;
    let worst=0;
    for (let j=0;j<expected.length;j++) worst=Math.max(worst,Math.abs(expected[j]-actual[j]));
    return worst;
  });
}

function edgeCases(scale) {
  const stops=[[0,0x2454ed],[.5,0x2454ed],[.5,0xff6040],[1,0xff6040]];
  const hard=extracted.createGradient(stops);
  const rgb=(img,x,y=0)=>Array.from(img.data.slice(4*(x+y*img.width),4*(x+y*img.width)+3)).join();
  const require=(ok,label)=>{if(!ok) throw new Error(label)};
  const left="36,84,237",right="255,96,64";
  const stripe=hard(5,1,1,{type:"linear"});
  require(rgb(stripe,1)===left && rgb(stripe,2)===right,"Repeated stop took the wrong side");
  const disk=hard(9,1,1,{type:"radial",inner:4,outer:0});
  require(rgb(disk,4)===right && rgb(disk,0)===left,"Reversed radii");
  const ring=hard(9,1,1,{type:"radial",inner:2,outer:2});
  require(rgb(ring,4)===left && rgb(ring,6)===right,"Coincident radii");
  const flat=hard(9,1,1,{type:"angular",sweep:0});
  require([0,4,8].every(x=>rgb(flat,x)===left),"Zero sweep");
  const ramp=extracted.createGradient([[0,0x2454ed],[.36,0x17beb7,.85],[1,0xff6040]]);
  const same=(a,b)=>a.length===b.length && a.every((v,i)=>v===b[i]);
  const travel={};
  for (const type of ["linear","radial","angular"]) {
    const frame=t=>ramp(53,29,scale,{type,from:[t/4,0],to:[1,1-t/2],center:[.25+t/2,.75-t/2],
      outer:22,inner:2,start:45-180*t,sweep:240}).data;
    const trace=Array.from({length:33},(_,i)=>frame(i/32));
    for (let i=32;i>=0;i--) {
      require(same(trace[i],frame(i/32)),type+" failed to rewind");
      if(i) require(!same(trace[i],trace[i-1]),type+" skipped update");
    }
    travel[type]=trace.length;
  }
  const turn=start=>ramp(54,30,scale,{type:"angular",start}).data;
  require(same(turn(-45),turn(675)),"Start angle wrap");
  return travel;
}

async function capture(page,folder,theme,scale) {
  const settle=async ()=>{
    await page.locator(".board[data-painted]").waitFor();
    await page.evaluate(()=>new Promise(done=>requestAnimationFrame(()=>requestAnimationFrame(done))));
  };
  await page.goto(url.href);
  await page.waitForFunction(()=>/^(WebGPU|WebGL 2|Opaque)/.test(document.querySelector("#mode").textContent));
  await page.addStyleTag({content:".board{position:fixed!important;left:0;top:0;width:560px!important;z-index:1}"});
  await page.route("**/__gradient__/*.mjs",route=>{
    const file=basename(new URL(route.request().url()).pathname);
    return route.fulfill({path:join(moduleRoot,file),contentType:"text/javascript"});
  });
  await page.evaluate(async ()=>{window.extracted=await import("/__gradient__/index.mjs")});
  await settle();
  const mode=await page.locator("#mode").textContent();
  assert.match(mode,/^(WebGPU|WebGL 2)/);
  const board=page.getByRole("img",{name:"Six gradient fills and three color swatches"});
  const tab=await tabKey(page);
  const stops=page.getByRole("combobox",{name:"Color stops"});
  await page.getByRole("radio",{name:"Gradients"}).focus();
  await page.keyboard.press(tab);
  const access=await board.ariaSnapshot();
  assert.match(access,/img "Six gradient fills and three color swatches"/);
  assert(await board.evaluate(el=>el.tabIndex===-1 && el.querySelectorAll("[tabindex]").length===0 &&
    document.getElementById(el.getAttribute("aria-describedby")).textContent.includes("angular sweeps")));
  let ax;
  if (page.context().browser().browserType()===chromium) {
    const client=await page.context().newCDPSession(page);
    const {nodes}=await client.send("Accessibility.getFullAXTree");
    ax=nodes.filter(n=>!n.ignored && n.name?.value==="Six gradient fills and three color swatches")
      .map(n=>[n.role.value, !!n.properties.find(p=>p.name==="focusable")?.value.value]);
    assert.deepEqual(ax,[["image",false]]);
    await client.detach();
  }
  const errors={};
  const files={};
  const shot=async state=>{
    await settle();
    assert.equal(await page.locator("#mode").textContent(),mode);
    assert.equal(await board.ariaSnapshot(),access);
    assert(await board.evaluate(el=>!el.getAnimations({subtree:true}).length));
    assert(await board.evaluate((el,scale)=>el.querySelector("canvas").width===560*scale,scale));
    const bytes=await board.screenshot({path:join(folder,state+".png")});
    files[state]=digest(bytes);
    return sharp(bytes).removeAlpha().raw().toBuffer();
  };
  const plain={};
  for (const state of ["standard","shifted","translucent","restored"]) {
    if (state==="restored") await page.locator("#reset").tap();
    else {
      assert(await stops.evaluate(el=>el===document.activeElement));
      if(state!=="standard") await stops.selectOption(state);
      assert(await stops.evaluate(el=>el===document.activeElement));
    }
    assert.equal(await stops.inputValue(),state==="restored"?"standard":state);
    plain[state]=await shot(state);
    errors[state]=await page.evaluate(checkPackage,{scale,dark:theme==="dark",shifted:state==="shifted",faded:state==="translucent"});
    assert.deepEqual(errors[state],Array(6).fill(0),state+" package mismatch "+errors[state]);
  }
  const result=JSON.parse(execFileSync(process.env.PYTHON || "python3",["-c",grade,reference,folder,theme,String(scale)]));
  const lens=page.getByRole("checkbox",{name:"Show glass lens"});
  await lens.focus();
  await page.keyboard.press("Space");
  assert(await lens.isChecked());
  const changed={};
  let shifted;
  for (const state of ["standard","shifted"]) {
    if (state==="shifted") await stops.selectOption(state);
    const image=await shot("lens-"+state);
    // The centered lens spans all three columns. Count only artwork
    // pixels in its interior and reject leakage past its bounding box.
    const counts=[0,0,0];
    for (let i=0;i<image.length;i+=3) {
      if (Math.abs(image[i]-plain[state][i])<=4) continue;
      const x=i/3%(560*scale)/scale,y=Math.floor(i/3/(560*scale))/scale;
      if (x<144 || x>416 || y<124 || y>196) throw new Error("Glass overflow");
      const column=Math.floor((x-24)/176);
      if (x-24-column*176<160 && (y<152 || y>=168)) counts[column]++;
    }
    assert(counts.every(n=>n>100*scale*scale),"Glass failed to change a gradient column");
    changed[state]=counts;
    if (state==="shifted") shifted=image;
  }
  await lens.tap();
  assert(!(await lens.isChecked()));
  assert((await shot("clear")).equals(plain.shifted),"Stale lens after tap");
  await lens.tap();
  assert((await shot("remounted")).equals(shifted),"Updating the backdrop left stale glass");
  await page.emulateMedia({reducedMotion:scale===1 ? "no-preference" : "reduce"});
  assert.equal(await page.evaluate(()=>matchMedia("(prefers-reduced-motion: reduce)").matches),scale!==1);
  assert((await shot("preference")).equals(shifted),"Static fill changed with reduced motion");
  await stops.focus();
  await page.keyboard.press("Shift+"+tab);
  assert(await page.getByRole("radio",{name:"Gradients"}).evaluate(el=>el===document.activeElement));
  const stress=await page.evaluate(edgeCases,scale);
  return {mode,tab,access,ax,stress,maxPackageError:Math.max(...Object.values(errors).flat()),changed,files,...result};
}

for (const engine of [chromium,firefox,webkit]) {
  const browser=await engine.launch(engine===chromium?{args:["--enable-unsafe-webgpu","--use-angle=swiftshader",
    "--enable-features=Vulkan","--use-vulkan=swiftshader"]}:{});
  const name=engine.name();
  const tests=report.browsers[name]={version:browser.version(),cases:[]};
  try {
    for (const scale of [1,2]) for (const theme of ["light","dark"]) {
      const folder=join(out,name,theme+"-"+scale);
      await mkdir(folder,{recursive:true});
      const reducedMotion=scale===1?"reduce":"no-preference";
      const page=await browser.newPage({viewport:{width:1240,height:960},deviceScaleFactor:scale,
        hasTouch:true,colorScheme:theme,reducedMotion});
      const errors=[];
      page.on("pageerror",e=>errors.push(e.message));
      page.setDefaultTimeout(10000);
      console.log(name,theme,scale);
      assert.equal(await page.evaluate(()=>matchMedia("(prefers-reduced-motion: reduce)").matches),scale===1);
      const test=await capture(page,folder,theme,scale);
      assert.deepEqual(errors,[]);
      tests.cases.push({theme,scale,reducedMotion,...test});
      await page.close();
    }
  } finally {await browser.close()}
}
await writeFile(join(out,"results.json"),JSON.stringify(report,null,2)+"\n");
