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
    return {readings, samples, reversedAt, idleFrames:test.frames-idle};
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
