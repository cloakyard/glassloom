// Check the actual plate texture and its handoff to DOM labels on a live dock.
import assert from "node:assert/strict";
import {readFile} from "node:fs/promises";
import {resolve} from "node:path";
import {fileURLToPath} from "node:url";
import {build} from "esbuild";
import {chromium,firefox,webkit} from "playwright";

const root=process.argv[2]?resolve(process.argv[2]):fileURLToPath(new URL("../../ports/web/",import.meta.url));
const {outputFiles}=await build({stdin:{resolveDir:root,contents:`
  export {mountTabDock} from "./navigation.mjs";
  export {mountPicker} from "./picker.mjs";
  export {tabDockLayers} from "./dock-lens.mjs";
`},bundle:true,write:false,format:"iife",globalName:"controls",loader:{".wgsl":"text"}});
const css=await Promise.all(["layout","editor"].map(name=>readFile(resolve(root,name+".css"),"utf8")));

async function check({picker,dir}) {
  const bar=document.createElement("nav");
  bar.dir=dir;
  const group=bar.appendChild(document.createElement("div"));
  group.dataset.glSection="tools";
  group.role=picker?"radiogroup":"tablist";
  group.innerHTML=["Library","Settings","Profile"].map((title,i)=>
    `<button role="${picker?"radio":"tab"}" id="t${i}" aria-controls="p${i}"><span>${title}</span></button>`).join("");
  document.body.appendChild(bar);
  const dock=picker ? controls.mountPicker(group,i=>dock.update(i),{dock:{}}) : controls.mountTabDock(bar,{adaptive:{}});
  if(picker) dock.update(0);
  const layers=picker?dock.layers:controls.tabDockLayers(dock);
  const plate=layers[0],label=group.querySelector("span");
  let reflows=0;
  plate.observeGeometry(()=>reflows++);
  const settle=()=>new Promise(ok=>requestAnimationFrame(()=>requestAnimationFrame(ok)));
  await settle();
  function draw(dom) {
    const {foreground}=plate.material(bar.getBoundingClientRect(),2,false);
    plate.present({live:true});
    if (!bar.hasAttribute("data-gl-live") || !!foreground===dom || (getComputedStyle(label).opacity==="1")!==dom)
      throw Error("Lost label or drew a duplicate "+JSON.stringify({dir,picker,dom,width:innerWidth}));
    return foreground?.toDataURL();
  }
  const first=draw(false);
  const before=reflows;
  const width=label.parentElement.getBoundingClientRect().width;
  label.style.maxWidth="2em";
  await settle();
  if(reflows===before || label.parentElement.getBoundingClientRect().width!==width)
    throw Error("Expected a caption reflow inside a fixed-width button");
  draw(true);
  label.style.maxWidth="";
  await settle();
  draw(false);
  const key=()=>plate.material(bar.getBoundingClientRect(),2,false).foregroundKey;
  const previous=key();
  document.fonts.dispatchEvent(new Event("loadingdone"));
  if(key()===previous) throw Error("Stale ink after a font swap");
  document.documentElement.style.fontSize="32px";
  const range=document.createRange();
  range.selectNodeContents(label);
  if(range.getClientRects().length<2) throw Error("Expected a wrapped label at 200% type");
  draw(true);
  document.documentElement.style.fontSize="";
  label.insertAdjacentHTML("beforebegin",'<svg aria-hidden="true"><circle cx="12" cy="12" r="8"/></svg>');
  draw(true);
  const icon=label.previousSibling;
  if(getComputedStyle(icon).opacity!=="1") throw Error("A symbol without a painter became invisible");
  icon.remove();
  if(draw(false)!==first) throw Error("Normal-sized ink failed to recover");
  if(!picker) layers.forEach(layer=>layer.destroy?.());
  dock.destroy();
  bar.remove();
}

for(const engine of [chromium,webkit,firefox]) {
  const browser=await engine.launch();
  try {
    for(const width of [390,820]) {
      const page=await browser.newPage({viewport:{width,height:844},deviceScaleFactor:2,hasTouch:true});
      await page.setContent('<!doctype html><style>'+css.join("\n")+'</style><div id="p0"></div><div id="p1"></div><div id="p2"></div>');
      await page.addScriptTag({content:outputFiles[0].text});
      for(const picker of [true,false]) for(const dir of ["ltr","rtl"]) await page.evaluate(check,{picker,dir});
      assert.deepEqual(await page.pageErrors(),[]);
      await page.close();
    }
    console.log(engine.name(),browser.version(),"8 dock label and symbol handoffs passed");
  } finally { await browser.close(); }
}
