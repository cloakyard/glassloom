// Compare the production virtualizer with an independent SwiftUI reference.
// --baseline preserves lost focus and clipped edits as observations.
import assert from "node:assert/strict";
import {readFile} from "node:fs/promises";
import {join,resolve} from "node:path";
import {fileURLToPath} from "node:url";
import {build} from "esbuild";
import sharp from "sharp";
import {chromium,firefox,webkit} from "playwright";

const baseline = process.argv.includes("--baseline");
const [dir,reference] = process.argv.slice(2).filter(s=>s!=="--baseline");
const modules = dir ? resolve(dir) : fileURLToPath(new URL("../../ports/web",import.meta.url));
const native = reference ? resolve(reference) :
  fileURLToPath(new URL("../../evidence/verification/lazy-grid/swiftui",import.meta.url));
const {outputFiles} = await build({entryPoints:[join(modules,"collections.mjs")],bundle:true,write:false,format:"esm"});
const src = "data:text/javascript;base64,"+Buffer.from(outputFiles[0].contents).toString("base64");
const frame = page=>page.evaluate(()=>new Promise(done=>requestAnimationFrame(()=>requestAnimationFrame(done))));
const raw = async image => sharp(image).removeAlpha().raw().toBuffer({resolveWithObject:true});
async function compare(page,key) {
  const [actual,expected] = await Promise.all([
    page.screenshot().then(raw),raw(join(native,key+".png"))
  ]);
  for (const k of ["width","height","channels"]) assert.equal(actual.info[k],expected.info[k]);
  let max = 0, different = 0;
  for (let i=0;i<actual.data.length;i++) {
    const error = Math.abs(actual.data[i]-expected.data[i]);
    if (error) different++;
    if (error>max) max=error;
  }
  assert(max<=1,key+" pixel error "+max+" over "+different+" channels");
  return {max,different};
}

async function mount(page,axis,dir) {
  await page.setContent(`<!doctype html><html dir="${dir}"><body><main tabindex="-1" aria-label="Records"></main></body></html>`);
  await page.addStyleTag({path:join(modules,"layout.css")});
  await page.addStyleTag({content:`
    :root{color-scheme:light dark}
    body{margin:0;background:light-dark(white,#1e1e1e)}
    main{scrollbar-width:none;outline:none}
    .gl-tracks > div > input{position:absolute;inset:0;margin:auto;width:100%;height:24px;box-sizing:border-box}
    button{border:0;padding:0;appearance:none}`});
  await page.evaluate(async ({axis,src})=>{
    const {mountLazyCollection,mountLazyPicker} = await import(src);
    const horizontal = axis==="horizontal";
    const root = document.querySelector("main");
    const id = i=>"tile / "+i;
    const items = Array.from({length:10000},(_,index)=>({id:id(index)}));
    const width = horizontal?44:88, height = horizontal?88:44;
    const resize = (lanes,length=200)=>{
      const across = lanes*96-8;
      root.style.width = (horizontal?length:across)+"px";
      root.style.height = (horizontal?across:length)+"px";
    };
    function install(mode) {
      window.owner?.destroy();
      window.hits = [];
      resize(4,mode==="paint"?408:200);
      const options = {items:mode==="paint"?items.slice(0,15):items,
        cellWidth:width,cellHeight:height,axis,gap:8,lanes:"auto",
        create(item,i) {
          const node = document.createElement(mode==="paint"?"button":"div");
          if (mode==="paint") {
            node.style.background = "rgb("+(30+12*i)+",120,"+(220-11*i)+")";
            node.ariaLabel = item.id;
            node.onclick = ()=>hits.push(item.id);
          } else if (mode==="edit" && (i===12||i===13)) {
            const input = node.appendChild(document.createElement("input"));
            input.ariaLabel = i===12?"Name":"City";
            if (i===12) input.oninput = ()=>resize(input.value?2:4);
          } else if (mode==="picker") node.textContent=item.id;
          return node;
        }};
      window.owner = mode==="picker"?mountLazyPicker(root,{...options,selection:id(12)}):mountLazyCollection(root,options);
      window.reader = owner.reader || owner;
    }
    Object.assign(window,{install,resizeGrid:resize,root,id,items});
    window.testResize = async () => {
      owner.destroy();
      const frame=()=>new Promise(done=>requestAnimationFrame(()=>requestAnimationFrame(done)));
      const shadow = document.body.appendChild(document.createElement("div")).attachShadow({mode:"open"});
      for (const sheet of document.querySelectorAll("style")) shadow.append(sheet.cloneNode(true));
      shadow.append(root);
      resize(4);
      const bar=shadow.appendChild(document.createElement("div"));
      bar.style.cssText="position:absolute;top:0;left:0;width:0;height:0";
      let patches=0, created=0;
      const list = mountLazyCollection(root,{items,cellWidth:width,cellHeight:height,axis,gap:8,lanes:"auto",startBar:bar,
        create(){created++;return document.createElement("input")},
        patch(node,item){patches++;node.value=item.id}});
      const editor=list.get(id(1));
      editor.focus({preventScroll:true});
      editor.value="unsaved";
      editor.setSelectionRange(1,5,"backward");
      created=patches=0;
      const steps=[];
      for (const lanes of [2,3,4,2,4]) {
        resize(lanes);
        await frame();
        if (list.visibleRange.lanes!==lanes) throw Error("Missed grid resize");
        steps.push([created,patches,shadow.activeElement===editor,editor.value,
          editor.selectionStart,editor.selectionEnd,editor.selectionDirection]);
      }
      const geometry=[];
      for (const [size,inset] of [[52,0],[52,12],[44,0]]) {
        bar.style[horizontal?"width":"height"]=inset+"px";
        list.setCellSize(size);
        await frame();
        const box = editor.getBoundingClientRect();
        geometry.push([shadow.activeElement===editor,editor.value,editor.selectionStart,editor.selectionEnd,
          horizontal?box.width:box.height, horizontal?(document.dir==="rtl"?innerWidth-box.right:box.left):box.top]);
      }
      const far=list.get(id(13));
      far.focus({preventScroll:true});
      resize(4,96);
      await frame();
      const kept = far===shadow.activeElement && far===list.get(id(13));
      list.scrollTo(id(9800),"center");
      const jumped = shadow.activeElement===root && !!list.get(id(9800)) && !list.get(id(13));
      list.destroy();
      return {steps,geometry,kept,jumped};
    };
  },{src,axis});
}
async function paint(page,axis,dir,scheme) {
  await page.evaluate(()=>install("paint"));
  const captures=[];
  for (const lanes of [4,2,3,4]) {
    await page.evaluate(lanes=>{document.activeElement.blur();resizeGrid(lanes,408)},lanes);
    await frame(page);
    const key = [axis,lanes,dir,scheme].join("-");
    const image = await compare(page,key);
    assert.equal(await page.getByRole("button").count(),15);
    const points = await page.evaluate(()=>[...root.querySelectorAll("button")].map(e=>{
      const {x,y,width,height}=e.getBoundingClientRect();
      return [x+width/2,y+height/2];
    }));
    // Route to the two ends and across a track boundary in both directions.
    const indices = [0,lanes-1,lanes,14];
    for (const i of indices) {
      if (scheme==="dark") await page.touchscreen.tap(...points[i]);
      else await page.mouse.click(...points[i]);
    }
    assert.deepEqual(await page.evaluate(()=>hits.splice(0)),indices.map(i=>"tile / "+i));
    captures.push({lanes,...image,hits:indices});
  }
  return captures;
}
async function edit(page,axis,dir) {
  const expected=JSON.parse(await readFile(join(native,axis+".json"),"utf8"));
  await page.evaluate(()=>install("edit"));
  const observations=[];
  for (const {step,controls,appFocus} of expected.states) {
    if (step==="focus-first") await page.getByRole("textbox",{name:"Name"}).focus();
    if (step==="type-first") await page.keyboard.press("a");
    if (step==="tab") await page.keyboard.press("Tab");
    if (step==="type-second") await page.keyboard.press("b");
    if (step==="backtab") await page.keyboard.press("Shift+Tab");
    await frame(page);
    const state=await page.evaluate(()=>{
      const nodes = [...root.querySelectorAll("input")];
      return {focus:nodes.indexOf(document.activeElement),range:reader.visibleRange,
        fields:nodes.map(e=>{
          const {x,y,width,height}=e.getBoundingClientRect();
          return [e.ariaLabel,e.value,[document.dir==="rtl"?innerWidth-x-width:x,y,width,height]];
        })};
    });
    observations.push({step,...state});
    if (baseline && !state.fields.length) break;
    assert.deepEqual(state.fields,controls.map(c=>[c.name,c.value,c.bounds]),step+" "+axis+" "+dir);
    assert.equal(state.focus,appFocus);
    for (const c of controls) {
      assert.equal(c.role,"AXTextField");
      assert.equal(await page.getByRole("textbox",{name:c.name,exact:true}).count(),1);
    }
  }
  return observations;
}
async function picker(page,axis) {
  await page.evaluate(()=>{install("picker"); root.focus();resizeGrid(2)});
  await frame(page);
  const snap=()=>page.evaluate(()=>{
    const active = document.getElementById(root.getAttribute("aria-activedescendant"));
    return [document.activeElement===root,owner.selection,active?.ariaPosInSet??null,
      active?.ariaSetSize??null,active?.ariaSelected??null,reader.visibleRange.lanes];
  });
  const narrow = await snap();
  if (!baseline) assert.deepEqual(narrow,[true,"tile / 12","13","10000","true",2]);
  await page.keyboard.press("End");
  assert.deepEqual(await snap(),[true,"tile / 9999","10000","10000","true",2]);
  await page.keyboard.press("Home");
  assert.deepEqual(await snap(),[true,"tile / 0","1","10000","true",2]);
  await page.keyboard.press(axis==="vertical"?"ArrowDown":await page.evaluate(()=>document.dir==="rtl")?"ArrowLeft":"ArrowRight");
  assert.deepEqual(await snap(),[true,"tile / 2","3","10000","true",2]);
  return narrow;
}

const results=[];
for (const engine of [chromium,webkit,firefox]) {
  const browser=await engine.launch();
  try {
    for (const axis of ["vertical","horizontal"]) for (const dir of ["ltr","rtl"]) {
      const page = await browser.newPage({viewport:axis==="vertical"?{width:376,height:408}:{width:408,height:376},
        deviceScaleFactor:2,hasTouch:true});
      page.setDefaultTimeout(5000);
      const row={engine:engine.name(),version:browser.version(),axis,dir};
      for (const colorScheme of ["light","dark"]) {
        await page.emulateMedia({colorScheme,reducedMotion:colorScheme==="light"?"no-preference":"reduce"});
        await mount(page,axis,dir);
        row[colorScheme] = await paint(page,axis,dir,colorScheme);
      }
      row.edits = await edit(page,axis,dir);
      row.picker = await picker(page,axis);
      row.resize = await page.evaluate(()=>testResize());
      if (!baseline) {
        assert.deepEqual(row.resize.steps,[0,4,8,8,16].map(n=>[n,n,true,"unsaved",1,5,"backward"]));
        assert.deepEqual(row.resize.geometry,[[52,0],[52,12],[44,0]].map(d=>[true,"unsaved",1,5,...d]));
        assert(row.resize.kept && row.resize.jumped);
      }
      assert.deepEqual((await page.pageErrors()).map(e=>e.message),[]);
      results.push(row);
      await page.close();
    }
  } finally {await browser.close()}
}
console.log(JSON.stringify(results,null,2));
