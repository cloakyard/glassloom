// Measure settled Coastline ink against the plate in the same screenshot.
// Run once per extracted package. Only the flat fixtures replace the painter.
import assert from "node:assert/strict";
import {readFile,readdir} from "node:fs/promises";
import {join,resolve} from "node:path";
import sharp from "sharp";
import {installAdapterProbe,launch,verifyAdapter} from "./inspect/adapter.mjs";
import {withTouch} from "./inspect/contact.mjs";
import {sha256} from "./inspect/package.mjs";

const [directory,...flags]=process.argv.slice(2);
assert(directory && flags.every(flag=>["--webgl","--phone","--light","--check"].includes(flag)),
  "Use measure-search-contrast.mjs PACKAGE [--check] [--webgl] [--phone [--light]]");
const phone=flags.includes("--phone"),dark=!flags.includes("--light"),webgl=flags.includes("--webgl");
assert(phone || dark,"--light measures the phone layout");
const folder=resolve(directory);
const versions=(await readdir(folder)).filter(file=>/^glassloom-[a-f0-9]{16}$/.test(file));
assert.equal(versions.length,1);
const source=await readFile(join(folder,"explore.mjs"),"utf8");
const call="landscape(el,dark,selected)";
assert.equal(source.split(call).length,2);
const backend=webgl ? "WebGL 2" : "WebGPU";
const scale=2, viewport=phone ? {width:390,height:844} : {width:820,height:1180};
const clip=phone ? {x:0,y:740,width:390,height:104} : {x:0,y:0,width:820,height:96};
const appearance=dark ? "dark" : "light";
const html=await readFile(join(folder,"explore.html"));
assert(source.includes("./"+versions[0]+"/") && html.toString().includes("./"+versions[0]+"/"));
const browser=await launch("hardware");
const report={module:versions[0],html:sha256(html),script:sha256(source),
  browser:browser.version(),backend,viewport,scale,appearance,samples:{}};
function luminance(rgb) {
  const [r,g,b]=rgb.map(n=>n<=10 ? n/3294.6 : ((n/255+.055)/1.055)**2.4);
  return .2126*r+.7152*g+.0722*b;
}
async function capture(page,regions,background) {
  await page.evaluate(async()=>{for(let i=0;i<5;i++) await new Promise(requestAnimationFrame);});
  const {data,info}=await sharp(await page.screenshot({clip,caret:"hide"}))
    .removeAlpha().raw().toBuffer({resolveWithObject:true});
  assert.deepEqual([info.width,info.height,info.channels],[clip.width*scale,clip.height*scale,3]);
  function rect(x,y,dx,dy){
    const pixels=[];
    for(let j=(y-dy)*scale;j<(y+dy)*scale;j++) for(let i=(x-dx)*scale;i<(x+dx)*scale;i++){
      const k=3*(j*info.width+i);
      pixels.push([...data.subarray(k,k+3)]);
    }
    return pixels.sort((a,b)=>luminance(a)-luminance(b));
  }
  const result={};
  if (background!=="landscape")
    assert.deepEqual(rect(8,8,2,2)[0],[...Buffer.from(background,"hex")],"Unexpected flat backdrop");
  for(const [name,[x,y,half,bandX=x,bandY=y+12,bandW=10,bandH=1]] of Object.entries(regions)){
    // The median of the 21 lightest or darkest samples excludes isolated highlights.
    // On compact tabs take the band beside the label so it stays on the selection.
    const ink=rect(x,y,half,8).at(dark ? -11 : 10), band=rect(bandX,bandY,bandW,bandH);
    const plate=band[band.length/2];
    const [a,b]=[luminance(ink),luminance(plate)];
    assert(dark ? a>b : a<b,"Unexpected ink polarity on "+name);
    const ratio=(Math.max(a,b)+.05)/(Math.min(a,b)+.05);
    result[name]={ink,plate,ratio:+ratio.toFixed(2)};
  }
  return result;
}
// Exercise actual pointer capture. A cancelled Back press must leave the
// same field ready for keyboard input. Keep the screenshot within the hold.
async function press(page,sample,background,name,selector,x,cancel=false) {
  const face=page.locator(selector+" > span");
  await withTouch(page,async touch=>{
    await touch.start(x,792);
    await page.waitForFunction(sel=>{
      const style=document.querySelector(sel+" > span").style;
      return +style.getPropertyValue("--gl-touch-pressure")>=.999 &&
        +style.getPropertyValue("--gl-scale")>1.1;
    },selector);
    Object.assign(sample,await capture(page,{[name+"Held"]:[x,52,11,x,69]},background));
    assert(await face.evaluate(el=>+el.style.getPropertyValue("--gl-touch-pressure")>.95));
    if (cancel) await touch.cancel();
    else await touch.lift();
  });
  if (cancel) {
    await page.waitForFunction(sel=>!document.querySelector(sel+" > span").style.getPropertyValue("--gl-pressure"),selector);
    assert.equal(await page.locator(".bar").getAttribute("data-gl-tab-search"),"selected");
  }
}
try {
  for (const background of ["landscape","1a5980","777777","e6cc99","301c45","000000","ffffff"]) {
    const page=await browser.newPage({viewport,deviceScaleFactor:scale,colorScheme:appearance,hasTouch:true,isMobile:true});
    page.setDefaultTimeout(8000);
    if (webgl) await page.addInitScript(()=>Object.defineProperty(navigator,"gpu",{value:null}));
    else await installAdapterProbe(page,"hardware");
    await page.route("http://localhost/**",route=>{
      const path=new URL(route.request().url()).pathname;
      if (background!=="landscape" && path==="/explore.mjs") return route.fulfill({
        contentType:"text/javascript",body:source.replace(call,'{const c=el.getContext("2d");c.fillStyle="#'+background+'";c.fillRect(0,0,el.width,el.height);}')});
      return route.fulfill({path:join(folder,path)});
    });
    await page.goto("http://localhost/explore.html");
    await page.waitForSelector('#coast[data-renderer="'+backend+'"] [data-gl-tab-ink]');
    assert.equal(await page.locator(".bar").evaluate(el=>el.hasAttribute("data-gl-search-wide")),!phone);
    const adapter=webgl ? await page.evaluate(()=>{
      const gl=document.querySelector("#coast > canvas + canvas").getContext("webgl2");
      return gl.getParameter(gl.getExtension("WEBGL_debug_renderer_info").UNMASKED_RENDERER_WEBGL);
    }) : await verifyAdapter(page,"hardware");
    if (webgl) assert.match(adapter,/Metal Renderer: Apple M\d/);
    report.adapter??=adapter;
    assert.deepEqual(adapter,report.adapter);
    const centers=await page.locator("[role=tab]").evaluateAll(tabs=>tabs.map(tab=>{
      const b=tab.getBoundingClientRect();
      return [Math.round(b.x+b.width/2),Math.round(b.y+b.height/2),25];
    }));
    assert.deepEqual(centers,phone ? [[70,792,25],[160,792,25],[250,792,25]] : [[305,54,25],[386,54,25],[467,54,25]]);
    assert.equal(await page.locator("[role=tab][aria-selected=true]").getAttribute("id"),"guide");
    const tab=([x,y,w])=>phone ? [x,y-clip.y+15,w-5,x-23,y-clip.y+14,2,4] : [x,y,w];
    const tabs={guide:tab(centers[0]),route:tab(centers[1]),saved:tab(centers[2])};
    if (phone) tabs.search=[338,52,10,338,67];
    const sample=await capture(page,tabs,background);
    if (phone) await press(page,sample,background,"search","[data-gl-search-field] button",338);
    else await page.getByRole("button",{name:"Search",exact:true}).tap();
    await page.waitForFunction(()=>document.querySelector(".bar").style.getPropertyValue("--gl-search-fold")==="1");
    const cap=await page.locator("[data-gl-search-field]").boundingBox();
    assert.deepEqual([cap.x+cap.width/2,cap.y+cap.height/2],phone ? [225,792] : [788,54]);
    const selected=phone ? {back:[52,52,10,52,67],placeholder:[170,52,41]} : {search:[788,54,10]};
    Object.assign(sample,await capture(page,selected,background));
    if (phone) await press(page,sample,background,"back","[data-gl-search-back]",52,true);
    await page.locator("#coast-query").fill("Lake");
    await page.waitForFunction(()=>document.querySelector(".bar").style.getPropertyValue("--gl-search-edit")==="1");
    const input=await page.locator("#coast-query").boundingBox();
    assert.equal(input.y+input.height/2,phone ? 792 : 54);
    const editing={query:[Math.round(input.x+58),input.y+input.height/2-clip.y,17]};
    if (phone) editing.close=[358,52,10,358,67];
    Object.assign(sample,await capture(page,editing,background));
    if (phone) await press(page,sample,background,"close","[data-gl-search-close]",358);
    assert.equal(await page.locator("#coast").getAttribute("data-renderer"),backend);
    assert.deepEqual(await page.pageErrors(),[]);
    if (flags.includes("--check")) {
      for (const [key,{ratio}] of Object.entries(sample))
        assert(ratio>=4.5,background+" "+key+" contrast "+ratio);
      // Held caps share a highlight. Compare the resulting plates only
      // on uniform artwork, allowing for rounding across the two layers.
      if (phone && background!=="landscape") {
        const held=[sample.searchHeld,sample.backHeld,sample.closeHeld];
        for (const i of [0,1,2]) {
          const values=held.map(item=>item.plate[i]);
          assert(Math.max(...values)-Math.min(...values)<=4,background+" held cap mismatch "+values);
        }
      }
    }
    report.samples[background]=sample;
    console.error(background,Object.values(sample).map(v=>v.ratio));
    await page.close();
  }
  console.log(JSON.stringify(report,null,2).replace(/\[[\d,\s]+\]/g,list=>list.replace(/\s/g,"")));
} finally {await browser.close();}
