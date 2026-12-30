// Check painted action edges independently of the full hit slots.
import assert from "node:assert/strict";
import {basename,join} from "node:path";
import {chromium,firefox,webkit} from "playwright";
import sharp from "sharp";
import {withTouch} from "./inspect/contact.mjs";
import {tabKey} from "./tab-key.mjs";

const folder = process.argv[2];
assert(folder,"Pass the versioned Web module directory");
const colors = {Pin:[0,91,175],Later:[112,71,175],Flag:[181,34,52]};

async function ink(page,side,labels) {
  const {data,info:{width,height}} = await sharp(await page.screenshot()).removeAlpha().raw().toBuffer({resolveWithObject:true});
  const results = [];
  for (const label of labels) {
    const tint = colors[label];
    let left=width,right=0,top=height,bottom=0,count=0;
    for (let y=0;y<height;y++) for (let x=0;x<width;x++) {
      const i=(y*width+x)*3;
      if (tint.every((c,k)=>Math.abs(data[i+k]-c)<=5)) {
        left=Math.min(x,left); right=Math.max(x+1,right);
        top=Math.min(y,top); bottom=Math.max(y+1,bottom);
        count++;
      }
    }
    const edge = side==="left" ? left/2 : (width-right)/2;
    const shape=[edge,top/2,(right-left)/2,(bottom-top)/2];
    const expected=[label==="Flag"?75.375:10,5,label==="Pin"?43:55.375,80];
    assert(shape.every((v,k)=>Math.abs(v-expected[k])<=1),JSON.stringify({label,shape,expected}));
    const coverage=count/((right-left)*(bottom-top));
    assert(coverage>.82 && coverage<.98,JSON.stringify({label,coverage}));
    results.push({label,shape,coverage:+coverage.toFixed(4)});
  }
  return results;
}

for (const engine of [chromium,firefox,webkit]) {
  const browser=await engine.launch();
  try {
    for (const dir of ["ltr","rtl"]) for (const colorScheme of ["light","dark"]) {
      const page=await browser.newPage({viewport:{width:402,height:150},deviceScaleFactor:2,hasTouch:true,
        colorScheme,reducedMotion:colorScheme==="dark"?"reduce":"no-preference"});
      const tab=await tabKey(page);
      await page.route("http://localhost/**",route=>{
        const path=new URL(route.request().url()).pathname;
        return path==="/" ? route.fulfill({contentType:"text/html",body:`<!doctype html>
          <html dir="${dir}"><link rel="stylesheet" href="presentation.css">
          <style>:root{color-scheme:light dark}body{margin:0}.gl-swipe > button{width:100%;height:90px}</style>
          <div class="gl-swipe"><button>Message</button></div>`}) : route.fulfill({path:join(folder,path)});
      });
      await page.goto("http://localhost/");
      await page.evaluate(async colors=>{
        const {mountSwipeActions}=await import("/swipe.mjs");
        const button=document.querySelector("button");
        window.calls=[];
        const action=label=>({label,color:"rgb("+colors[label]+")",run:()=>calls.push(label)});
        const options={button,activate:()=>calls.push("read"),leading:[action("Pin")],
          trailing:[action("Later"),action("Flag")]};
        for (const width of [0,-2,Infinity,NaN,{leading:10},{leading:0,trailing:90}]) {
          try { mountSwipeActions(button.parentElement,{...options,actionWidth:width}); }
          catch(e) { if (e instanceof RangeError) continue; throw e; }
          throw Error("Invalid width accepted");
        }
        window.row=mountSwipeActions(button.parentElement,{...options,actionWidth:{leading:63,trailing:70.375}});
        button.focus();
      },colors);
      const face=page.getByRole("button",{name:"Message"});
      const expected=[];
      for (const leading of [false,true]) {
        const side=leading===(dir==="ltr")?"left":"right";
        const key=side==="left"?"ArrowLeft":"ArrowRight";
        const labels=leading?["Pin"]:["Later","Flag"];
        const open=async()=>{
          await page.keyboard.press(key);
          await page.evaluate(()=>Promise.all(document.getAnimations().map(a=>a.finished)));
          assert.equal(await face.getAttribute("aria-expanded"),"true");
          assert.deepEqual(await page.getByRole("button").allTextContents(),["Message",...labels]);
        };
        await open();
        const painted=await ink(page,side,labels);
        for (const label of labels) {
          await page.keyboard.press(tab);
          const action=page.getByRole("button",{name:label});
          const box=await action.boundingBox();
          assert(box.width>=44 && box.height>=44);
          assert(await action.evaluate(el=>el===document.activeElement &&
            getComputedStyle(el,"::before").boxShadow!=="none"));
        }
        await page.keyboard.press("Enter");
        expected.push(labels.at(-1));
        assert(await face.evaluate(el=>el===document.activeElement));
        assert.deepEqual(await page.getByRole("button").allTextContents(),["Message"]);
        await open();
        // The transparent gutter at the outer edge is part of the hit target.
        await page.mouse.click(side==="left"?2:400,45);
        expected.push(labels[0]);
        assert.deepEqual(await page.evaluate(()=>calls),expected);
        assert.equal(await face.getAttribute("aria-expanded"),"false");
        assert(await face.evaluate(el=>el===document.activeElement));
        let cancelled;
        if (engine===chromium) {
          await open();
          const inner = page.getByRole("button",{name:labels.at(-1)});
          const hit=await inner.boundingBox();
          await withTouch(page,async touch=>{
            await touch.start(hit.x+hit.width/2,45);
            assert(await inner.evaluate(el=>document.activeElement===el),"touch must focus on press");
            assert.deepEqual(await page.evaluate(()=>calls),expected);
            await touch.cancel();
          });
          assert.deepEqual(await page.evaluate(()=>calls),expected);
          assert.equal(await face.getAttribute("aria-expanded"),"true");
          await page.keyboard.press("Escape");
          assert(await face.evaluate(el=>el===document.activeElement));
          cancelled=true;
        }
        console.log(JSON.stringify({module:basename(folder),engine:engine.name(),version:browser.version(),
          dir,colorScheme,side,painted,cancelled,calls:expected.slice(-2)}));
      }
      // At 200% text, Archive used to wrap onto a clipped second line.
      // Resize the open row with keyboard focus still on that command.
      await page.evaluate(async()=>{
        const button=document.querySelector("button");
        document.documentElement.style.fontSize="200%";
        row.reveal("trailing");
        if (document.querySelector(".gl-swipe-actions").offsetWidth!==141) throw Error("Explicit size changed");
        row.destroy();
        const {mountSwipeActions}=await import("/swipe.mjs");
        const action=label=>({label,color:"red",run:()=>calls.push(label)});
        window.row=mountSwipeActions(button.parentElement,{button,trailing:[action("Archive"),action("Later")]});
        row.reveal("trailing");
      });
      const archive=page.getByRole("button",{name:"Archive"});
      await archive.focus();
      for (const [width,slot] of [[402,120],[268,107]]) {
        await page.setViewportSize({width,height:150});
        await page.waitForFunction(n=>document.activeElement.offsetWidth===n,slot);
        assert(await archive.evaluate(el=>{
          const label=document.createRange();
          label.selectNodeContents(el);
          return el===document.activeElement && label.getClientRects().length===1;
        }));
      }
      await page.keyboard.press("Enter");
      assert.deepEqual(await page.evaluate(()=>calls),[...expected,"Archive"]);
      await page.close();
    }
  } finally { await browser.close(); }
}
