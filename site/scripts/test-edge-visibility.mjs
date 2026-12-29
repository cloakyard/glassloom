// Compare the canvas behind the buttons with the native scans, before lens refraction.
import assert from "node:assert/strict";
import {readFile} from "node:fs/promises";
import {join, resolve} from "node:path";
import {fileURLToPath} from "node:url";
import {build} from "esbuild";
import {chromium, firefox, webkit} from "playwright";

const root = fileURLToPath(new URL("../../", import.meta.url));
const modules = process.argv[2] ? resolve(process.argv[2]) : join(root, "ports/web");
const fixtures = JSON.parse(await readFile(join(root, "evidence/verification/safe-area/visibility/lines.json"), "utf8"));
const {outputFiles} = await build({entryPoints:[join(modules, "surface.mjs")], bundle:true, format:"esm", write:false});
const path = "data:text/javascript;base64," + Buffer.from(outputFiles[0].contents).toString("base64");
const phases = ["hidden", "soft", "hard", "hideTop", "hideBottom"];

async function exercise({path, phases, frames, scale, dark, alternate, hasTouch}) {
  const {scrollEdgeLayer} = await import(path);
  if (devicePixelRatio !== scale || matchMedia("(any-pointer: coarse)").matches !== hasTouch)
    throw Error("The browser input or display scale does not match the requested context");
  const add = (parent, name, [x,y,w,h]) => {
    const element = parent.appendChild(document.createElement(name));
    element.style.cssText = `position:absolute;left:${x}px;top:${y}px;width:${w}px;height:${h}px;overflow:hidden;border:0;padding:0`;
    return element;
  };
  const aligned = (element, frame) => {
    const {x,y,width,height} = element.getBoundingClientRect();
    if ([x,y,width,height].some((v,i) => v !== frame[i])) throw Error("Layout differs from SwiftUI");
  };
  document.body.replaceChildren();
  const art = add(document.body,"canvas",[0,0,352,320]);
  art.width = 352*scale;
  art.height = 320*scale;
  const ctx = art.getContext("2d", {willReadFrequently:true});
  ctx.scale(scale,scale);
  const layers = [];
  const panes = [0,1,2,3].map(k => {
    const frame = frames[k+"content"];
    const top = frames[k+"top"]?.[3] ?? 0;
    const view = add(document.body,"section",[88*k,0,88,320]);
    const rows = add(view,"div",[0,top,88,720]);
    view.scrollTop = top - frame[1];
    aligned(rows,frame);
    for (const [side,edge] of [["top","start"],["bottom","end"]]) {
      const bounds = frames[k+side];
      if (!bounds) continue;
      const button = add(document.body,"button",bounds);
      aligned(button,bounds);
      const profile = {safeArea:true};
      const layer = scrollEdgeLayer(button,view,{edge,profile:() => profile});
      layers.push({layer,profile,edge});
    }
    const {x,y} = rows.getBoundingClientRect();
    for (let j=0; j<36; j++) {
      const odd = Math.floor(j/4)%2;
      const gray = alternate ? (odd ? 51 : 204) : (odd ? 191 : 64);
      ctx.fillStyle = `rgb(${gray},${gray},${gray})`;
      ctx.fillRect(x,y+j*20,88,20);
    }
    return x;
  });
  const raw = ctx.getImageData(0,0,art.width,art.height);
  const scan = () => panes.map(x => {
    const step = 4*scale*4;
    const data = ctx.getImageData((x+6)*scale,0,4*scale,art.height).data;
    const line = [];
    for (let y=0; y<data.length; y+=step) {
      let sum=0;
      for (let i=y; i<y+step; i+=4) sum += data[i]+data[i+1]+data[i+2];
      line.push(Math.round(sum/(12*scale)));
    }
    return line;
  });
  const base = scan();
  function draw(phase,presentation,live=true,reduced=false) {
    ctx.putImageData(raw,0,0);
    for (const {layer,profile,edge} of layers) {
      profile.presentation = presentation;
      profile.style = phase==="hideTop" ? (edge==="start" ? "hidden" : "soft")
        : phase==="hideBottom" ? (edge==="end" ? "hidden" : "soft") : phase;
      layer.backdrop(art,{dark,live,reduced});
      if (layer.enabled()) throw Error("Pinned bar requested another optical pass");
    }
    return scan();
  }
  function same(a,b,message) {
    if (a.some((line,k) => line.some((sample,y) => sample!==b[k][y]))) throw Error(message);
  }
  const result = {};
  for (const type of ["desktop","touch"]) {
    const lines = result[type] = {};
    for (const phase of phases) {
      lines[phase] = draw(phase,type);
      same([lines[phase][0]],[base[0]],"Changed the pane without pinned bars");
      same(draw(phase,type,false),lines[phase],"Fallback changed "+phase);
      same(draw(phase,type,true,true),base,"Reduced transparency changed the canvas");
      if (type === (hasTouch ? "touch" : "desktop"))
        same(draw(phase,undefined),lines[phase],"Automatic presentation changed "+phase);
    }
    same(lines.hidden,base,"Hidden changed the canvas");
    for (const phase of ["hideTop","hideBottom"]) {
      const expected = base.map((line,k) => line.map((v,y) =>
        (y < 160*scale)===(phase==="hideTop") ? v : lines.soft[k][y]));
      same(lines[phase],expected,"Changing one edge affected the other");
    }
    same(draw("soft",type),lines.soft,"Soft did not restore");
  }
  return result;
}

function measure({scale,frames,lines},actual,phase) {
  let samples=0, sum=0, peak=0, worst=null;
  for (const [pane,side] of [[1,"top"],[2,"bottom"],[3,"top"],[3,"bottom"]]) {
    const length = (frames[pane+side][3]+36)*scale;
    const start = side==="top" ? 0 : 320*scale-length;
    const reference = lines[phase][pane];
    assert.equal(reference.length,320*scale);
    for (let y=start; y<start+length; y++) {
      const web = actual[phase][pane][y];
      const error = Math.abs(reference[y]-web);
      samples++;
      sum+=error;
      if (error>peak) {
        peak=error;
        worst={pane,side,yPx:y,native:reference[y],web};
      }
    }
  }
  return {samples,sum,mean:+(sum/samples).toFixed(3),peak,worst};
}

const results = [];
assert.equal(fixtures.length,12);
for (const [device,scale] of [["mac",2],["iPad-A16",2],["iPhone-17",3]])
  for (const theme of ["light","dark"])
    for (const alternate of [true,false])
      assert(fixtures.some(f => f.device===device && f.scale===scale && f.theme===theme && f.alternate===alternate));
for (const engine of [chromium,firefox,webkit]) {
  const browser = await engine.launch();
  try {
    const cases=[];
    const faults=[];
    for (const scale of [2,3]) {
      const pages = [];
      for (const hasTouch of [false,true]) {
        const page = await browser.newPage({viewport:{width:352,height:320},deviceScaleFactor:scale,hasTouch});
        page.on("pageerror",e=>faults.push(e.message));
        await page.setContent('<!doctype html><body style="margin:0"></body>');
        pages.push(page);
      }
      for (const fixture of fixtures.filter(f => f.scale===scale)) {
        const {device,theme,alternate,frames,os} = fixture;
        const dark = theme==="dark";
        const outputs=[];
        for (const [index,page] of pages.entries()) {
          await page.emulateMedia({colorScheme:theme});
          outputs.push(await page.evaluate(exercise,{path,phases,frames,scale,dark,alternate,hasTouch:index===1}));
        }
        assert.deepEqual(outputs[0],outputs[1],"Explicit profile changed with input capability");
        const data={device,os,theme,alternate,scale};
        for (const type of device==="mac" ? ["desktop"] : ["desktop","touch"]) {
          const scores = data[type] = {};
          // macOS keeps an explicit soft effect when one edge is hidden.
          for (const phase of device==="mac" ? phases.slice(0,3) : phases) {
            const score = scores[phase]=measure(fixture,outputs[0][type],phase);
            const label = JSON.stringify({engine:engine.name(),device,theme,alternate,type,phase,score});
            if (phase==="hidden") assert.equal(score.peak,0,label);
            // Apply the Metal mean-error limits to both charts independently.
            // Track the hard divider separately from the wider fade.
            else if (device==="mac") assert(score.mean<2 && score.peak<=22,label);
            else if (type==="touch") {
              assert(score.mean<12 && score.peak<=(phase==="hard" ? 130 : 65),label);
              assert(score.sum<data.desktop[phase].sum,label);
            }
          }
        }
        cases.push(data);
      }
      for (const page of pages) await page.close();
    }
    assert.deepEqual(faults,[]);
    assert.equal(cases.length,12);
    results.push({browser:engine.name(),version:browser.version(),cases});
  } finally {await browser.close();}
}
console.log(JSON.stringify(results,null,2));
