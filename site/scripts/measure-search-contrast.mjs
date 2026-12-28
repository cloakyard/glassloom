// Measure settled Coastline ink against the plate in the same screenshot.
// Run once per extracted package. Only the flat fixtures replace the painter.
import assert from "node:assert/strict";
import {readFile,readdir} from "node:fs/promises";
import {join,resolve} from "node:path";
import sharp from "sharp";
import {installAdapterProbe,launch,verifyAdapter} from "./inspect/adapter.mjs";
import {sha256} from "./inspect/package.mjs";

const [directory,option]=process.argv.slice(2);
assert(directory && (!option || option==="--webgl"),"Use measure-search-contrast.mjs PACKAGE [--webgl]");
const folder=resolve(directory);
const versions=(await readdir(folder)).filter(file=>/^glassloom-[a-f0-9]{16}$/.test(file));
assert.equal(versions.length,1);
const source=await readFile(join(folder,"explore.mjs"),"utf8");
const call="landscape(el,dark,selected)";
assert.equal(source.split(call).length,2);
const backend=option ? "WebGL 2" : "WebGPU";
const scale=2, viewport={width:820,height:1180};
const html=await readFile(join(folder,"explore.html"));
assert(source.includes("./"+versions[0]+"/") && html.toString().includes("./"+versions[0]+"/"));
const browser=await launch("hardware");
const report={module:versions[0],html:sha256(html),script:sha256(source),
  browser:browser.version(),backend,viewport,scale,appearance:"dark",samples:{}};
function luminance(rgb) {
  const [r,g,b]=rgb.map(n=>n<=10 ? n/3294.6 : ((n/255+.055)/1.055)**2.4);
  return .2126*r+.7152*g+.0722*b;
}
async function capture(page,regions,background) {
  await page.evaluate(async()=>{for(let i=0;i<5;i++) await new Promise(requestAnimationFrame);});
  const {data,info}=await sharp(await page.screenshot({clip:{x:0,y:0,width:820,height:96},caret:"hide"}))
    .removeAlpha().raw().toBuffer({resolveWithObject:true});
  assert.deepEqual([info.width,info.height,info.channels],[1640,192,3]);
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
  for(const [name,[x,y,half]] of Object.entries(regions)){
    // Median of the brightest 21 samples excludes single-pixel highlights.
    // Compare with the median below the label, inside the selection.
    const ink=rect(x,y,half,8).at(-11), band=rect(x,y+12,10,1);
    const plate=band[band.length/2];
    assert(luminance(ink)>luminance(plate),"Expected light ink on "+name);
    const ratio=(luminance(ink)+.05)/(luminance(plate)+.05);
    result[name]={ink,plate,ratio:+ratio.toFixed(2)};
  }
  return result;
}
try {
  for (const background of ["landscape","1a5980","777777","e6cc99","301c45","000000","ffffff"]) {
    const page=await browser.newPage({viewport,deviceScaleFactor:scale,colorScheme:"dark",hasTouch:true,isMobile:true});
    page.setDefaultTimeout(8000);
    if (option) await page.addInitScript(()=>Object.defineProperty(navigator,"gpu",{value:null}));
    else await installAdapterProbe(page,"hardware");
    await page.route("http://localhost/**",route=>{
      const path=new URL(route.request().url()).pathname;
      if (background!=="landscape" && path==="/explore.mjs") return route.fulfill({
        contentType:"text/javascript",body:source.replace(call,'{const c=el.getContext("2d");c.fillStyle="#'+background+'";c.fillRect(0,0,el.width,el.height);}')});
      return route.fulfill({path:join(folder,path)});
    });
    await page.goto("http://localhost/explore.html");
    await page.waitForSelector('#coast[data-renderer="'+backend+'"] [data-gl-search-wide] [data-gl-tab-ink]');
    const adapter=option ? await page.evaluate(()=>{
      const gl=document.querySelector("#coast > canvas + canvas").getContext("webgl2");
      return gl.getParameter(gl.getExtension("WEBGL_debug_renderer_info").UNMASKED_RENDERER_WEBGL);
    }) : await verifyAdapter(page,"hardware");
    if (option) assert.match(adapter,/Metal Renderer: Apple M\d/);
    report.adapter??=adapter;
    assert.deepEqual(adapter,report.adapter);
    const centers=await page.locator("[role=tab]").evaluateAll(tabs=>tabs.map(tab=>{
      const b=tab.getBoundingClientRect();
      return [Math.round(b.x+b.width/2),Math.round(b.y+b.height/2),25];
    }));
    assert.deepEqual(centers,[[305,54,25],[386,54,25],[467,54,25]]);
    assert.equal(await page.locator("[role=tab][aria-selected=true]").getAttribute("id"),"guide");
    const sample=await capture(page,{guide:centers[0],route:centers[1],saved:centers[2]},background);
    await page.getByRole("button",{name:"Search",exact:true}).tap();
    await page.waitForFunction(()=>document.querySelector(".bar").style.getPropertyValue("--gl-search-fold")==="1");
    const cap=await page.locator("[data-gl-search-field]").boundingBox();
    assert.deepEqual([cap.x+cap.width/2,cap.y+cap.height/2],[788,54]);
    Object.assign(sample,await capture(page,{search:[788,54,10]},background));
    await page.locator("#coast-query").fill("Lake");
    await page.waitForFunction(()=>document.querySelector(".bar").style.getPropertyValue("--gl-search-edit")==="1");
    const input=await page.locator("#coast-query").boundingBox();
    assert.equal(input.y+input.height/2,54);
    Object.assign(sample,await capture(page,{query:[Math.round(input.x+58),54,17]},background));
    assert.equal(await page.locator("#coast").getAttribute("data-renderer"),backend);
    assert.deepEqual(await page.pageErrors(),[]);
    report.samples[background]=sample;
    console.error(background,Object.values(sample).map(v=>v.ratio));
    await page.close();
  }
  console.log(JSON.stringify(report,null,2).replace(/\[[\d,\s]+\]/g,list=>list.replace(/\s/g,"")));
} finally {await browser.close();}
