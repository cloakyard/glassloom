// Run on ports/web or on the extracted glassloom-<digest> module directory.
import assert from "node:assert/strict";
import {readFile} from "node:fs/promises";
import {join} from "node:path";
import {chromium, firefox, webkit} from "playwright";
import {tabKey} from "./tab-key.mjs";

const folder = process.argv[2] ?? "ports/web";
const baseline = process.argv[3] === "--before";
const near = (actual, expected, tolerance=.04) =>
  assert(Math.abs(actual-expected) <= tolerance, actual+" differs from "+expected);

async function install(page, dir) {
  await page.route("https://toolbar.test/**", async route => {
    const file = new URL(route.request().url()).pathname.slice(1);
    if (!file) return route.fulfill({contentType:"text/html",body:
      '<!doctype html><meta name="viewport" content="width=device-width, initial-scale=1">' +
      '<link rel="stylesheet" href="/layout.css"><style>body {margin:0;color-scheme:light dark}</style>' +
      '<div class="gl-toolbar" role="group" aria-label="Places"></div>'});
    if (!/^[a-z-]+\.(css|mjs)$/.test(file)) return route.abort();
    return route.fulfill({contentType:file.endsWith(".css") ? "text/css" : "text/javascript",
      body:await readFile(join(folder,file))});
  });
  await page.goto("https://toolbar.test/");
  await page.evaluate(async dir => {
    const {mountToolbar} = await import("/toolbar.mjs");
    const bar = document.querySelector(".gl-toolbar");
    bar.dir = dir;
    let control;
    window.trial = (width, commands, options={}, title=false) => {
      control?.destroy();
      bar.replaceChildren();
      bar.style.width = width+"px";
      window.actions = [];
      if (title) {
        const text = bar.appendChild(document.createElement("strong"));
        text.dataset.toolbarTitle = "";
        text.textContent = "Places";
      }
      for (const [names,gap,priority=0] of commands) {
        const group = bar.appendChild(document.createElement("div"));
        group.className = "gl-control-group";
        group.setAttribute("role","group");
        group.setAttribute("aria-label",names.join(" / "));
        group.dataset.priority = priority;
        if (gap!==null) group.dataset.spacer = gap;
        for (const name of names) {
          const button = group.appendChild(document.createElement("button"));
          button.setAttribute("aria-label",name);
          button.disabled = name==="Copy";
          button.onclick = () => actions.push(name);
        }
      }
      const more = bar.appendChild(document.createElement("button"));
      more.setAttribute("aria-label","More");
      more.dataset.more = "";
      more.hidden = true;
      control = mountToolbar(bar,options);
      window.tool = control;
    };
    window.geometry = () => {
      const box = bar.getBoundingClientRect();
      const controls = [...bar.querySelectorAll(".gl-control-group > button,[data-more]")]
        .filter(b=>b.getClientRects().length);
      const boxes = controls.map(b=>b.getBoundingClientRect());
      const left = boxes.map(b=>dir==="rtl" ? box.right-b.right : b.left-box.left);
      return {width:box.width, labels:controls.map(b=>b.getAttribute("aria-label")),
        focus:document.activeElement.getAttribute("aria-label"),
        gaps:left.slice(1).map((x,i)=>x-left[i]-boxes[i].width),
        insets:[left[0],box.width-left.at(-1)-boxes.at(-1).width],
        sizes:boxes.map(b=>[b.width,b.height]),
        hits:boxes.every((b,i)=>document.elementFromPoint(b.x+b.width/2,b.y+b.height/2)===controls[i])};
    };
  },dir);
}

// Drop a middle group before the final one. Its successor owns a flexible
// gap, even when the removed group was the only command of lower priority.
async function resize(page) {
  const records = await page.evaluate(async () => {
    const bar = document.querySelector(".gl-toolbar");
    trial(460,[[["Previous"],null],[["Pin","Share"],"flexible",-1],[["Next"],"flexible"]],
      {titleWidth:60,trailing:false,metrics:{diameter:44}},true);
    bar.querySelector('[aria-label="Pin"]').focus();
    const rows = [geometry()];
    const frame = () => new Promise(r=>requestAnimationFrame(r));
    for (const width of [260,230,160,260,305,317,460]) {
      await frame();
      bar.style.width = width+"px";
      // Only ResizeObserver can reflow the bar. Read the first following
      // animation callback, then ensure a second callback leaves it alone.
      await frame();
      const first = geometry();
      await frame();
      if (JSON.stringify(first)!==JSON.stringify(geometry())) throw Error("Late reflow at "+width);
      rows.push(first);
    }
    return rows;
  });
  if (baseline) {
    assert(records[1].insets[1]<0,"Expected the old stale flex gap");
    return records[1];
  }
  const names = [
    ["Previous","Pin","Share","Next"],
    ["Previous","Next","More"],
    ["Previous","More"],
    ["More"]
  ];
  for (const [index,kind] of [0,1,2,3,1,1,0,0].entries()) {
    const row = records[index];
    assert.deepEqual(row.labels,names[kind]);
    assert.equal(row.focus,kind===0 ? "Pin" : "More");
    assert(row.hits && row.sizes.every(([w,h])=>w===44 && h===44));
    near(row.insets[1],8);
    if (kind===1) {
      near(row.gaps[0],row.width-232);
      near(row.gaps[1],8);
    }
  }
  return {frames:records.length-1,firstCollapse:records[1]};
}

async function commands(page) {
  const samples = await page.evaluate(() => {
    const bar = document.querySelector(".gl-toolbar");
    // A leading spacer is orphaned. The first *visible* group starts at
    // the configured edge even when a whole group becomes hidden.
    trial(402,[[["Back"],90],[["Edit"],"flexible"],[["Copy"],10.5],[["Add"],"flexible"]],
      {metrics:{leadingInset:17,trailingInset:19,flexibleGap:9}});
    const initial = geometry();
    const result = [];
    for (const width of [402,820,393.5,402]) {
      bar.style.width = width+"px";
      tool.refresh({live:true});
      result.push(geometry());
    }
    const back = bar.querySelector('[aria-label="Back"]').querySelector("button");
    back.hidden = true;
    tool.refresh();
    const hidden = geometry();
    back.hidden = false;
    tool.refresh();
    if (JSON.stringify(initial)!==JSON.stringify(geometry())) throw Error("Lost leading group");
    return {result,hidden};
  });
  for (const row of samples.result) {
    assert(row.hits && row.sizes.every(([w,h])=>w===44 && h===44));
    assert.deepEqual(row.insets,[17,19]);
    assert.deepEqual(row.labels,["Back","Edit","Copy","Add"]);
    near(row.gaps[0],(row.width-36-176-10.5)/2);
    near(row.gaps[1],10.5);
    near(row.gaps[2],row.gaps[0]);
  }
  assert.deepEqual(samples.hidden.insets,[17,19]);
  assert.deepEqual(samples.hidden.gaps,[10.5,223.5]);
  const group = page.getByRole("group",{name:"Places",exact:true});
  const tab = await tabKey(page);
  const button = name => group.getByRole("button",{name,exact:true});
  assert.equal(await group.getByRole("button").count(),4);
  assert(await button("Copy").isDisabled());
  await button("Back").focus();
  for (const name of ["Edit","Add"]) {
    await page.keyboard.press(tab);
    assert.equal(await page.evaluate(()=>document.activeElement.getAttribute("aria-label")),name);
  }
  await page.keyboard.press("Space");
  await button("Edit").tap();
  const back = await button("Back").boundingBox(), edit = await button("Edit").boundingBox();
  await page.touchscreen.tap((back.x+edit.x+back.width)/2,back.y+22);
  await button("Back").click();
  assert.deepEqual(await page.evaluate(()=>actions),["Add","Edit","Back"]);
  const clean = await page.evaluate(()=>{
    tool.destroy();
    const bar = document.querySelector(".gl-toolbar");
    return !bar.style.paddingInline && !bar.querySelector("dialog") &&
      [...bar.querySelectorAll(".gl-control-group")].every(g=>!g.hidden && !g.style.marginInlineStart);
  });
  assert(clean);
  return {resizes:samples.result.length,hidden:samples.hidden.gaps,actions:["Add","Edit","Back"]};
}

// A split pane crosses the two spacing regimes without a viewport resize.
// Include one point on each side of both breakpoints and run back through them.
async function sweep(page) {
  const stats = await page.evaluate(() => {
    const bar = document.querySelector(".gl-toolbar");
    trial(519,[[["Begin"],null],[["Pause"],"flexible"],[["Finish"],"flexible"]],
      {placement:"bottomBar"});
    bar.querySelector('button[aria-label="Pause"]').focus();
    const widths = Array.from({length:183},(_,i)=>519+i);
    let previous, maxStep = 0, maxOffset = 0;
    const samples = [...widths,...widths.slice(0,-1).reverse()];
    for (const width of samples) {
      bar.style.width = width+"px";
      tool.refresh({live:true});
      const {gaps,insets,focus,hits} = geometry();
      if (!hits || gaps.length!==2 || focus!=="Pause") throw Error("Dropped center at "+width);
      const center = insets[0]+66+gaps[0];
      maxOffset = Math.max(maxOffset,Math.abs(center-width/2),Math.abs(insets[0]-insets[1]));
      if (previous!==undefined) maxStep = Math.max(maxStep,Math.abs(insets[0]-previous));
      previous = insets[0];
    }
    return {samples:samples.length,maxStep,maxOffset};
  });
  assert(stats.maxStep>0 && stats.maxStep<=.14 && stats.maxOffset<=.04,JSON.stringify(stats));
  return stats;
}

const reference = [];
if (!baseline) {
  for (const model of ["iPhone-17","iPad-A16"]) {
    const file = new URL("../../evidence/verification/mobile-bars/"+model+".json",import.meta.url);
    const recorded = JSON.parse(await readFile(file));
    assert.equal(recorded.model,model);
    assert.deepEqual(Object.keys(recorded.modes).sort(),["dark","light","rtl"]);
    for (const [mode,{frames,conditions}] of Object.entries(recorded.modes)) {
      assert.equal(conditions.rtl,mode==="rtl");
      assert.equal(conditions.dark,mode==="dark");
      reference.push({model,mode,frames});
    }
  }
  assert.equal(reference.length,6);
}

async function native(page, dir, mode) {
  const comparisons = [];
  // Compare horizontal command centers with AX frames, keeping the larger Web
  // touch hit boxes. Vertical placement belongs to the host's safe-area bar.
  for (const sample of reference) {
    if (sample.mode!==(dir==="rtl" ? "rtl" : mode) || (dir==="rtl" && mode==="dark")) continue;
    const width = sample.frames.separate.navigationBar.frame[2];
    assert(width>300 && width<=900);
    const states = ["separate","joined","split"];
    for (const placement of ["topBarTrailing","bottomBar"]) {
      const top = placement==="topBarTrailing";
      const labels = top ? ["Write","Flag","Add"] : ["Begin","Pause","Finish"];
      const rows = await page.evaluate(async ({placement,width,top,labels})=>{
        const [a,b,c] = labels;
        trial(width,top ? [[[a,b],null],[[c],null]] :
          [[[a],null],[[b],"flexible"],[[c],"flexible"]],{placement});
        const bar = document.querySelector(".gl-toolbar");
        const groups = bar.querySelectorAll(".gl-control-group");
        const final = groups[groups.length-1].querySelector("button");
        const frame = () => new Promise(r=>requestAnimationFrame(r));
        bar.querySelector('button[aria-label="'+b+'"]').focus();
        const rows = [geometry()];
        for (const join of [true,false]) {
          if (top) groups[join ? 0 : 1].append(final);
          tool.refresh();
          const first = geometry();
          await frame();
          if (JSON.stringify(first)!==JSON.stringify(geometry())) throw Error("Stale spacer");
          rows.push(first);
        }
        return rows;
      },{placement,width,top,labels});
      assert.deepEqual(rows[0],rows[2]);
      const runs = [];
      for (const [i,row] of rows.entries()) {
        assert.equal(row.focus,labels[1]);
        assert.deepEqual(row.labels,labels);
        assert(row.hits && row.sizes.every(([w,h])=>w===44 && h===44));
        const expected = labels.map(name=>{
          const {frame:[x,,w],enabled} = sample.frames[states[i]][name];
          assert(enabled && w>0 && x>=0 && x+w<=width);
          return dir==="rtl" ? width-x-w/2 : x+w/2;
        });
        let center = row.insets[0] + 22;
        const actual = [center,...row.gaps.map(gap=>center+=44+gap)];
        const deltas = actual.map((x,j)=>Number((x-expected[j]).toFixed(3)));
        for (const delta of deltas) near(delta,0,2);
        runs.push({state:states[i],actual,deltas});
      }
      await page.evaluate(()=>{actions.length=0;});
      for (const name of labels) await page.getByRole("button",{name,exact:true}).tap();
      assert.deepEqual(await page.evaluate(()=>actions),labels);
      comparisons.push({model:sample.model,placement,width,runs});
    }
  }
  return comparisons;
}

// A keyboard and mouse can use the same placements. Explicit metric
// overrides win even when a resize moves the bar to a new size class.
async function pointerOnly(browser) {
  const page = await browser.newPage({hasTouch:false});
  try {
    await install(page,"ltr");
    const sizes = await page.evaluate(() => {
      const bar = document.querySelector(".gl-toolbar");
      const result = [];
      for (const placement of ["topBarTrailing","bottomBar"]) {
        trial(402,[[["Back"],null],[["Next"],"flexible"]],{placement,metrics:{trailingInset:18}});
        const first = geometry();
        bar.style.width = "820px";
        tool.refresh();
        result.push([first,geometry()]);
      }
      return result;
    });
    for (const row of sizes.flat()) {
      assert(row.hits && row.sizes.every(([w,h])=>w===44 && h===44));
      near(row.insets[1],18);
    }
    await page.getByRole("button",{name:"Next"}).click();
    assert.deepEqual(await page.evaluate(()=>actions),["Next"]);
    return sizes.flat().length;
  } finally {await page.close();}
}

const report = {};
for (const engine of [chromium,firefox,webkit]) {
  const browser = await engine.launch();
  try {
    const data = report[engine.name()] = {version:browser.version(),runs:[]};
    if (!baseline) data.pointerOnly = await pointerOnly(browser);
    for (const dir of ["ltr","rtl"]) for (const mode of ["light","dark"]) {
      const errors = [];
      const page = await browser.newPage({hasTouch:true,viewport:{width:900,height:640},colorScheme:mode,
        reducedMotion:mode==="light" ? "no-preference" : "reduce"});
      page.on("pageerror",e=>errors.push(e.message));
      await install(page,dir);
      const transition = await resize(page);
      const custom = baseline ? undefined : await commands(page);
      const pane = baseline ? undefined : await sweep(page);
      const mobile = baseline ? undefined : await native(page,dir,mode);
      data.runs.push({dir,mode,transition,custom,pane,mobile});
      assert.deepEqual(errors,[]);
      await page.close();
    }
  } finally { await browser.close(); }
}
console.log(JSON.stringify(report,null,2));
