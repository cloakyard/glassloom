// Measure the actual landscape behind each visible line in the extracted app.
// Leave the glass layers out of this check so their renderer cannot change the sample.
import assert from "node:assert/strict";
import {join,resolve} from "node:path";
import {chromium} from "playwright";
import sharp from "sharp";
import {disableGlassAPIs} from "./opaque-rendering.mjs";

const folder = resolve(process.argv[2]);
const baseline = process.argv[3] === "--baseline";
const browser = await chromium.launch();
const linear = Array.from({length:256},(_,i)=>i<=10 ? i/3294.6 : ((i/255+.055)/1.055)**2.4);
const results = [];
try {
  const page = await browser.newPage({hasTouch:true,deviceScaleFactor:1});
  await page.addInitScript(disableGlassAPIs);
  await page.route("http://localhost/**",route=>route.fulfill({path:join(folder,new URL(route.request().url()).pathname)}));
  for (const [width,height] of [[320,568],[402,874],[820,1180],[844,390]]) {
    await page.setViewportSize({width,height});
    for (const colorScheme of ["light","dark"]) {
      await page.emulateMedia({colorScheme});
      await page.goto("http://localhost/explore.html");
      await page.waitForSelector("#coast[data-renderer] .bar:not([inert])");
      for (const root of [16,32]) {
        const samples = await page.evaluate(async root=>{
          document.documentElement.style.fontSize = root+"px";
          await new Promise(done=>requestAnimationFrame(()=>requestAnimationFrame(done)));
          const story = document.querySelector(".reading") ?? document.querySelector(".story");
          const clip = story.getBoundingClientRect();
          if (story.clientWidth+1 < story.scrollWidth) throw Error("Story overflows");
          return ["small","h1","p"].map(tag=>{
            const el = story.querySelector(tag);
            if (getComputedStyle(el).color!=="rgb(255, 255, 255)") throw Error("Expected white text");
            const range = document.createRange();
            range.selectNodeContents(el);
            return [...range.getClientRects()].map(r=>[r.left,Math.max(clip.top,r.top),r.right,Math.min(clip.bottom,r.bottom)]);
          });
        },root);
        const hide = await page.addStyleTag({content:".story :is(small,h1,p){visibility:hidden}"});
        const pixels = await sharp(await page.screenshot()).removeAlpha().raw().toBuffer();
        await hide.evaluate(el=>el.remove());
        const ratios = samples.map(lines=>{
          let peak = -1;
          for (const [left,top,right,bottom] of lines) {
            for (let y=Math.ceil(top); y<Math.floor(bottom); y++) for (let x=Math.ceil(left); x<Math.floor(right); x++) {
              const i = 3*(y*width+x);
              peak = Math.max(peak,.2126*linear[pixels[i]]+.7152*linear[pixels[i+1]]+.0722*linear[pixels[i+2]]);
            }
          }
          assert.ok(peak>=0,"Missing visible line");
          return 1.05/(peak+.05);
        });
        if (!baseline) assert.ok(Math.min(...ratios)>=4.5,JSON.stringify({width,height,colorScheme,root,ratios}));
        results.push({width,height,colorScheme,root,ratios:ratios.map(v=>Number(v.toFixed(2)))});
      }
    }
  }
  console.log(JSON.stringify(results,null,2));
} finally { await browser.close(); }
