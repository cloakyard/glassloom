// Playwright input, AX labels and 2x image checks against SwiftUI ContentUnavailableView.
import assert from "node:assert/strict";
import {readFile,readdir} from "node:fs/promises";
import {join} from "node:path";
import {chromium,firefox,webkit} from "playwright";
import sharp from "sharp";
import {withTouch} from "./inspect/contact.mjs";
import {tabKey} from "./tab-key.mjs";

const dir = process.argv[2], baseline = process.argv.includes("--baseline");
assert(dir,"Pass an extracted glassloom-web or build directory");
const modules = (await readdir(dir)).filter(s=>/^glassloom-[a-f0-9]{16}$/.test(s));
assert.equal(modules.length,1);
const native = JSON.parse(await readFile(new URL("../../evidence/verification/unavailable/swiftui.json",import.meta.url),"utf8"));
assert.equal(native.states.length,12);
const html = `<!doctype html><meta charset=utf-8><link rel=stylesheet href="/layout.css">
<style>
:root{color-scheme:light dark}
body{margin:0;color:CanvasText;background:Canvas;font:15px/1.267 system-ui}
input{display:block;height:44px;box-sizing:border-box}
h2{font:inherit;font-weight:600}
.gl-unavailable{height:376px;overflow:auto}
</style>
<section>
<input role="combobox" aria-label="Places" value="Lake">
<div role="listbox" id="matches" aria-label="Suggestions" hidden></div>
<div data-unavailable class="gl-unavailable" role="region" aria-labelledby="title" hidden>
<h2 id="title"></h2><p></p><button type="button" data-clear><span></span></button>
</div>
</section><input id="next" aria-label="Next">
`;

async function mount({text,lang}) {
  const {mountSearch,mountGlassButton} = await import("/index.mjs");
  document.documentElement.lang=lang;
  document.documentElement.dir=lang==="ar" ? "rtl" : "ltr";
  const form=document.querySelector("section"), input=form.querySelector("input");
  const panel=form.querySelector("[data-unavailable]"), [title,description,action]=panel.children;
  const next=document.querySelector("#next");
  title.textContent=text[0];
  description.textContent=text[1];
  action.firstElementChild.textContent=text[2];
  mountGlassButton(action);
  let n=0, result=false, redirect=false;
  const search=mountSearch(form,{
    matches:query=>!query || result ? [{id:1,name:"Lake"}] : [],
    onChange({query}) {
      if (!query) n++;
      if (redirect) next.focus();
    }
  });
  const state=()=>({
    focus:document.activeElement===input ? "editor" : document.activeElement===action ? "recovery" :
      document.activeElement===next ? "next" : "other",
    hidden:panel.hidden,query:input.value,calls:n
  });
  window.demo={state,refresh(hit,move) {
    result=hit;
    redirect=move;
    search.refresh();
    return state();
  }};
}

async function compare(page,reference,ax) {
  const {lang,dark,width,height,text,items,calls}=reference;
  assert.equal(calls,1);
  assert.deepEqual(items.slice(1).map(x=>x.label),text);
  assert.deepEqual(items.slice(1).map(x=>x.role),["AXStaticText","AXStaticText","AXButton"]);
  await page.setViewportSize({width,height:520});
  await page.emulateMedia({colorScheme:dark?"dark":"light",reducedMotion:"no-preference",contrast:"no-preference"});
  await page.goto("http://localhost/");
  await page.evaluate(mount,{text,lang});
  const panel=page.getByRole("region",{name:text[0],exact:true});
  const editor=page.getByRole("combobox");
  const action=panel.getByRole("button",{name:text[2],exact:true});
  assert(await panel.getByRole("heading",{name:text[0],exact:true}).isVisible());
  assert(await action.isVisible());
  if (ax) {
    const {nodes}=await ax.send("Accessibility.getFullAXTree");
    for (const [role,label] of [["region",text[0]],["heading",text[0]],["StaticText",text[1]],["button",text[2]]])
      assert(nodes.some(n=>!n.ignored && n.role?.value===role && n.name?.value===label),role+" "+label);
  }
  const frames=await panel.evaluate(root=>{
    const box=root.getBoundingClientRect();
    return Array.from(root.children,el=>{
      const b=el.getBoundingClientRect();
      return [b.x-box.x,b.y-box.y,b.width,b.height];
    });
  });
  const {data,info}=await sharp(await panel.screenshot()).removeAlpha().raw().toBuffer({resolveWithObject:true});
  assert.equal(info.width,width*2);
  assert.equal(info.height,height*2);
  // Count painted text pixels per row with at least 4.5:1 luminance contrast.
  const lum=i=>[.2126,.7152,.0722].reduce((a,c,j)=>{
    const t=data[i+j]/255;
    return a+c*(t<=.04045?t/12.92:((t+.055)/1.055)**2.4);
  },.05);
  const ink=frames.map(([x,y,w,h],index)=>{
    const left=Math.ceil(2*x),top=Math.ceil(2*y);
    const bg=index===2 ? lum(3*((top+Math.floor(h))*info.width+left+12)) : lum(0);
    let count=0;
    for(let j=top;j<2*(y+h);j++) for(let i=left;i<2*(x+w);i++){
      const ratio=lum(3*(j*info.width+i))/bg;
      if(Math.max(ratio,1/ratio)>=4.5) count++;
    }
    return count;
  });
  const offsets=frames.map(([x,y,w,h],i)=>{
    const [left,top,width,height]=items[i+1].frame;
    return [x+w/2-left-width/2,y+h/2-top-height/2].map(v=>+v.toFixed(2));
  });
  const state=()=>page.evaluate(()=>demo.state());
  const refresh=async(hit,move=false)=>{
    await page.evaluate(([a,b])=>demo.refresh(a,b),[hit,move]);
    await page.evaluate(()=>new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(resolve))));
    return state();
  };
  let lift=[];
  if(ax && lang==="en") {
    // The touch goes through the browser, including implicit capture.
    for(const reduced of [false,true]) {
      await page.emulateMedia({reducedMotion:reduced?"reduce":"no-preference"});
      await withTouch(page,async touch=>{
        const box=await action.boundingBox();
        await touch.start(box.x+box.width/2,box.y+box.height/2);
        await page.waitForFunction(reduced=>{
          const {style}=document.querySelector("button span");
          return +style.getPropertyValue("--gl-pressure")>.9 &&
            (reduced || +style.getPropertyValue("--gl-scale")>1.05);
        },reduced);
        const delta=await action.evaluate(b=>b.firstElementChild.getBoundingClientRect().width-b.getBoundingClientRect().width);
        assert(reduced ? delta===0 : delta>0);
        lift.push(+delta.toFixed(2));
        await touch.cancel();
        await page.waitForFunction(()=>{
          const {style}=document.querySelector("button span");
          return !style.getPropertyValue("--gl-pressure") && !style.getPropertyValue("--gl-scale");
        });
        assert.equal((await state()).calls,0);
      });
    }
    await page.emulateMedia({reducedMotion:"no-preference"});
  }
  const box=await action.boundingBox();
  for(const edge of [1,width-1]) {
    await page.mouse.move(box.x+box.width/2,box.y+box.height/2);
    await page.mouse.down();
    await page.mouse.move(edge,box.y+box.height/2);
    await page.mouse.up();
    assert.equal((await state()).calls,0);
  }
  await editor.focus();
  const tab=await tabKey(page);
  await page.keyboard.press(tab);
  assert.equal((await state()).focus,"recovery");
  await page.keyboard.down("Space");
  await page.waitForFunction(()=>+document.querySelector("button span").style.getPropertyValue("--gl-pressure")>.4);
  assert.equal((await state()).calls,0);
  await page.keyboard.up("Space");
  assert.deepEqual(await state(),{focus:"editor",hidden:true,query:"",calls:1});
  assert.equal(await panel.count(),0);
  await editor.fill("Lake");
  await action.focus();
  assert.equal((await refresh(false)).focus,"recovery");
  const restored=(await refresh(true)).focus;
  await refresh(false);
  await action.focus();
  assert.equal((await refresh(true,true)).focus,"next");
  await refresh(false);
  await page.getByLabel("Next").focus();
  assert.equal((await refresh(true)).focus,"next");
  await refresh(false);
  await action.evaluate(b=>{ b.disabled=true; b.click(); b.disabled=false; });
  assert.equal((await state()).calls,1);
  await page.emulateMedia({reducedMotion:"reduce",contrast:"more"});
  await page.evaluate(()=>{
    document.body.style.fontSize="30px";
    const title=document.querySelector("h2");
    title.append(" ",document.createElement("bdi"));
    title.lastChild.dataset.query="";
    const panel=title.parentElement;
    panel.style.height="142px";
    panel.scrollTop=0;
  });
  const query="Meer".repeat(16)+" <b>Lake</b>";
  await editor.fill(query);
  assert.equal(await page.locator("bdi").textContent(),query);
  assert.equal(await page.locator("bdi *").count(),0);
  const overflow=await panelGeometry(page);
  await page.getByRole("button",{name:text[2]}).tap();
  assert.deepEqual(await state(),{focus:"editor",hidden:true,query:"",calls:2});
  const result={lang,width,dark,frames,offsets,ink,tab,lift,restored,...overflow};
  if(!baseline) {
    assert.equal(restored,"editor");
    assert(overflow.top>=0 && overflow.extra<=1,JSON.stringify(result));
    assert(ink.every(n=>n>60),JSON.stringify(result));
    assert(offsets.every(([x,y])=>Math.abs(x)<1 && Math.abs(y)<6),JSON.stringify(result));
    for(const i of [0,1]) assert(Math.abs(frames[i][3]-items[i+1].frame[3])<=1);
    assert(frames[2][2]>=44 && frames[2][3]>=44);
  }
  return result;
}

async function panelGeometry(page) {
  return page.locator("[data-unavailable]").evaluate(root=>({
    top:root.firstElementChild.getBoundingClientRect().top-root.getBoundingClientRect().top,
    extra:root.scrollWidth-root.clientWidth
  }));
}

for (const engine of [webkit,chromium,firefox]) {
  const browser=await engine.launch();
  try {
    const page=await browser.newPage({deviceScaleFactor:2,hasTouch:true});
    page.setDefaultTimeout(4000);
    const ax=engine===chromium ? await page.context().newCDPSession(page) : null;
    await page.route("http://localhost/**",route=>{
      const path=new URL(route.request().url()).pathname;
      return route.fulfill(path==="/" ? {contentType:"text/html",body:html} : {path:join(dir,modules[0],path)});
    });
    for (const reference of native.states) {
      const row=await compare(page,reference,ax);
      console.log(JSON.stringify({engine:engine.name(),version:browser.version(),module:modules[0],...row}));
    }
  } finally { await browser.close(); }
}
