// Count work on an actual surface without timing the scheduler. The solid mode
// runs the same layer lifetime and presentation hooks on all three engines.
import assert from "node:assert/strict";
import {readdir} from "node:fs/promises";
import {basename, join, resolve} from "node:path";
import {chromium, firefox, webkit} from "playwright";

const [source, flag] = process.argv.slice(2);
assert(source && (!flag || flag === "--baseline"), "Expected glassloom-HASH [--baseline]");
const folder = resolve(source), files = new Set(await readdir(folder));
const html = `<!doctype html>
<style>body{margin:0}main{width:384px;height:288px}
canvas{position:absolute;top:0;left:0;width:384px;height:288px;pointer-events:none}
button{box-sizing:border-box;width:64px;height:48px;padding:2px;border:none}</style>
<main><canvas></canvas><canvas hidden></canvas></main>`;

async function replay(browser) {
  const page = await browser.newPage();
  await page.route("**/*", route => {
    const name = new URL(route.request().url()).pathname.slice(1);
    if (!name) return route.fulfill({body:html,contentType:"text/html"});
    if (!files.has(name) || !name.endsWith(".mjs")) return route.abort();
    return route.fulfill({path:join(folder,name),contentType:"text/javascript"});
  });
  await page.goto("http://127.0.0.1/");
  const lifetime = await page.evaluate(async () => {
    const {defaultGlassLayer,mountSurface} = await import("/index.mjs");
    const main = document.querySelector("main"), [art,canvas] = main.children;
    const counts = {observe:0,unobserve:0,radiusWrites:0,paints:0};
    const reset = () => {
      const out = {...counts};
      for (const key in counts) counts[key] = 0;
      return out;
    };
    const targets = Array.from({length:24}, (_,i) => {
      const el = main.appendChild(document.createElement("button"));
      el.textContent = i+1;
      el.style.cssText = i === 1 ? "border-top-left-radius:15px!important;border-bottom-right-radius:2px 3px" : "border-radius:7px";
      // Some engines suppress mutations for same-value assignments. Count
      // the assignments themselves, forwarding all operations to the DOM.
      const style = new Proxy(el.style, {
        get(s,k) {
          const value = s[k];
          if (k === "setProperty") return (key,...args) => {
            if (key.endsWith("radius")) counts.radiusWrites++;
            return value.call(s,key,...args);
          };
          return typeof value === "function" ? value.bind(s) : value;
        },
        set(s,k,v) {
          if (k === "borderRadius") counts.radiusWrites++;
          s[k] = v;
          return true;
        }
      });
      Object.defineProperty(el,"style",{get:() => style});
      return el;
    });
    for (const method of ["observe","unobserve"]) {
      const original = ResizeObserver.prototype[method];
      ResizeObserver.prototype[method] = function(node,...args) {
        if (targets.includes(node)) counts[method]++;
        return original.call(this,node,...args);
      };
    }
    const frames = async (n=1) => {
      for (let i=0;i<n;i++) await new Promise(requestAnimationFrame);
    };
    let layers = targets.map(node => defaultGlassLayer(node));
    const surface = mountSurface({art,canvas,layers,webgpu:false,webgl:false,paintBackdrop(){},
      onState() { counts.paints++; }});
    const replace = next => {
      layers = next;
      surface.setLayout({layers});
    };
    await frames(5);
    targets[0].focus();
    reset();
    for (let i=0;i<32;i++) {
      surface.invalidateLayout();
      await frames();
    }
    const redraw = reset();
    for (let i=0;i<targets.length;i++) {
      replace([...layers.slice(1),layers[0]]);
      await frames();
    }
    await frames(4);
    const reorder = reset();
    const retainedFocus = document.activeElement === targets[0];
    const current = () => targets.every(t => t.style.borderRadius === "99999px");
    const capsules = current();
    // Construct the replacement while the old layer still owns its corners.
    replace([defaultGlassLayer(targets[0]),...layers.slice(1)]);
    await frames(4);
    const replacement = reset();
    const single = layers[1];
    const duplicate = defaultGlassLayer(targets[1]);
    replace([...layers,duplicate]);
    await frames(3);
    replace(layers.filter(layer => layer !== single));
    const sharedBeforePaint = current();
    await frames(3);
    const shared = reset();
    const sharedCapsule = current();
    // Check both independent ResizeObserver boxes on a retained target.
    targets[2].style.paddingLeft = "6px";
    await frames(5);
    const contentResized = reset().paints > 0;
    targets[2].style.width = "68px";
    targets[2].style.paddingLeft = "10px";
    await frames(5);
    const borderResized = reset().paints > 0;
    replace(layers.filter(layer => layer !== duplicate));
    await frames(4);
    const retire = reset();
    targets[1].style.width = "100px";
    await frames(4);
    const retiredPaints = reset().paints;
    const restored = targets[1].style;
    const cornersRestored = restored.borderTopLeftRadius === "15px" &&
      restored.getPropertyPriority("border-top-left-radius") === "important" &&
      restored.borderBottomRightRadius === "2px 3px" && !restored.borderBottomLeftRadius && !restored.borderTopRightRadius;
    replace([...layers,defaultGlassLayer(targets[1])]);
    await frames(4);
    const rejoin = reset();
    const rejoined = current();
    // A host edit must still be corrected even if the intended shape was
    // identical on the previous frame. Keep unrelated inline styles intact.
    targets[0].style.width = "73px";
    targets[0].style.borderRadius = "4px";
    surface.invalidateLayout();
    await frames(3);
    const repaired = current();
    // Only scrolls under the requested source can move this surface.
    // Switching the source or retiring a layer must release its shadow root.
    const host = main.appendChild(document.createElement("div"));
    const root = host.attachShadow({mode:"closed"});
    root.innerHTML = '<div style="height:44px;overflow:auto"><button style="height:200px"></button></div>';
    const pane = root.firstChild;
    const scrolls = [];
    for (const next of [
      {scrollSource:window,layers:[...layers,defaultGlassLayer(pane.firstChild)]},
      {scrollSource:targets[0]}, {scrollSource:host}, {scrollSource:null}, {scrollSource:document}, {layers},
    ]) {
      surface.setLayout(next);
      await frames(4);
      reset();
      pane.scrollTop += 8;
      await frames(4);
      scrolls.push(reset().paints);
    }
    surface.destroy();
    const replacementRestored = targets[0].style.borderRadius === "7px" && targets[0].style.width === "73px";
    return {redraw,reorder,replacement,shared,retire,rejoin,retainedFocus,capsules,sharedCapsule,scrolls,
      contentResized,borderResized,retiredPaints,cornersRestored,rejoined,replacementRestored,sharedBeforePaint,repaired};
  });

  // Simulate a long article with four independent, animated examples.
  await page.setViewportSize({width:390,height:844});
  const work = await page.evaluate(async baseline => {
    const {defaultGlassLayer,mountSurface} = await import("/index.mjs");
    document.body.replaceChildren();
    const tick = () => new Promise(resolve => requestAnimationFrame(resolve));
    const cards = Array.from({length:4}, () => {
      const host = document.body.appendChild(document.createElement("section"));
      host.style.cssText = "position:relative;height:1000px";
      host.innerHTML = "<canvas></canvas><canvas hidden></canvas><button>Try</button>";
      const [art,canvas,button] = host.children;
      const card = {art,canvas,button,paints:0};
      card.surface = mountSurface({art,canvas,layers:[defaultGlassLayer(button)],
        onState({reason}) {card.reason = reason;},
        viewportMargin:baseline ? undefined : 0,eager:true,webgl:false,webgpu:false,paintBackdrop(){card.paints++;}});
      return card;
    });
    const wait = async test => {
      for (let i=0;i<100;i++) { await tick(); if (test()) return; }
      throw Error("Unexpected active surfaces " + cards.map(c => c.art.width));
    };
    const [first,next,third,tail] = cards;
    const asleep = c => c.art.width === 1 && c.canvas.width === 1;
    await wait(() => first.paints > 0);
    const startup = cards.map(c => c.paints);
    for (const c of cards) c.paints = 0;
    for (let i=0;i<32;i++) {
      for (const c of cards) c.surface.invalidate();
      await tick();
    }
    const paints = cards.map(c => c.paints);
    if (!baseline) {
      for (const viewportMargin of [-1,0.5,Infinity]) {
        try { next.surface.setLayout({viewportMargin}); }
        catch (e) { if (e instanceof RangeError) continue; throw e; }
        throw Error("Accepted an invalid viewport margin");
      }
      next.surface.setLayout({viewportMargin:200});
      await wait(() => next.paints > 0);
      next.surface.setSuspended(true);
      next.button.focus();
      await wait(() => asleep(first));
      if (!asleep(next) || document.activeElement !== next.button) throw Error("Lost suspension or focus");
      next.surface.setSuspended(false);
      await wait(() => next.art.width > 1);
      next.surface.setLayout({viewportMargin:0});
      const source = {backdropKey:() => 1,paintBackdrop(){first.paints++;}};
      first.surface.setBackdrop(source);
      third.surface.setLayout({viewportMargin:undefined});
      await wait(() => third.paints > 0);
      if (first.paints !== paints[0]) throw Error("Repainted hidden source");
      third.surface.setLayout({viewportMargin:0});
      third.surface.setBackdrop(null);
      tail.surface.destroy();
      scrollTo(0,0);
      await wait(() => first.paints === paints[0]+1 && asleep(next));
      scrollTo(0,2200);
      await wait(() => asleep(first));
      scrollTo(0,0);
      await wait(() => first.paints === paints[0]+2);
      if (!asleep(third) || tail.paints) throw Error("Revived inactive surface");

      // Losing the source while stopped must stay quiet. An owner that
      // returns before restoration needs the loss reason, even without a frame.
      let presents = 0;
      first.surface.setLayout({layers:[{target:first.button,present(){presents++;}}]});
      for (const suspend of [true,false]) {
        if (suspend) first.surface.setSuspended(true);
        else first.surface.setBackdrop(null);
        const before = first.paints;
        presents = 0;
        first.reason = undefined;
        first.art.dispatchEvent(new Event("contextlost"));
        if (presents || first.reason !== undefined) throw Error("Notified a stopped surface");
        if (suspend) first.surface.setSuspended(false);
        else first.surface.setBackdrop(source);
        await tick();
        if (first.reason !== "backdrop-lost" || first.paints !== before || !asleep(first))
          throw Error("Missing backdrop loss on return");
        first.reason = undefined;
        first.surface.setBackdrop(source);
        if (first.reason !== undefined) throw Error("Repeated backdrop loss on replacement");
        first.art.dispatchEvent(new Event("contextrestored"));
        await wait(() => first.paints === before+1 && first.reason === null);
      }
    }
    for (const c of cards) c.surface.destroy();
    return {startup,paints};
  },!!flag);
  assert.deepEqual(work.paints,flag ? [32,32,32,32] : [32,0,0,0]);
  if (!flag) assert.deepEqual(work.startup.slice(1),[0,0,0]);
  return {...lifetime,work};
}

const runs = [];
for (const engine of [chromium,firefox,webkit]) {
  const browser = await engine.launch();
  try {
    const r = await replay(browser);
    assert(r.retainedFocus && r.capsules && r.sharedCapsule && r.rejoined && r.repaired);
    assert(r.contentResized && r.borderResized && !r.retiredPaints);
    assert.equal(r.redraw.paints,32);
    assert(r.reorder.paints >= 24);
    if (!flag) {
      assert.deepEqual(r.scrolls,[1,0,1,0,1,0]);
      for (const key of ["redraw","reorder","replacement","shared"]) {
        assert.equal(r[key].observe,0);
        assert.equal(r[key].unobserve,0);
      }
      for (const key of ["redraw","reorder"]) assert.equal(r[key].radiusWrites,0);
      assert.equal(r.retire.unobserve,2);
      assert.equal(r.rejoin.observe,2);
      assert(r.cornersRestored && r.replacementRestored && r.sharedBeforePaint);
      assert.equal(r.reorder.paints,24);
      assert.equal(r.shared.radiusWrites,0);
      assert.equal(r.retire.observe,0);
      assert.equal(r.rejoin.unobserve,0);
    }
    runs.push({engine:engine.name(),version:browser.version(),...r});
  } finally { await browser.close(); }
}
console.log(JSON.stringify({module:basename(folder),runs},null,2));
