import {mountSurface} from "glassloom-surface";
import shader from "glassloom-shader";
import {checkOrder} from "./check-surface-order.mjs";

const run = document.querySelector("#run"), status = document.querySelector("output");
const panel = document.querySelector("#solid");
const root = document.querySelector("#sample"), section = document.querySelector("section");
const volume = section.querySelector("input");
const api = {mountSurface,loadShader:()=>shader};
const report = section.querySelector("textarea");
let results, fallback;
volume.oninput = () => {
  section.querySelector("span").textContent = volume.value+"%";
  results.opaque.inputChanged ||= volume.value!=="50";
  report.value = JSON.stringify(results,null,2);
};
run.onclick = async () => {
  run.disabled = true;
  fallback?.destroy();
  section.hidden = true;
  results = {version:PACKAGE_ID,checksumListSha256:CHECKSUMS,secure:isSecureContext,
    viewport:[innerWidth,innerHeight,devicePixelRatio],opaque:{inputChanged:false}};
  status.replaceChildren();
  try {
    for (const backend of ["WebGPU","WebGL 2"]) {
      const heading = document.createElement("strong"), detail = document.createElement("p");
      heading.textContent = backend;
      detail.textContent = "Checking pixels…";
      status.append(heading,detail);
      try {
        const data = results[backend] = await checkOrder({backend,api,root,portable:true});
        const p95 = data.readbackMs.toSorted((a,b)=>a-b)[28];
        heading.textContent += data.loss==="Restored" ? " · Recovered" : " · Recovery untested";
        detail.textContent = data.cases.length+" scale passes · "+data.idleDraws+" idle draws\n"+
          "Readback p95 · "+p95+" ms over 30 frames";
      } catch (error) {
        results[backend] = {error:error.message};
        heading.textContent += " · Incomplete";
        detail.textContent = error.message;
      }
    }
    // Use the public no-renderer path while retaining a usable native range.
    panel.innerHTML = "<canvas></canvas><canvas></canvas>";
    const [art,canvas] = panel.children;
    art.style.cssText = "width:168px;height:48px";
    volume.disabled = true;
    volume.value = "50";
    section.hidden = false;
    fallback = mountSurface({art,canvas,layers:[{target:volume}],shader,webgpu:false,webgl:false,
      paintBackdrop(){},onState(state) {
        if (state.backend || !canvas.hidden) throw Error("Expected opaque controls");
        volume.disabled = false;
        results.opaque.canvasHidden = true;
        volume.oninput();
      }});
    run.textContent = "Run again";
  } finally { run.disabled = false; }
};
