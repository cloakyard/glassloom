import assert from "node:assert/strict";

// Same CSS viewports as the independent editor studies in issue #25.
// Exercise the distributed controls together, without any product code.
const sizes = [
  [320,568],[375,812],[390,844],[430,932],[536,320],[568,320],[667,375],[844,390],
  [768,1024],[820,1180],[1024,768],[1280,720],[1366,768],[1440,900],[1920,1080],
  [699,930],[700,930],[701,930],[999,760],[1000,760],[1001,760],[1179,760],
  [1180,760],[1181,760],[850,459],[850,460],[850,461],[850,559],[850,560],
  [850,561],[390,370],
];

async function mount({src,labels,names}) {
  const {mountEditorLayout,mountIconRail,mountPrecisionField,mountTabDock} = await import(src);
  const writing = labels[0] === "Edit", photo = labels[0] === "Photo";
  const host = document.body.appendChild(document.createElement("main"));
  host.style.cssText = "position:fixed;inset:0;padding:14px;color-scheme:light dark";
  host.innerHTML = '<nav><div data-gl-section="views" role="tablist" aria-label="Views"></div></nav>' +
    '<section class="gl-stage"></section><aside class="gl-inspector"><h2></h2>' +
    '<div class="gl-body"></div><button>Apply</button></aside>';
  const [nav,stage,panel] = host.children;
  const body = panel.querySelector(".gl-body");
  panel.firstChild.textContent = names[2];
  const icon = () => document.createElementNS("http://www.w3.org/2000/svg","svg");
  labels.forEach((name,i) => {
    const button = document.createElement("button");
    button.id = "tab"+i;
    button.setAttribute("role","tab");
    const view = writing ? [panel,stage][i] : stage.appendChild(document.createElement("div"));
    view.setAttribute("role","tabpanel");
    button.setAttribute("aria-controls",view.id = "view"+i);
    button.append(icon(),name);
    nav.firstChild.append(button);
  });
  const layout = mountEditorLayout(host,{writing});
  const dock = mountTabDock(nav,{adaptive:{container:host,showTogether:writing}});
  const rail = mountIconRail(host,{container:host,section:writing,selected:"2",icon,
    items:names.map((label,i) => ({id:String(i),label})),
    strings:{title:"Tools",browse:"All",search:"Find",close:"Close",count:n => String(n)},
    onChoose:id => rail.update(id)});
  const field = writing ? null : mountPrecisionField(body,photo ?
    {label:"Exposure",unit:"EV",min:-3,max:3,step:.1,value:0} :
    {label:"Stroke width",unit:"pt",min:.5,max:10,step:.5,value:1});
  const text = field?.text ?? body.appendChild(document.createElement("textarea"));
  text.style.width = "100%";
  text.value = writing ? "Local draft" : "-";
  text.dispatchEvent(new Event("input",{bubbles:true}));
  text.focus();
  text.setSelectionRange(0,1);
  window.fixture = {host,nav,stage,panel,body,rail,dock,text,layout,destroy() {
    field?.destroy(); rail.destroy(); dock.destroy(); layout.destroy(); host.remove();
  }};
}

async function inspect() {
  // ResizeObserver delivers the new layout, then the indicator follows.
  await new Promise(done => requestAnimationFrame(() => requestAnimationFrame(() => requestAnimationFrame(done))));
  const {host,nav,stage,panel,body,rail,dock,text,layout} = window.fixture;
  const faults = [];
  const box = node => node.getBoundingClientRect();
  const groups = [rail.rail,nav,stage,panel].filter(node => !node.hidden);
  for (const [i,node] of groups.entries()) {
    const a = box(node);
    if (a.left < 0 || a.right > innerWidth || a.top < 0 || a.bottom > innerHeight ||
        a.height < 44 || a.width < 44) faults.push("bounds "+node.className);
    for (const other of groups.slice(i+1)) {
      const b = box(other);
      if (a.right > b.left && a.left < b.right && a.bottom > b.top && a.top < b.bottom)
        faults.push("collision "+node.className+" "+other.className);
    }
  }
  for (const n of [...groups,body]) {
    if (n.scrollWidth > n.clientWidth + 1) faults.push("clipping "+n.className);
  }
  for (const n of [rail.launcher,panel.lastChild,...nav.querySelectorAll("button")]) {
    if (nav.hidden && nav.contains(n)) continue;
    const r = box(n);
    if (r.width < 44 || r.height < 44 ||
        !n.contains(document.elementFromPoint(r.x+r.width/2,r.y+r.height/2))) faults.push("target "+n.outerHTML);
  }
  const writing = host.hasAttribute("data-gl-writing");
  if (nav.hidden !== (writing && layout.space === "wide") || (writing && stage.hidden !== !nav.hidden))
    faults.push("writing layout");
  if (!nav.hidden) {
    const active = box(nav.querySelector('[aria-selected="true"]')), marker = box(dock.indicator);
    if (["left","top","width","height"].some(k => Math.abs(active[k]-marker[k]) > 1)) faults.push("lens");
  }
  if (body.clientHeight < 44) faults.push("inspector body "+body.clientHeight);
  if (text !== document.activeElement || text.value !== (writing ? "Local draft" : "-") ||
      text.selectionStart !== 0 || text.selectionEnd !== 1) faults.push("draft");
  return faults;
}

// Composite the shipped style colors at both luminance extremes, including
// adjacent black and white pixels. Each translucent layer must keep its ink
// readable regardless of the color the shader supplies underneath it.
function contrast() {
  const {host,panel,nav,dock,rail,text} = fixture;
  const ctx = document.createElement("canvas").getContext("2d",{willReadFrequently:true});
  const css = node => getComputedStyle(node);
  const face = node => css(node).backgroundColor;
  function luminance(colors) {
    for (const color of colors) {
      ctx.fillStyle = color;
      ctx.fillRect(0,0,1,1);
    }
    const [r,g,b] = Array.from(ctx.getImageData(0,0,1,1).data,byte => {
      const v = byte/255;
      return v <= .04045 ? v/12.92 : ((v+.055)/1.055)**2.4;
    });
    return .2126*r + .7152*g + .0722*b;
  }
  const faults = [];
  const check = (name,ink,faces,minimum = 4.5) => {
    const a = luminance(faces), b = luminance([...faces,ink]);
    const ratio = (Math.max(a,b)+.05)/(Math.min(a,b)+.05);
    if (ratio < minimum) faults.push(name+" "+ratio.toFixed(2));
  };
  if (parseFloat(css(text).outlineWidth) < 2 || css(text).outlineStyle === "none") faults.push("focus ring");
  for (const live of [false,true]) {
    for (const el of [panel,nav,dock.indicator,rail.rail]) el.toggleAttribute("data-gl-live",live);
    for (const art of ["#000","#fff"]) {
      const tray = [art,face(panel)], field = [...tray,face(text)];
      check("heading",css(panel).color,tray);
      check("error",css(host.querySelector(".gl-precision small")).color,tray);
      check("field",css(text).color,field);
      check("focus",css(text).outlineColor,field,3);
      check("boundary",css(text).borderTopColor,tray,3);
      check("sidebar",css(rail.launcher).color,[art,face(rail.rail)]);
      for (const tab of nav.querySelectorAll("button")) {
        const bg = [art,face(nav)];
        // During tracking, the lens can cross either label.
        check("tab",css(tab).color,[...bg,face(tab)]);
        check("tab over lens",css(tab).color,[...bg,face(dock.indicator),face(tab)]);
      }
    }
  }
  return faults;
}

export async function checkLayouts(page,src,catalogs) {
  const errors = [];
  const record = error => errors.push(error.message);
  page.on("pageerror",record);
  for (const [i,labels] of [["Photo","Batch"],["Page","Grid"],["Edit","Preview"]].entries()) {
    await page.evaluate(mount,{src,labels,names:catalogs[i].split("|")});
    for (const colorScheme of ["light","dark"]) {
      await page.emulateMedia({colorScheme,reducedMotion:"reduce"});
      for (const [width,height] of sizes) {
        await page.setViewportSize({width,height});
        const faults = await page.evaluate(inspect);
        if (i === 0 && width === 820) faults.push(...await page.evaluate(contrast));
        if (faults.length) errors.push([labels[0],colorScheme,width,height,...faults]);
      }
    }
    await page.evaluate(() => { fixture.destroy(); delete window.fixture; });
  }
  page.off("pageerror",record);
  assert.deepEqual(errors,[]);
}
