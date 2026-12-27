// Compare flat portions of the glass on the SwiftUI fixture's actual
// backdrop. Leave every packaged control, shader and style intact.
import assert from "node:assert/strict";
import {readFile} from "node:fs/promises";
import {fileURLToPath} from "node:url";
import sharp from "sharp";
import {launch,openScene} from "./inspect/browser.mjs";
import {verifyAdapter} from "./inspect/adapter.mjs";
import {build,sources,sha256} from "./inspect/package.mjs";
import {quiet} from "./inspect/contact.mjs";

const root = fileURLToPath(new URL("../../",import.meta.url));
const bundle = await build(await sources(root));
const original = bundle.files.get("explore.mjs").toString();
const paint = "landscape(el,dark,selected)";
assert.equal(original.split(paint).length,2);
const script = original.replace(paint,`{
    const ctx=el.getContext("2d");
    ctx.fillStyle="#195980";
    ctx.fillRect(0,0,el.width,el.height);
  }`);
bundle.files.set("explore.mjs",Buffer.from(script));

// Centers in the original 96 pt rows. Each 6 × 6 patch stays clear
// of labels, symbols, the insertion point, shadows and capsule rims.
const layouts = {
  phone:{width:402,height:874,scale:3,top:770,rows:[0,1,2],regions:[
    {plate:[150,52],selection:[46,52],search:[367,52]},
    {field:[278,52],back:[37,52]},
    {field:[258,52],close:[355,52]},
  ]},
  pad:{width:820,height:1180,scale:2,top:22,rows:[0,1,3],regions:[
    {plate:[350,32],selection:[275,32],search:[546,32]},
    {plate:[350,32],selection:[516,32],trailing:[774,32]},
    {field:[731,32]},
  ]},
};
async function sample(buffer,x,y,scale) {
  const raw = await sharp(buffer).removeAlpha()
    .extract({left:(x-3)*scale,top:(y-3)*scale,width:6*scale,height:6*scale})
    .raw().toBuffer();
  assert.equal(raw.length,108*scale*scale);
  return [0,1,2].map(channel=>{
    const values=raw.filter((_,index)=>index%3===channel).sort();
    return values[values.length/2];
  });
}
const browser = await launch("hardware");
const report = {module:bundle.version,html:sha256(bundle.files.get("explore.html")),
  fixture:sha256(Buffer.from(script)),browser:browser.version(),devices:{}};
try {
  for (const [name,{width,height,scale,top,rows,regions}] of Object.entries(layouts)) {
    const native=await readFile(root+"evidence/interaction/convergence/search-apple/"+name+".webp");
    const host=await openScene(browser,{viewport:{width,height},scale,scene:"coast/search",
      scenario:"escape",appearance:"light",adapter:"hardware",renderer:"webgpu"},bundle,report.fixture);
    const {page}=host;
    try {
      await page.waitForSelector('#coast[data-renderer="WebGPU"]');
      const adapter=await verifyAdapter(page,"hardware");
      const device=report.devices[name]={adapter,native:sha256(native),stages:{}};
      for (const [index,stage] of ["tabs","selected","editing"].entries()) {
        if (index===1) await page.getByRole("button",{name:"Search",exact:true}).tap();
        if (index===2) await page.locator("#coast-query").tap();
        const read=()=>page.locator(".bar").evaluate(el=>[el.dataset.glTabSearch,
          ...["fold","edit","pull"].map(key=>+el.style.getPropertyValue("--gl-search-"+key))]);
        const expected=[stage,Number(index>0),Number(index>1),0];
        const settled=await quiet(page,read,s=>s.every((v,i)=>v===expected[i]));
        assert.deepEqual(settled,expected);
        const shot=await page.screenshot();
        assert.equal(await page.locator("#coast").getAttribute("data-renderer"),"WebGPU");
        const referenceTop=rows[index]*96;
        const background=await sample(native,8,referenceTop+8,scale);
        assert.deepEqual(background,[25,89,128]);
        assert.deepEqual(await sample(shot,8,top+8,scale),background);
        const samples=device.stages[stage]={};
        for (const [key,[x,y]] of Object.entries(regions[index])) {
          const apple=await sample(native,x,referenceTop+y,scale);
          const web=await sample(shot,x,top+y,scale);
          samples[key]={apple,web,delta:web.map((v,i)=>v-apple[i])};
        }
      }
      assert.deepEqual(await verifyAdapter(page,"hardware"),adapter);
      assert.equal(host.errors+host.blocked,0);
    } finally { await host.context.close(); }
  }
} finally { await browser.close(); }
console.log(JSON.stringify(report,null,2).replace(/\[\s+[-\d.,\s]+\]/g,a=>a.replace(/\s/g,"")));
