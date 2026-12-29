// Test the actual shadow, CSS transition and resize paths. No manual
// surface.invalidate() between layout or animation steps.
export async function checkConcentricWindow(page) {
  const result = await page.evaluate(async () => {
    const host = document.querySelector(".gl-window"), holder = host.firstElementChild;
    const button = holder.querySelector("button");
    const next = () => new Promise(requestAnimationFrame);
    const readings = {};
    function radii() {
      const style = getComputedStyle(button);
      return [style.borderTopLeftRadius, style.borderTopRightRadius,
        style.borderBottomRightRadius, style.borderBottomLeftRadius].map(parseFloat);
    }
    async function wait(check, message) {
      const limit = performance.now()+4000;
      while (!check()) {
        if (performance.now() > limit) throw new Error(message+" "+radii().join(","));
        await next();
      }
    }
    async function expect(label, expected) {
      await wait(() => radii().every((r,i) => Math.abs(r-expected[i]) < .05), label);
      readings[label] = radii();
    }
    await expect("start", [30,30,30,30]);
    host.style.borderRadius = "52px 45px 11px 35px";
    await expect("uneven", [44,37,3,27]);
    button.style.transform = "translateX(4px)";
    await expect("offset", [40,37,3,23]);
    host.dir = "rtl";
    await expect("rtl", [44,33,0,27]);
    host.dir = "ltr";
    button.style.transform = "";
    host.style.borderRadius = "50%";
    await expect("percent", [72,72,72,72]);
    host.style.borderRadius = "38px";
    Object.assign(holder.style,{position:"absolute",inset:"0",borderRadius:"16px"});
    holder.setAttribute("data-gl-container","");
    await expect("nearest", [8,8,8,8]);
    holder.style.width = "176px";
    holder.style.borderRadius = "34px";
    await expect("resized", [26,10,10,26]);
    holder.style.width = "160px";
    await expect("parentOnly", [26,26,26,26]);
    holder.removeAttribute("data-gl-container");
    await expect("outerAgain", [30,30,30,30]);
    holder.style.width = "";
    const shadow = holder.attachShadow({mode:"open"});
    shadow.innerHTML = '<div data-gl-container style="border-radius:20px;width:100%;height:100%"><slot></slot></div>';
    button.remove();
    holder.append(button);
    await expect("slot", [12,12,12,12]);
    shadow.firstElementChild.removeAttribute("data-gl-container");
    await expect("shadowWindow", [30,30,30,30]);
    button.focus();
    const samples = [];
    const start = performance.now();
    test.sample = () => {
      const actual = radii()[0], parent = parseFloat(getComputedStyle(host).borderTopLeftRadius);
      samples.push([Math.round(performance.now()-start), +parent.toFixed(3), +actual.toFixed(3)]);
    };
    host.classList.add("moving");
    host.style.borderRadius = "62px";
    await wait(() => radii()[0] > 30.5 && radii()[0] < 53.5, "No intermediate frame");
    const reversedAt = radii()[0];
    host.style.borderRadius = "14px";
    await expect("reversed", [6,6,6,6]);
    host.style.borderRadius = "44px";
    await wait(() => radii()[0] > 6.5 && radii()[0] < 35.5, "No restart");
    host.classList.remove("moving");
    host.style.borderRadius = "38px";
    await expect("cancelled", [30,30,30,30]);
    test.sample = null;
    if (!samples.length || samples.some(([,parent,child]) => Math.abs(parent-child-8) > .08))
      throw new Error("Parent and child drift "+JSON.stringify(samples));
    if (button !== document.activeElement) throw new Error("Lost focus while changing corners");
    host.classList.add("decorative");
    for (let i=0; i<6; i++) await next();
    const idle = test.frames;
    for (let i=0; i<6; i++) await next();
    if (test.frames !== idle) throw new Error("Idle geometry loop");
    const idleFrames = test.frames-idle;
    // A CSS class update on the same path should reuse all observers.
    const beforeClass = test.frames;
    host.classList.add("retained-frame");
    for (let i=0; i<6; i++) await next();
    const classFrames = test.frames-beforeClass;
    if (classFrames !== 1) throw new Error("Unexpected unchanged-path paints "+classFrames);

    // An intermediate wrapper can translate without either endpoint
    // receiving a ResizeObserver notification or transition event.
    let tracked = 0, error = 0;
    test.sample = () => {
      const inset = button.getBoundingClientRect().left - host.getBoundingClientRect().left;
      error = Math.max(error, Math.abs(radii()[0] - (38-inset)));
      if (inset > 8.1 && inset < 19.9) tracked++;
    };
    holder.style.transition = "transform .42s linear";
    holder.style.transform = "translateX(12px)";
    await wait(() => Math.abs(radii()[0]-18) < .05, "Stale wrapper translation");
    test.sample = null;
    if (!tracked || error > .08 || document.activeElement !== button)
      throw new Error("Missed wrapper motion "+JSON.stringify({tracked,error}));
    holder.style.transition = holder.style.transform = "";
    await wait(() => radii()[0] === 30, "Wrapper did not return");

    // Detach for several frames, then move into a different window's shadow
    // tree. Moving straight back keeps the same button dimensions.
    const panel = document.createElement("div");
    panel.setAttribute("data-gl-container","");
    Object.assign(panel.style,{position:"absolute",inset:"0",borderRadius:"54px"});
    const root = panel.attachShadow({mode:"open"});
    root.innerHTML = "<style>button{appearance:none;position:absolute;border:none;padding:0;background:transparent}</style>";
    host.append(panel);
    button.remove();
    for (let i=0; i<5; i++) await next();
    root.append(button);
    const owners = [];
    async function owner(value) {
      await wait(() => radii().every(r => Math.abs(r-value)<.05), "Wrong host");
      owners.push(radii()[0]);
    }
    await owner(46);
    panel.style.borderRadius = "18px";
    await owner(10);
    holder.append(button);
    await owner(30);
    button.focus();
    for (let i=0; i<5; i++) await next();
    const beforeOld = test.frames;
    panel.style.borderRadius = "12px";
    for (let i=0; i<5; i++) await next();
    const oldFrames = test.frames-beforeOld;
    if (oldFrames || radii()[0] !== 30) throw new Error("Previous owner still active");
    panel.remove();
    host.classList.remove("retained-frame");
    const lifetime = {classFrames,tracked,error:+error.toFixed(4),owners,oldFrames};
    return {readings, samples, reversedAt, idleFrames, lifetime};
  });
  await page.emulateMedia({reducedMotion:"reduce"});
  const reduced = await page.evaluate(async () => {
    const host = document.querySelector(".gl-window"), button = host.querySelector("button");
    const next = () => new Promise(requestAnimationFrame);
    host.classList.remove("decorative");
    host.classList.add("moving");
    host.style.borderRadius = "44px";
    for (let i=0; i<4; i++) await next();
    const r = parseFloat(getComputedStyle(button).borderTopLeftRadius);
    if (r !== 36 || host.getAnimations().length) throw new Error("Reduced motion failed "+r);
    host.classList.remove("gl-window");
    for (let i=0; i<4; i++) await next();
    const parent = parseFloat(getComputedStyle(button).borderTopLeftRadius);
    if (parent !== 26) throw new Error("Missing direct parent fallback "+parent);
    test.replace(120);
    for (let i=0; i<4; i++) await next();
    const clamped = parseFloat(getComputedStyle(button).borderTopLeftRadius);
    if (clamped !== 72) throw new Error("Missing child size clamp "+clamped);
    const surface = test.surface;
    surface.setLayout({layers:[]});
    if (button.style.borderBottomLeftRadius !== "3px" || button.style.borderTopLeftRadius)
      throw new Error("Layer did not restore inline corners");
    for (let i=0; i<4; i++) await next();
    const n = test.frames;
    host.style.borderRadius = "8px";
    for (let i=0; i<4; i++) await next();
    if (test.frames !== n || button.style.borderBottomLeftRadius !== "3px")
      throw new Error("Retired host still requesting frames");
    return {radius:r, parent, clamped, retiredFrames:test.frames-n};
  });
  return {...result, reduced};
}

// Keep the measured explicit-host baseline independent of the automatic run.
// The offline check uses only Node built-ins and the recorded evidence.
if (process.argv.includes("--check")) {
  const {default:assert} = await import("node:assert/strict");
  const {readFile} = await import("node:fs/promises");
  const data = async path => JSON.parse(await readFile(new URL("../../evidence/verification/"+path,import.meta.url)));
  const expected = {
    start:[30,30,30,30], uneven:[44,37,3,27], offset:[40,37,3,23],
    rtl:[44,33,0,27], percent:[72,72,72,72], nearest:[8,8,8,8],
    resized:[26,10,10,26], parentOnly:[26,26,26,26], outerAgain:[30,30,30,30],
    slot:[12,12,12,12], shadowWindow:[30,30,30,30], reversed:[6,6,6,6], cancelled:[30,30,30,30],
  };
  function verify({samples,readings,reversedAt,idleFrames,reduced,lifetime}) {
    assert.deepEqual(Object.keys(readings).sort(),Object.keys(expected).sort());
    for (const [key,values] of Object.entries(expected)) {
      assert.equal(readings[key].length,4);
      for (let i=0;i<4;i++) assert(Math.abs(readings[key][i]-values[i]) < .05,key);
    }
    assert.equal(idleFrames,0);
    assert.equal(lifetime.classFrames,1);
    assert(Number.isInteger(lifetime.tracked) && lifetime.tracked > 0);
    assert(Number.isFinite(lifetime.error) && lifetime.error >= 0 && lifetime.error <= .08);
    assert.deepEqual(lifetime.owners,[46,10,30]);
    assert.equal(lifetime.oldFrames,0);
    assert.deepEqual(reduced,{radius:36,parent:26,clamped:72,retiredFrames:0});
    assert(reversedAt > 30.5 && reversedAt < 53.5);
    let last = 0, drift = 0;
    for (const [ms,parent,child] of samples) {
      assert(Number.isFinite(ms) && last <= ms);
      last = ms;
      drift = Math.max(drift, Math.abs(parent-child-8));
      assert(drift < .08);
    }
    const up = samples.findIndex(([, ,r]) => Math.abs(r-reversedAt) < .05);
    const down = samples.findIndex(([, ,r],i) => i > up && Math.abs(r-6) < .05);
    assert(up >= 0 && down > up && down < samples.length-1);
    assert.equal(samples.at(-1)[2],30);
    return drift;
  }
  let module, samples = 0, largest = 0, count = 0;
  for (const [name,length] of [["browser",10],["apple-gpu",4]]) {
    const source = await data("glass-shape-masks/"+name+".json");
    const current = await data("concentric-web/"+name+".json");
    assert.equal(current.os,source.os);
    assert.equal(current.host,source.host);
    assert.match(current.version,/^glassloom-[a-f0-9]{16}$/);
    module ??= current.version;
    assert.equal(current.version,module);
    assert.equal(current.runs.length,length);
    for (const [i,{inheritance,...run}] of current.runs.entries()) {
      assert.deepEqual(run,source.runs[i]);
      largest = Math.max(largest,verify(inheritance));
      samples += inheritance.samples.length;
      count++;
    }
    const state = current.runs[0].inheritance;
    for (const change of [
      row => row.samples[0][2] += 1, row => row.readings.rtl = row.readings.offset,
      row => row.idleFrames++, row => row.reduced.clamped = 120,
      row => row.reduced.retiredFrames++, row => row.samples.length = 0,
      row => row.lifetime.owners[0] = 0, row => row.lifetime.tracked = 0,
      row => row.lifetime.classFrames++, row => row.lifetime.oldFrames++,
    ]) {
      const row = structuredClone(state);
      change(row);
      assert.throws(() => verify(row),assert.AssertionError);
    }
  }
  const {before,after} = await data("concentric-web/observers.json");
  assert.notEqual(before.module,after.module);
  assert.equal(after.module,module);
  const engines = ["chromium","firefox","webkit"];
  for (const run of [before,after]) {
    assert.deepEqual(run.runs.map(row => row.engine),engines);
    for (const [i,row] of run.runs.entries()) {
      assert.equal(row.version,before.runs[i].version);
      assert.deepEqual(row.initial,{resize:3,mutation:3});
      assert.deepEqual(row.counts,run === before ? {resize:32,mutation:96} : {resize:0,mutation:0});
      assert.deepEqual(row.readings,Array.from({length:32},(_,i) => i%2 ? 30 : 34));
    }
  }
  console.log(module,count,"matching profiles,",samples,"motion samples, largest radius error",largest.toFixed(3),"CSS px");
}
