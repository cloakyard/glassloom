// Exercise the file a user downloads. The test never starts a server.
import assert from "node:assert/strict";
import {existsSync} from "node:fs";
import {pathToFileURL} from "node:url";
import {parseArgs} from "node:util";
import {chromium, firefox, webkit} from "playwright";
import sharp from "sharp";

const {values:options} = parseArgs({options:{surf:{type:"string"}, "chromium-only":{type:"boolean"}}});
const file = options.surf ? pathToFileURL(options.surf) : new URL("../../target/Aperture.html", import.meta.url);
assert(existsSync(file), options.surf ? "Missing offline film build" : "Run npm --prefix site run build:aperture first");

async function render(browser, options, test, renderer = "webgl") {
  const page = await browser.newPage({...options, offline:true});
  page.setDefaultTimeout(8000);
  const errors = [];
  page.on("pageerror", error => errors.push(error.message));
  page.on("request", request => {
    if (!request.url().startsWith("data:") && !(request.isNavigationRequest() && request.url().startsWith(file.href))) {
      errors.push(request.url());
    }
  });
  try {
    await page.goto(file.href + "?renderer=" + renderer);
    await page.locator("#aperture:not([aria-busy])").waitFor();
    assert.deepEqual(errors, []);
    assert.equal(await page.locator("#aperture").getAttribute("data-renderer"),
      renderer === "webgl" ? "WebGL 2" : "Opaque");
    assert.equal(await page.locator("#fallback").isVisible(), renderer === "opaque");
    assert.equal(await page.locator("#caption img").evaluateAll(images =>
      images.filter(img => img.src.startsWith("data:") && img.naturalWidth > 0).length), 3);
    assert.equal(await page.locator("#film.gl-destinations #scenes[role=tablist] > [role=tab]").count(),3);
    for (const id of ["film","finish","shapes"]) {
      const ink = page.locator("#"+id+".gl-destinations[data-gl-tab-ink]");
      if (renderer==="webgl") await ink.waitFor();
      else assert.equal(await ink.count(),0);
    }
    assert.deepEqual(await page.locator("button.gl-button:has(> span:only-child)").evaluateAll(
      nodes => nodes.map(node => node.id).sort()), ["adjust","close","expand","play","reset","retry"]);
    await test(page);
    assert.deepEqual(errors, []);
    console.log(browser.browserType().name(), renderer, test.name, "passed offline");
  } finally {
    await page.close();
  }
}

const frame = page => page.evaluate(() => new Promise(resolve =>
  requestAnimationFrame(() => requestAnimationFrame(() => resolve()))));

async function face(page) {
  const {x,y,width,height} = await page.locator("#sample").boundingBox();
  return {x:x+width/2, y:y+height/2, width, height};
}

async function settled(page, expected) {
  await page.waitForFunction(expected => {
    const {x,y,width,height} = document.querySelector("#sample").getBoundingClientRect();
    const rect = {x:x+width/2, y:y+height/2, width, height};
    return Object.keys(expected).every(key => Math.abs(rect[key]-expected[key]) < .5);
  }, expected);
}

async function layout(page) {
  const invalid = await page.locator("header button:visible, footer button:visible").evaluateAll(buttons =>
    buttons.filter(button => {
      const b = button.getBoundingClientRect();
      return b.width < 44 || b.height < 44 || b.left < 0 || b.top < 0 ||
        b.right > innerWidth+.5 || b.bottom > innerHeight+.5 ||
        !button.contains(document.elementFromPoint(b.x+b.width/2, b.y+b.height/2));
    }).map(b => b.id));
  assert.deepEqual(invalid, [], "Every toolbar control needs a visible, hittable 44 px target");

  // Measure the actual control and hit area. A second inner track used to
  // shrink only the picker faces even when both outer heights matched.
  const rows = await page.evaluate(() => ["film","finish","shapes"].map(id => {
    const plate = document.getElementById(id);
    const choice = plate.querySelector('[aria-selected=true],[aria-checked=true]');
    const box = plate.getBoundingClientRect(), target = choice.getBoundingClientRect();
    const lens = plate.querySelector(".gl-selection-face").getBoundingClientRect();
    const style = getComputedStyle(plate), face = getComputedStyle(choice);
    return {id,height:box.height, selection:lens.height, hit:target.height,
      outerRadius:parseFloat(style.borderTopLeftRadius), innerRadius:parseFloat(face.borderTopLeftRadius),
      inset:[lens.y-box.y,box.bottom-lens.bottom], color:face.color,
      misses:[...plate.querySelectorAll("button")].filter(button=>{
        const b = button.getBoundingClientRect();
        return b.width<44 || b.height<44 || [b.y+1,b.bottom-1].some(y=>
          !button.contains(document.elementFromPoint(b.x+b.width/2,y)));
      }).map(button=>button.id),
      wash:style.getPropertyValue("--gl-tab-wash"), fill:style.getPropertyValue("--gl-tab-selection"),
      tracks:plate.querySelectorAll(".gl-segmented,.gl-selection").length,
      clipped:[...plate.querySelectorAll("button")].some(b=>b.scrollWidth>b.clientWidth+1)};
  }));
  for (const {id,...row} of rows) {
    assert.equal(row.height,rows[0].height,id);
    assert.equal(row.outerRadius,row.height/2,id);
    assert.equal(row.innerRadius,row.hit/2,id);
    assert.equal(row.selection,row.height-8,id);
    assert.deepEqual(row.misses,[],id);
    assert.deepEqual(row.inset,[4,4],id);
    assert.equal(row.tracks,1,id);
    assert(!row.clipped,id);
    for (const name of ["color","wash","fill"]) assert.equal(row[name],rows[0][name],id);
  }
}

async function typography(page) {
  const panel = page.locator("#panel");
  const live = await page.locator("#aperture").getAttribute("data-renderer") === "WebGL 2";
  for (const [width,height] of [[390,844],[320,568],[844,390],[820,1180],[1180,820]]) {
    await page.setViewportSize({width,height});
    await frame(page);
    await page.locator("#adjust").tap();
    if (live) {
      await page.locator("#match").tap();
      await page.locator("#panel[data-gl-tone]").waitFor();
      const colors = await panel.evaluate(el => ({
        tone:el.dataset.glTone,
        ink:["#heading","#close svg","#value","label","p"].map(s => getComputedStyle(el.querySelector(s)).color)
      }));
      assert(colors.ink.every(c => c === (colors.tone === "light" ? "rgb(0, 0, 0)" : "rgb(255, 255, 255)")),
        JSON.stringify(colors));
      if (width===390 && page.context().browser().browserType()===chromium) {
        await page.emulateMedia({contrast:"more"});
        const solid = await panel.evaluate(el => [el.dataset.glTone,getComputedStyle(el).backgroundColor]);
        assert.equal(solid[1],solid[0]==="light" ? "rgb(255, 255, 255)" : "rgb(7, 21, 28)");
        await page.emulateMedia({contrast:"no-preference"});
      }
      await page.locator("#match").tap();
      await page.locator("#panel[data-gl-tone]").waitFor({state:"detached"});
    }
    // Exercise a preference change while the dialog is open. Short screens
    // can scroll vertically, including all the way down to the renderer.
    for (const scale of [1,2]) {
      await page.evaluate(size => document.documentElement.style.fontSize = size+"%",scale*100);
      await frame(page);
      const settings = await panel.evaluate(el => ({
        overflow:el.scrollWidth-el.clientWidth,
        metrics:["h2","label","output","p","#engine"].map(s => {
          const node = el.querySelector(s), style = getComputedStyle(node);
          return [parseFloat(style.fontSize),parseFloat(style.lineHeight),!!node.getClientRects().length];
        })
      }));
      assert(settings.overflow <= 1);
      assert.deepEqual(settings.metrics,[[20,25],[17,22],[15,20],[13,18],[13,18]].map(
        ([size,line]) => [size*scale,line*scale,true]));
    }
    await page.locator("#engine").scrollIntoViewIfNeeded();
    assert(await page.locator("#engine").evaluate(el => {
      const text = el.getBoundingClientRect(), dialog = el.closest("dialog").getBoundingClientRect();
      return text.top >= dialog.top-1 && text.bottom <= dialog.bottom+1;
    }));
    await page.keyboard.press("Escape");
    await frame(page);
    await layout(page);
    const small = await page.locator("#scenes button, #materials button, .count:visible").evaluateAll(nodes =>
      nodes.filter(n => parseFloat(getComputedStyle(n).fontSize) < 11).map(n => n.textContent));
    assert.deepEqual(small,[]);
    await page.evaluate(() => document.documentElement.style.removeProperty("font-size"));
  }
}

// Sample the actual pixels behind DOM type. Hide only the glyphs and their
// shadows, keeping the glass, photo, gradient and original text layout.
async function captionContrast(page) {
  await page.addStyleTag({content:`
    :is(#brand,#caption,#play), :is(#brand,#caption,#play) * {
      -webkit-text-fill-color:transparent!important; text-shadow:none!important;
    }
  `});
  const linear = Array.from({length:256},(_,n) => {
    const c = n/255;
    return c <= .04045 ? c/12.92 : ((c+.055)/1.055)**2.4;
  });
  const minima = {};
  for (const [width,height] of [[390,844],[844,390],[820,1180],[1180,820]]) {
    await page.setViewportSize({width,height});
    for (const scene of ["1","2","3"]) {
      await page.keyboard.press(scene);
      await frame(page);
      const regions = await page.locator("#brand, .count:visible span, h1:visible, #play span span:visible")
        .evaluateAll(nodes => nodes.map(node => {
          const range = document.createRange();
          range.selectNodeContents([...node.childNodes].find(n => n.nodeType === Node.TEXT_NODE));
          const {left,top,right,bottom} = range.getBoundingClientRect();
          const style = getComputedStyle(node);
          const label = node.closest("#play") ? "play" : node.closest(".count") ? "count" : node.id || node.localName;
          return {label,left,top,right,bottom,ink:style.color,opacity:style.opacity};
        }));
      const data = await sharp(await page.screenshot({scale:"css"})).removeAlpha().raw().toBuffer();
      for (const {label,left,top,right,bottom,ink,opacity} of regions) {
        assert.equal(ink,"rgb(255, 255, 255)");
        assert.equal(opacity,"1");
        let peak = 0;
        for (let y=Math.floor(top);y<bottom;y++) for (let x=Math.floor(left);x<right;x++) {
          const i = 3*(y*width+x);
          peak = Math.max(peak,.2126*linear[data[i]]+.7152*linear[data[i+1]]+.0722*linear[data[i+2]]);
        }
        const ratio = 1.05/(peak+.05);
        assert(ratio>=4.5, `${label} on scene ${scene} at ${width} reached only ${ratio.toFixed(2)}∶1`);
        minima[label] = Math.min(minima[label] ?? Infinity,ratio);
      }
    }
  }
  assert.deepEqual(Object.keys(minima).sort(),["brand","count","h1","play"]);
  console.log("Minimum text contrast",minima);
}

async function scene(page,name) {
  const tab = page.getByRole("tab",{name,exact:true});
  assert.equal(await tab.getAttribute("aria-selected"),"true");
  assert.equal(await page.getByRole("tab",{selected:true}).count(),1);
  assert.equal(await page.locator("#scenes [role=tab][tabindex='0'][aria-selected=true]").count(),1);
  const panel = page.getByRole("tabpanel");
  assert.equal(await tab.getAttribute("aria-controls"),await panel.getAttribute("id"));
  assert.equal(await panel.getAttribute("aria-labelledby"),await tab.getAttribute("id"));
  assert.equal(await panel.locator("h1:visible").innerText(),name);
}

async function midpoint(locator) {
  const {x,y,width,height} = await locator.boundingBox();
  return {x:x+width/2,y:y+height/2};
}

async function selectors(page) {
  await layout(page);
  const {mouse,keyboard} = page;
  const radio = name => page.getByRole("radio", {name, exact:true});
  const groups = page.getByRole("radiogroup");
  assert.equal(await groups.count(), 2);
  for (const group of await groups.all()) {
    assert.equal(await group.getByRole("radio").count(), 3);
    const stops = await group.getByRole("radio").evaluateAll(buttons =>
      buttons.filter(b => b.tabIndex===0).map(b => b.getAttribute("aria-checked")));
    assert.deepEqual(stops, ["true"]);
  }
  await radio("Circle").focus();
  await keyboard.press("ArrowRight");
  assert.equal(await page.evaluate(() => document.activeElement.id), "tile");
  assert(await radio("Circle").isChecked());
  await keyboard.press("Space");
  assert(await radio("Tile").isChecked());
  await keyboard.press("ArrowRight");
  await keyboard.press("Escape");
  assert(await radio("Tile").isChecked());
  assert.equal(await page.evaluate(() => document.activeElement.id), "tile");

  const move = async locator => {
    const {x,y} = await midpoint(locator);
    await mouse.move(x,y,{steps:4});
  };
  for (const [from,to,cancel] of [["Tile","Capsule",true],["Tile","Circle",false]]) {
    await move(radio(from));
    await mouse.down();
    await move(radio(to));
    await frame(page);
    assert(await radio(from).isChecked(), "A preview must not commit during the drag");
    await radio(to).locator("svg").waitFor({state:"visible"});
    await page.locator("#shapes[data-gl-tracking] #"+to.toLowerCase()+"[data-gl-highlight]").waitFor();
    if (cancel) await keyboard.press("Escape");
    await mouse.up();
    assert(await radio(cancel ? from : to).isChecked());
  }

  // Tabs activate on keyboard navigation. A pointer drag previews the new
  // destination and keeps the old panel visible until the release.
  const tab = name => page.getByRole("tab",{name,exact:true});
  await tab("Whitewater").focus();
  for (const [key,name] of [["ArrowRight","Blue hour"],["End","Spectrum"],["Home","Whitewater"]]) {
    await keyboard.press(key);
    await scene(page,name);
    assert(await tab(name).evaluate(el => el.matches(":focus-visible")));
  }
  for (const cancel of [true,false]) {
    await move(tab("Whitewater"));
    await mouse.down();
    await move(tab("Spectrum"));
    await page.locator("#film[data-gl-tracking] #scene-3[data-gl-highlight]").waitFor();
    await scene(page,"Whitewater");
    if (cancel) await keyboard.press("Escape");
    await mouse.up();
    await scene(page,cancel ? "Whitewater" : "Spectrum");
    assert.equal(await page.locator("#film:is([data-gl-tracking],[data-gl-pressed])").count(),0);
  }
  await page.locator("#reset").click();
  await scene(page,"Whitewater");
  assert(await radio("Circle").isChecked());
}

async function desktop(page) {
  await layout(page);
  const lens = page.locator("#sample");
  await page.locator("#sample[data-gl-live]").waitFor();
  const origin = await face(page);
  const {mouse, keyboard} = page;

  // Preserve a grip off centre, roll back on Escape and reject the late lift.
  await mouse.move(origin.x+31, origin.y-14);
  await mouse.down();
  await page.locator("#sample[data-held]").waitFor();
  const outline = () => lens.evaluate(el => getComputedStyle(el).outlineStyle);
  assert.equal(await outline(), "none");
  await page.waitForFunction(width => document.querySelector("#sample").offsetWidth > width+8, origin.width);
  await mouse.move(origin.x+151, origin.y+45, {steps:4});
  await settled(page, {x:origin.x+120, y:origin.y+59});
  await keyboard.press("Escape");
  await mouse.up();
  await settled(page, origin);
  assert.equal(await lens.getAttribute("data-held"), null);

  await mouse.move(origin.x, origin.y);
  await mouse.down();
  await mouse.move(origin.x-100, origin.y+50, {steps:3});
  await mouse.up();
  await settled(page, {...origin, x:origin.x-100, y:origin.y+50});
  assert.equal(await outline(), "none");
  await keyboard.press("ArrowRight");
  assert.equal(await outline(), "solid");
  await settled(page, {x:origin.x-92});
  await keyboard.press("Shift+ArrowLeft");
  await settled(page, {x:origin.x-132});
  await keyboard.press("r");
  await settled(page, origin);

  // Compare a crop inside the lens, away from the markers and control labels.
  const crop = async () => {
    await frame(page);
    const clip = {x:Math.round(origin.x)-95, y:Math.round(origin.y)-35, width:75, height:70};
    return sharp(await page.screenshot({clip})).removeAlpha().raw().toBuffer();
  };
  const clear = await crop();
  await keyboard.press("m");
  assert.equal(await lens.getAttribute("data-material"), "Regular");
  await page.getByRole("radio", {name:"Frosted"}).click();
  assert.equal(await lens.getAttribute("data-material"), "Frosted");
  const frost = await crop();
  const difference = clear.reduce((sum,c,i) => sum+Math.abs(c-frost[i]),0)/clear.length;
  assert(difference > 2, "Material change left the painted lens unchanged");
  await keyboard.press("s");
  await page.waitForFunction(() => parseFloat(document.querySelector("#sample").style.borderRadius) < 75);
  await page.getByRole("radio", {name:"Capsule"}).click();
  await settled(page, {width:origin.width*1.42,height:origin.height*.64});
  await keyboard.press("3");
  await scene(page,"Spectrum");

  await keyboard.press("a");
  await page.locator("#diameter").press("End");
  assert.equal(await page.locator("#diameter").inputValue(), "380");
  await keyboard.press("Escape");
  assert.equal(await page.evaluate(() => document.activeElement.id), "adjust");
  await page.locator("#reset").click();
  await settled(page, origin);
  const play = page.locator("#play");
  const faceNode = await page.locator("#play > span").elementHandle();
  await play.hover();
  await mouse.down();
  await page.waitForFunction(el => parseFloat(el.style.getPropertyValue("--gl-pressure"))>.1,faceNode);
  assert.equal(await play.getAttribute("aria-pressed"),"false");
  await mouse.up();
  await page.waitForFunction(x => Math.abs(document.querySelector("#sample").getBoundingClientRect().x-x)>12,
    origin.x-origin.width/2);
  await page.getByRole("button",{name:"Pause motion"}).click();
  assert(await faceNode.evaluate(el => el===document.querySelector("#play > span")));
  await frame(page);
  const stopped = await face(page);
  await frame(page);
  assert.deepEqual(await face(page), stopped);
}

async function touch(page) {
  const tap = id => page.locator("#"+id).tap();
  await layout(page);
  const bar = page.locator("#film");
  const symbol = page.locator("#scene-1 svg");
  assert(await symbol.isVisible());
  const phoneBar = await bar.boundingBox();
  const finish = await page.locator("#finish").boundingBox();
  assert.equal(phoneBar.height,62);
  assert(phoneBar.y > finish.y+finish.height);
  // Playwright taps work in both engines. Chromium's protocol also allows
  // cancellation and another grip before the release spring has settled.
  if (page.context().browser().browserType() === chromium) {
    const cdp = await page.context().newCDPSession(page);
    const send = (type, point) => cdp.send("Input.dispatchTouchEvent", {type,touchPoints:point ? [point] : []});
    const origin = await face(page);
    const start = {x:Math.round(origin.x)+12, y:Math.round(origin.y)};
    try {
      await send("touchStart",start);
      assert.equal(await page.locator("#sample").evaluate(el => getComputedStyle(el).outlineStyle), "none");
      await send("touchMove",{x:start.x-34, y:start.y+85});
      await settled(page,{x:origin.x-34, y:origin.y+85});
      await send("touchCancel");
      await settled(page,{x:origin.x, y:origin.y});
      await send("touchStart",start);
      await send("touchMove",{x:start.x+30, y:start.y-62});
      await send("touchEnd");
      await settled(page,{...origin, x:origin.x+30, y:origin.y-62});

      // A cancelled touch must leave the selected scene and motion intact.
      await send("touchStart",await midpoint(page.locator("#scene-1")));
      await send("touchMove",await midpoint(page.locator("#scene-3")));
      await page.locator("#film[data-gl-tracking]").waitFor();
      await scene(page,"Whitewater");
      await send("touchCancel");
      await scene(page,"Whitewater");
      assert.equal(await page.locator("#film:is([data-gl-tracking],[data-gl-pressed])").count(),0);
      for (const [bar,from,to] of [["finish","clear","frosted"],["shapes","circle","capsule"]]) {
        const button = page.locator("#"+from);
        await send("touchStart",await midpoint(button));
        await send("touchMove",await midpoint(page.locator("#"+to)));
        await page.locator("#"+bar+"[data-gl-tracking] #"+to+"[data-gl-highlight]").waitFor();
        assert(await button.isChecked());
        await send("touchCancel");
        assert(await button.isChecked());
        assert.equal(await page.locator("#"+bar+" :is([data-gl-highlight],:focus-visible)").count(),0);
      }
      const play = page.locator("#play");
      const hit = await play.boundingBox();
      await send("touchStart",await midpoint(play));
      await page.waitForFunction(() => parseFloat(document.querySelector("#play > span").style.getPropertyValue("--gl-scale"))>1);
      assert.deepEqual(await play.boundingBox(),hit,"Only the glass face should lift");
      await send("touchCancel");
      assert.equal(await play.getAttribute("aria-pressed"),"false");
    } finally {
      await cdp.detach();
    }
  }
  await tap("scene-2");
  await scene(page,"Blue hour");
  assert.equal(await page.locator("#scene-2:focus-visible").count(),0);
  await tap("regular");
  await tap("tile");
  assert.equal(await page.locator("#regular").getAttribute("aria-checked"), "true");
  assert.equal(await page.locator("#tile").getAttribute("aria-checked"), "true");
  await tap("adjust");
  await tap("bend");
  await tap("grid");
  await tap("marks");
  await tap("match");
  const adaptive = await page.locator("#aperture").getAttribute("data-renderer")==="WebGL 2";
  if (adaptive) {
    for (const id of ["film","finish","shapes","brand","tools","panel"])
      await page.locator("#"+id+"[data-gl-tone]").waitFor();
    assert.equal(await page.locator("#sample[data-gl-tone]").count(),0);
  } else assert.equal(await page.locator("[data-gl-tone]").count(),0);
  const switches = () => page.getByRole("switch").evaluateAll(nodes => nodes.map(n => n.checked));
  assert.deepEqual(await switches(), [false,true,false,true]);
  await tap("close");
  assert.equal(await page.locator("#adjust").evaluate(el => getComputedStyle(el).outlineStyle),"none");
  await page.keyboard.press("a");
  await page.keyboard.press("Escape");
  assert(await page.locator("#adjust").evaluate(el => el.matches(":focus-visible")));
  await tap("reset");
  await page.locator("[data-gl-tone]").first().waitFor({state:"detached"});
  await scene(page,"Whitewater");
  assert.equal(await page.locator("#clear").getAttribute("aria-checked"), "true");
  assert.equal(await page.locator("#circle").getAttribute("aria-checked"), "true");
  await tap("adjust");
  assert.deepEqual(await switches(), [true,false,true,false]);
  await tap("close");
  for (const [width,height] of [[320,568],[390,520],[660,530],[568,320],[844,390],[768,1024]]) {
    await page.setViewportSize({width,height});
    await frame(page);
    await layout(page);
    // Rotation retargets the lens spring after the dock has reflowed.
    await settled(page,{width:Math.min(width*.64,height*.41,270)});
    if (width===568) {
      const dock = await bar.boundingBox();
      const lens = await face(page);
      assert(dock.y+dock.height < lens.y-lens.height/2, "Landscape dock crosses the lens");
    }
    if (height >= 501 && height <= 730) {
      const caption = await page.locator("#caption").boundingBox();
      const lens = await face(page);
      assert(caption.y > lens.y+lens.height/2, "Opening lens overlaps the title");
    }
  }
  // At the lower turn the automatic orbit used to cover the title on
  // landscape tablets. Manual drags can still reach the entire viewport.
  await page.setViewportSize({width:1180,height:820});
  await frame(page);
  assert(await symbol.isHidden());
  await layout(page);
  const tabletBar = await bar.boundingBox();
  assert.equal(tabletBar.width,345);
  assert.equal(tabletBar.x+tabletBar.width/2,590);
  assert.equal(tabletBar.height,44);
  const tools = await page.locator("#tools").boundingBox();
  assert.equal(tabletBar.y+tabletBar.height/2,tools.y+tools.height/2);
  await scene(page,"Whitewater");
  await tap("play");
  const clearance = await page.evaluate(async () => {
    const lens = document.querySelector("#sample"), caption = document.querySelector("#caption");
    let gap = Infinity, left = Infinity, right = -Infinity;
    const start = performance.now();
    do {
      await new Promise(resolve => requestAnimationFrame(resolve));
      const rect = lens.getBoundingClientRect();
      gap = Math.min(gap,caption.getBoundingClientRect().top-rect.bottom);
      left = Math.min(left,rect.x);
      right = Math.max(right,rect.x);
    } while (performance.now()-start < 1600);
    return {gap,travel:right-left};
  });
  await tap("play");
  assert(clearance.travel>50 && clearance.gap>=10,JSON.stringify(clearance));
}

async function reducedMotion(page) {
  // Check command submission in the same animation callback as layout.
  // This does not time browser presentation or assume a fixed draw count.
  const trace = await page.evaluate(async () => {
    const lens = document.querySelector("#sample");
    const tick = () => new Promise(resolve => requestAnimationFrame(resolve));
    const gl = WebGL2RenderingContext.prototype, draw = gl.drawArrays;
    let calls = 0;
    gl.drawArrays = function(...args) {
      if (this.canvas.id === "lens") calls++;
      return draw.apply(this,args);
    };
    try {
      lens.focus();
      for (let n=0;n<10;n++) await tick();
      const start = calls;
      for (let n=0;n<6;n++) await tick();
      const idle = calls-start, submitted = [], positions = [];
      for (let n=0;n<20;n++) {
        const x = lens.getBoundingClientRect().x, before = calls;
        lens.dispatchEvent(new KeyboardEvent("keydown",{key:n%2?"ArrowLeft":"ArrowRight",bubbles:true}));
        await tick();
        positions.push(Math.round(Math.abs(lens.getBoundingClientRect().x-x)));
        submitted.push(calls-before);
        await tick(); await tick(); await tick();
      }
      return {idle,positions,submitted};
    } finally {
      gl.drawArrays = draw;
    }
  });
  assert.equal(trace.idle,0);
  assert(trace.positions.every(delta => delta===8));
  assert(trace.submitted.every(draws => draws>0), "Glass missed the first layout refresh");
  const origin = await face(page);
  await page.mouse.move(origin.x, origin.y);
  await page.mouse.down();
  await frame(page);
  assert.equal(await page.locator("#sample").getAttribute("data-held"), "");
  assert.deepEqual(await face(page), origin);
  await page.mouse.up();
  await page.locator("#capsule").click();
  await frame(page);
  assert(Math.abs((await face(page)).width-origin.width*1.42)<.5);
}

// Run separately with --surf path/to/Waves.html. Only the optional film
// build needs an H.264 decoder and an installed copy of Chrome.
async function surf(page) {
  const movie = page.locator("#whitewater");
  assert(await movie.evaluate(v => v.muted && v.loop && v.src.startsWith("data:video/mp4;base64,")));
  const origin = await face(page);
  const still = async () => {
    await page.waitForFunction(() => document.querySelector("#whitewater").paused);
    await frame(page);
    return page.locator("#art").evaluate(art => {
      const sample = document.createElement("canvas");
      sample.width = 48; sample.height = 27;
      sample.getContext("2d").drawImage(art,0,0,48,27);
      return sample.toDataURL();
    });
  };
  const waves = async () => {
    await page.waitForFunction(() => {
      const video = document.querySelector("#whitewater");
      return !video.paused && video.readyState >= 2 && video.currentTime > 0;
    });
    // A running video can still leave stale pixels under a stationary lens.
    // Compare the renderer's actual backdrop across several decoded frames.
    const changed = await page.evaluate(async () => {
      const art = document.querySelector("#art"), video = document.querySelector("#whitewater");
      const sample = document.createElement("canvas");
      sample.width = 48; sample.height = 27;
      const ctx = sample.getContext("2d",{willReadFrequently:true});
      const start = performance.now();
      let previous, count = 0, time = -1;
      while (performance.now()-start < 3000) {
        await new Promise(resolve => requestAnimationFrame(resolve));
        if (time === video.currentTime) continue;
        time = video.currentTime;
        ctx.drawImage(art,0,0,48,27);
        const pixels = ctx.getImageData(0,0,48,27).data;
        if (previous && pixels.some((v,i) => Math.abs(v-previous[i]) > 4)) count++;
        if (count >= 3) return true;
        previous = pixels;
      }
      return false;
    });
    assert(changed, "Playing Whitewater left the glass backdrop frozen");
    assert.deepEqual(await face(page),origin);
    assert.equal(await page.locator("#play").getAttribute("aria-pressed"),"false");
  };
  const coast = await still();
  await page.emulateMedia({reducedMotion:"no-preference"});
  await waves();
  await page.locator("#scene-2").click();
  assert.notEqual(await still(),coast);
  await page.locator("#scene-1").click();
  await waves();
  for (const name of ["Regular","Frosted","Clear"]) {
    const radio = page.getByRole("radio",{name,exact:true});
    await radio.click();
    assert(await radio.isChecked());
    assert.equal(await page.locator("#sample").getAttribute("data-material"),name);
  }
  await page.emulateMedia({reducedMotion:"reduce"});
  assert.equal(await still(),coast, "Reduce Motion must restore the original photograph");
}

const wide = {viewport:{width:1120,height:740}};
const phone = {viewport:{width:390,height:844},isMobile:true,hasTouch:true};
const engines = options["chromium-only"] ? [chromium] : options.surf ? [chromium,webkit] : [chromium,webkit,firefox];
for (const engine of engines) {
  if (!options.surf && engine !== chromium && !existsSync(engine.executablePath())) {
    console.warn("Skipped missing Playwright engine",engine.name());
    continue;
  }
  const browser = await engine.launch(options.surf && engine === chromium ? {channel:"chrome"} : {});
  try {
    if (options.surf) {
      await render(browser,{...wide,reducedMotion:"reduce"},surf);
      continue;
    }
    await render(browser,wide,selectors);
    const type = {...phone,isMobile:engine!==firefox,reducedMotion:"reduce",colorScheme:"light"};
    await render(browser,type,typography);
    if (engine === firefox) continue;
    if (engine === chromium) {
      await render(browser,{...type,colorScheme:"dark"},typography,"opaque");
      await render(browser,{...type,colorScheme:"dark"},captionContrast);
      await render(browser,wide,selectors,"opaque");
      await render(browser,wide,desktop);
      await render(browser,{...wide,reducedMotion:"reduce"},reducedMotion);
      await render(browser,phone,touch,"opaque");
    }
    await render(browser,phone,touch);
  } finally {
    await browser.close();
  }
}
