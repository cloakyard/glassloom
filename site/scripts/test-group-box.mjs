// Paired geometry, press, keyboard and AX replay of GroupBoxStudy.swift.
import assert from "node:assert/strict";
import {readFile} from "node:fs/promises";
import {join, resolve} from "node:path";
import {fileURLToPath} from "node:url";
import {chromium, webkit, firefox} from "playwright";
import sharp from "sharp";
import {tabKey} from "./tab-key.mjs";

const baseline = process.argv.includes("--baseline");
const [moduleDir,nativeDir] = process.argv.slice(2).filter(x=>x!=="--baseline");
const layout = moduleDir ? join(moduleDir,"layout.css") : fileURLToPath(new URL("../../ports/web/layout.css",import.meta.url));
const native = nativeDir ? resolve(nativeDir) : fileURLToPath(new URL("../../evidence/verification/group-box/swiftui",import.meta.url));
const reference = async name => JSON.parse(await readFile(join(native,name+".json"),"utf8"));
const tree = await reference("tree");
const fields = await reference("fields");
const actions = await reference("actions");
const buttons = tree.filter(row=>row.role==="AXButton");
const titles = buttons.map(row=>row.name);
assert.deepEqual(actions,["Save","Send"]);
assert.equal(buttons.filter(row=>row.press===0).length,2);
const png = image => sharp(image).removeAlpha().raw().toBuffer();
const round = n => +n.toFixed(3);
const delta = (a,b) => Math.max(...a.map((v,i)=>Math.abs(v-b[i])));
const bounds = el => {
  const {x,y,width,height}=el.getBoundingClientRect();
  return [x,y,width,height];
};

async function mount(page,edit=false) {
  const contents = edit ? `
    <fieldset class="gl-box"><legend class="gl-box-title">Destination</legend>
      <div class="gl-box-body"><input aria-label="Name"></div></fieldset>
    <fieldset class="gl-box" aria-label="Location">
      <div class="gl-box-body"><input aria-label="City"></div></fieldset>` : `
    <fieldset class="gl-box"><legend class="gl-box-title"><span class="tile"></span></legend>
      <div class="gl-box-body">
        <fieldset class="gl-box"><legend class="gl-box-title"><span class="tile inner"></span></legend>
          <div class="gl-box-body"><span class="tile first" data-hit="tile-2"></span></div>
        </fieldset>
      </div>
    </fieldset>
    <fieldset class="gl-box" aria-label="Location">
      <div class="gl-box-body"><span class="tile last" data-hit="tile-3"></span></div>
    </fieldset>`;
  await page.setContent(`<!doctype html><html lang="en"><style>
    :root {color-scheme:light dark;background:light-dark(#f6f6f6,#202020)}
    body {margin:24px; font:13px/16px system-ui;}
    main {display:flex;flex-direction:column;gap:16px;width:372px}
    input {box-sizing:border-box;display:block;width:100%;height:24px}
    .tile {display:block;width:76px;height:14px;background:#e54441}
    .inner {width:48px;height:12px;background:#20a160}
    .first,.last {width:60px;height:44px;background:#2e6ee0}
    .last {margin-inline-start:auto;background:#ab40bb}
  </style><main>${contents}
  <div class="gl-control-group" role="group" aria-label="Actions" data-gl-inline>
    <button>Save</button><button disabled>Edit</button><button>Send</button>
  </div></main>`);
  await page.addStyleTag({path:layout});
  await page.evaluate(()=>{
    window.hits=[];
    for(const node of document.querySelectorAll("button,[data-hit]")) {
      node.addEventListener("click",()=>hits.push(node.dataset.hit ?? node.textContent));
    }
  });
}

async function appearance(page,theme) {
  const study = await reference(theme);
  assert(study.keyWindow && study.scale===2);
  await mount(page);
  const frames=[];
  let start;
  for(const state of ["wide","compact","rtl","restored"]) {
    const small=state==="compact" || state==="rtl";
    await page.locator("main").evaluate((main,{small,state})=>{
      main.style.width=small?"214px":"372px";
      main.dir=state==="rtl"?"rtl":"ltr";
    },{small,state});
    const actual=await png(await page.screenshot());
    const expected=await png(join(native,theme+"-"+state+".png"));
    assert.equal(actual.length,expected.length);
    if(state==="wide") start=actual;
    if(!baseline) {
      const painted=await page.locator(".tile").evaluateAll(nodes=>nodes.map(n=>{
        const {x,y,width,height}=n.getBoundingClientRect();
        return [x,y,width,height];
      }));
      const right=small?238:396,rtl=state==="rtl";
      assert.deepEqual(painted,[
        [rtl?right-86:34,24,76,14],[rtl?right-63:39,46,48,12],
        [rtl?right-70:34,66,60,44],[rtl?29:right-65,141,60,44]]);
    }
    if(state==="restored") assert(start.equals(actual),"Reflow changed restored pixels");
    // Keep text rasterization separate. Compare both box fills, the four
    // color markers, gaps and corner silhouettes up to the last box edge.
    let sum=0, changed=0;
    const count=840*380;
    for(let i=0; i<count; i++) {
      let peak=0;
      for(let c=i*3; c<i*3+3; c++) {
        const d=Math.abs(actual[c]-expected[c]);
        peak=Math.max(peak,d);
        sum+=d;
      }
      changed+=peak>2;
    }
    const main=page.locator("main");
    const cols=await Promise.all(titles.map(title=>main.getByRole("button",{name:title}).evaluate(bounds)));
    const error=Math.max(...cols.map((b,i)=>{
      const [x,,w,h]=buttons[i].bounds;
      return delta(b,[state==="rtl"?24+214-(x-24)-w:x,206,w,h]);
    }));
    const row={state,mean:round(sum/(3*count)),changed,buttonError:round(error)};
    frames.push(row);
    if(!baseline) {
      assert(sum/(3*count)<0.5 && changed<500,JSON.stringify(row));
      assert(error<=(process.platform==="darwin"?2:16),JSON.stringify(row));
    }
    const right=small?203:361;
    await page.mouse.click(state==="rtl"?right:64,88);
    await page.mouse.click(state==="rtl"?64:right,163);
  }
  const presses=[];
  for(const x of [50,101,153]) {
    await page.mouse.move(x,218);
    await page.mouse.down();
    const held=await png(await page.screenshot());
    const nativeHeld=await png(join(native,theme+"-hold-"+x+".png"));
    const read=(img,x)=>img[(420*840+2*x)*3];
    presses.push([read(nativeHeld,x),read(held,x)]);
    await page.mouse.up();
    await page.mouse.move(0,0);
  }
  const hits=await page.evaluate(()=>window.hits);
  if(!baseline) {
    assert.deepEqual(hits,study.hits);
    const released=await png(join(native,theme+"-released.png"));
    assert(released.equals(await png(join(native,theme+"-restored.png"))),"Native release changed pixels");
    assert(presses.every(([a,b])=>Math.abs(a-b)<=2),JSON.stringify(presses));
    assert(start.equals(await png(await page.screenshot())),"Release changed resting pixels");
  }
  return {frames,presses,hits};
}

async function edits(page) {
  await mount(page,true);
  const inputs=page.getByRole("textbox");
  const groups=[tree.find(n=>n.role==="AXHeading").name,...tree.filter(n=>n.role==="AXGroup" && n.name).map(n=>n.name)];
  for(const label of groups) assert.equal(await page.getByRole("group",{name:label,exact:true}).count(),1,label);
  const rowNames=await page.getByRole("button").allTextContents();
  assert.deepEqual(rowNames,titles);
  const states=[];
  for(const state of fields.states) {
    if(state.step==="focus-first") await inputs.first().focus();
    else if(state.step==="type-first") await page.keyboard.press("a");
    else if(state.step==="tab") await page.keyboard.press("Tab");
    else if(state.step==="type-second") await page.keyboard.press("b");
    else if(state.step==="backtab") await page.keyboard.press("Shift+Tab");
    const active=await inputs.evaluateAll(nodes=>nodes.indexOf(document.activeElement));
    assert.equal(active,state.appFocus);
    const errors=[];
    for(const [i,ref] of state.controls.entries()){
      const node=inputs.nth(i);
      assert.equal(await node.inputValue(),ref.value);
      assert.equal(await node.getAttribute("aria-label"),ref.name);
      assert.equal(await node.isEnabled(),ref.enabled);
      errors.push(round(delta(await node.evaluate(bounds),ref.bounds)));
    }
    if(!baseline) assert(Math.max(...errors)<=1,JSON.stringify({step:state.step,errors}));
    states.push({step:state.step,active,errors});
  }
  const tab=await tabKey(page);
  await inputs.last().focus();
  for(const action of actions) {
    await page.keyboard.press(tab);
    const control=page.getByRole("button",{name:action});
    assert(await control.evaluate(el=>el.matches(":focus-visible")),"Expected keyboard focus on "+action);
    await page.keyboard.press("Space");
  }
  assert.deepEqual(await page.evaluate(()=>hits),actions);
  let ax;
  if(page.context().browser().browserType().name()==="chromium") {
    const session=await page.context().newCDPSession(page);
    const {nodes}=await session.send("Accessibility.getFullAXTree");
    ax=nodes.filter(n=>!n.ignored && ["button","group","textbox"].includes(n.role.value))
      .map(n=>[n.role.value,n.name.value,!n.properties.some(p=>p.name==="disabled" && p.value.value)] );
    assert.deepEqual(ax.filter(n=>n[0]==="button"),buttons.map(b=>["button",b.name,b.enabled]));
    assert.deepEqual(ax.filter(n=>n[0]==="group").map(n=>n[1]),groups);
    assert.deepEqual(ax.filter(n=>n[0]==="textbox").map(n=>n[1]),["Name","City"]);
    await session.detach();
  }
  const drafts=await page.evaluate(async()=>{
    const main=document.querySelector("main"),input=main.querySelector("input");
    input.focus();
    input.select();
    const before=[input.selectionStart,input.selectionEnd];
    const widths=[];
    for(const w of [214,160,372]) {
      main.style.width=w+"px";
      main.dir=w===214?"rtl":"ltr";
      main.style.fontSize=w===372?"13px":"26px";
      main.querySelector("legend").textContent=w===372?"Destination":"Reisevorbereitungsinformationen";
      await new Promise(requestAnimationFrame);
      widths.push(main.scrollWidth-main.clientWidth);
    }
    const selected=document.activeElement===input && input.value==="a" &&
      before[0]===input.selectionStart && before[1]===input.selectionEnd;
    main.querySelector("fieldset").disabled=true;
    return {widths,selected,disabled:input.matches(":disabled")};
  });
  if(!baseline) assert.deepEqual(drafts,{widths:[0,0,0],selected:true,disabled:true});
  return {groups,states,actions,drafts,ax};
}

async function touch(page) {
  await mount(page,true);
  const data=[];
  const coarse=await page.evaluate(()=>matchMedia("(any-pointer: coarse)").matches);
  for(const size of [13,26]) for(const dir of ["ltr","rtl"]) {
    await page.evaluate(({dir,size})=>{
      const main=document.querySelector("main");
      main.style.width="214px";
      main.dir=dir;
      main.style.fontSize=size+"px";
    },{dir,size});
    for(const title of titles) {
      const button=page.getByRole("button",{name:title});
      const [x,y,w,h]=await button.evaluate(bounds);
      if(!baseline && coarse) {
        assert(w>=44 && h>=44,title);
      }
      await page.touchscreen.tap(x+w/2,y+h/2);
      data.push([size,dir,title,round(w),round(h)]);
    }
  }
  if(!baseline) assert.deepEqual(await page.evaluate(()=>hits),Array(4).fill(actions).flat());
  return {coarse,data};
}
const results={};
for(const engine of [chromium,webkit,firefox]){
  const browser=await engine.launch();
  const result=results[engine.name()]={version:browser.version()};
  const problems=[];
  try {
    for(const colorScheme of ["light","dark"]) {
      const page=await browser.newPage({viewport:{width:420,height:288},deviceScaleFactor:2,colorScheme,
        reducedMotion:colorScheme==="light"?"no-preference":"reduce"});
      page.on("pageerror",err=>problems.push(err.message));
      result[colorScheme]=await appearance(page,colorScheme);
      result[colorScheme].fields=await edits(page);
      await page.close();
    }
    const mobile=await browser.newPage({viewport:{width:390,height:844},deviceScaleFactor:2,hasTouch:true});
    mobile.on("pageerror",err=>problems.push(err.message));
    result.touch=await touch(mobile);
    assert.deepEqual(problems,[]);
    await mobile.close();
  } finally {await browser.close()}
}
console.log(JSON.stringify(results,null,2));
