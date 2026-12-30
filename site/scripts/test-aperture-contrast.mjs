// Hide only DOM ink and shadows. Keep the photographed backdrop, glass,
// pressure feedback, physical text bounds and any text under an open panel.
import assert from "node:assert/strict";
import sharp from "sharp";

const mask = page => page.addStyleTag({content:`
  #aperture:not(:has(dialog[open])) :is(#brand,#caption,#play),
  #aperture:not(:has(dialog[open])) :is(#brand,#caption,#play) *, #panel, #panel * {
    -webkit-text-fill-color:transparent!important; text-shadow:none!important;
  }
`});
const frames = page => page.evaluate(() => new Promise(resolve =>
  requestAnimationFrame(() => requestAnimationFrame(() => resolve()))));
const linear = Array.from({length:256},(_,n) => {
  const c = n/255;
  return c <= .04045 ? c/12.92 : ((c+.055)/1.055)**2.4;
});
const luminance = (r,g,b) => .2126*linear[r]+.7152*linear[g]+.0722*linear[b]+.05;

async function measure(page, minima, state, panel = false) {
  const selector = panel ? "#panel label, #heading, #value, #panel p, #engine"
    : "#brand, .count:visible span, h1:visible, #play span span:visible";
  const regions = await page.locator(selector).evaluateAll(nodes => nodes.flatMap(node => {
    const range = document.createRange();
    range.selectNodeContents([...node.childNodes].find(n => n.nodeType === Node.TEXT_NODE));
    const style = getComputedStyle(node), clip = node.closest("dialog")?.getBoundingClientRect();
    const role = clip ? "settings" : node.closest("#play") ? "play"
      : node.closest(".count") ? "count" : node.id || node.localName;
    // Measure each visible line separately. A scrolled dialog may clip
    // supporting text at its lower edge in landscape.
    return [...range.getClientRects()].filter(rect => !clip ||
      (rect.top>=clip.top && rect.bottom<=clip.bottom)).map(({left,top,right,bottom}) =>
      ({role,left,top,right,bottom,ink:style.color,opacity:style.opacity}));
  }));
  assert(regions.length >= (panel ? 7 : 4), "Missing text in "+state);
  if (!panel) {
    const {width} = page.viewportSize();
    const expected = ["brand","count","h1"];
    if (width===390 || width===1180) expected.push("play");
    assert.deepEqual([...new Set(regions.map(r => r.role))].sort(),expected);
  }
  await checkPixels(page,regions,minima,state,!panel);
}

async function checkPixels(page,regions,minima,state,monochrome) {
  const {data,info} = await sharp(await page.screenshot({scale:"css"}))
    .removeAlpha().raw().toBuffer({resolveWithObject:true});
  for (const {role,left,top,right,bottom,ink,opacity} of regions) {
    assert.equal(opacity,"1");
    assert.match(ink,/^rgb\(\d+, \d+, \d+\)$/);
    if (monochrome) assert(["rgb(255, 255, 255)","rgb(0, 0, 0)"].includes(ink));
    const light = luminance(...ink.match(/\d+/g).map(Number));
    let ratio = Infinity;
    for (let y=Math.floor(top);y<bottom;y++) for (let x=Math.floor(left);x<right;x++) {
      const i = 3*(y*info.width+x), back = luminance(data[i],data[i+1],data[i+2]);
      ratio = Math.min(ratio,Math.max(light/back,back/light));
    }
    const key = role+(light<.2 ? "DarkInk" : "");
    assert(Number.isFinite(ratio) && ratio>=4.5, `${state} ${key} reached ${ratio.toFixed(2)}∶1`);
    minima[key] = Math.min(minima[key] ?? Infinity,ratio);
  }
}

// Check the nominal ink against the pixels behind each label. The resting
// selection disappears during a hold, exposing more of the photograph.
export async function dockContrast(page) {
  const input = await page.context().newCDPSession(page);
  const minima = {};
  // The first spacious layout crops the bright sky differently from a
  // full-width tablet. Include that boundary with both orientations.
  for (const [width,height] of [[390,844],[844,390],[760,501],[820,1180],[1180,820]]) {
    await page.setViewportSize({width,height});
    for (const scene of ["1","2","3"]) {
      await page.keyboard.press(scene);
      const tab = page.locator("#scene-"+scene+'[aria-selected=true]');
      await tab.waitFor();
      await page.waitForFunction(() => !document.querySelector("#film .gl-selection-face").style.transform);
      await frames(page);
      const {x,y,width:w,height:h} = await tab.boundingBox();
      for (const held of [false,true]) {
        if (held) {
          await input.send("Input.dispatchTouchEvent",{type:"touchStart",touchPoints:[{x:x+w/2,y:y+h/2}]});
          await page.locator("#film[data-gl-pressed]").waitFor();
          await page.waitForTimeout(500); // Sample full lift after the press spring settles.
        }
        const regions = await page.locator("#scenes button, #materials button").evaluateAll(buttons =>
          buttons.map(button => {
            const range = document.createRange();
            range.selectNodeContents(button.querySelector("span"));
            const {left,top,right,bottom} = range.getBoundingClientRect();
            const style = getComputedStyle(button);
            return {left,top,right,bottom,role:button.id,ink:style.color,opacity:style.opacity};
          }));
        assert.equal(regions.length,6);
        await checkPixels(page,regions,minima,`Scene ${scene} at ${width}, held=${held}`,false);
        // A bright grid line can cross the resting label on Blue hour.
        if (!held && scene==="2" && width>=760 && height>500) {
          await page.keyboard.press("g");
          assert.ok(await page.locator("#grid").isChecked());
          await frames(page);
          await checkPixels(page,regions,minima,`Blue hour grid at ${width}`,false);
          await page.keyboard.press("g");
        }
      }
      await input.send("Input.dispatchTouchEvent",{type:"touchEnd",touchPoints:[]});
    }
  }
  console.log("Minimum dock contrast",minima);
}

export async function captionContrast(page) {
  await mask(page);
  const minima = {};
  for (const [width,height] of [[390,844],[844,390],[820,1180],[1180,820]]) {
    await page.setViewportSize({width,height});
    for (const scene of ["1","2","3"]) {
      await page.keyboard.press(scene);
      await frames(page);
      await measure(page,minima,`Scene ${scene} at ${width}`);
    }
  }
  assert.deepEqual(Object.keys(minima).sort(),["brand","count","h1","play"]);
  console.log("Minimum text contrast",minima);
}

// A media timestamp alone cannot prove the rendering used the right frame.
// Compare an unshaded row of the actual painted canvas to the same video crop.
async function seek(page, seconds) {
  await page.evaluate(t => {document.querySelector("#whitewater").currentTime=t;},seconds);
  await page.waitForFunction(() => {
    const video = document.querySelector("#whitewater");
    return !video.seeking && video.readyState>=2;
  });
  await frames(page);
  const error = await page.evaluate(() => {
    const video = document.querySelector("#whitewater");
    const art = document.querySelector("#art"), w = art.width, h = art.height;
    const crop = document.createElement("canvas");
    crop.width = w; crop.height = h;
    const ctx = crop.getContext("2d"), scale = Math.max(w/video.videoWidth,h/video.videoHeight);
    const sw = w/scale, sh = h/scale;
    ctx.drawImage(video,(video.videoWidth-sw)/2,(video.videoHeight-sh)/2,sw,sh,0,0,w,h);
    const row = c => c.getImageData(0,Math.floor(h*.4),w,1).data;
    const expected = row(ctx), actual = row(art.getContext("2d"));
    return Math.max(...expected.map((value,i) => Math.abs(value-actual[i])));
  });
  assert(error<=2, `Stale backdrop at ${seconds}s, maximum channel error ${error}`);
}

export async function surfContrast(page) {
  const {width,height} = page.viewportSize();
  await page.waitForFunction(() => {
    const v = document.querySelector("#whitewater");
    return v.error || (v.readyState>=2 && v.currentTime>0);
  });
  const duration = await page.evaluate(() => {
    const video = document.querySelector("#whitewater");
    video.pause();
    return video.duration;
  });
  assert(Number.isFinite(duration) && duration>0,"Use a playable H.264 ocean clip");
  await mask(page);
  // Sample eleven equal intervals and the bright crest crossing the
  // desktop settings just before the first quarter of the reference clip.
  const positions = Array.from({length:11},(_,i) => (i+.5)/11);
  positions.push(.245);
  positions.sort((a,b) => a-b);
  const result = {};
  for (const state of ["standard","adaptive","panel"]) {
    if (state==="adaptive") {
      await page.locator("#adjust").click();
      await page.locator("#match").click();
      await page.locator("#panel[data-gl-tone]").waitFor();
      await page.locator("#close").click();
    }
    if (state==="panel") await page.locator("#adjust").click();
    const minima = {};
    for (const position of positions) {
      const seconds = duration*position;
      await seek(page,seconds);
      await measure(page,minima,`${width} ${state} at ${seconds.toFixed(3)}s`,state==="panel");
    }
    result[state] = Object.fromEntries(Object.entries(minima).map(([key,v]) => [key,+v.toFixed(2)]));
  }
  console.log("Minimum ocean text contrast",width,height,JSON.stringify(result));
  assert.deepEqual(Object.keys(result.panel).sort(),["settings","settingsDarkInk"],
    "The motion comparison needs both light and dark settings over the chosen clip");
}
