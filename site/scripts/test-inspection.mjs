import assert from "node:assert/strict";
import {spawnSync} from "node:child_process";
import {EventEmitter,on} from "node:events";
import {mkdir,mkdtemp,readFile,rename,rm,utimes,writeFile} from "node:fs/promises";
import {dirname,join} from "node:path";
import {tmpdir} from "node:os";
import {test} from "node:test";
import {fileURLToPath} from "node:url";
import {catalog,launch,openScene,inspectScene} from "./inspect/browser.mjs";
import {build,sha256,sources,stylePatch} from "./inspect/package.mjs";
import {compareRepaint} from "./inspect/repaint.mjs";
import {runSession} from "./inspect/session.mjs";

const root = fileURLToPath(new URL("../../",import.meta.url));
const options = {scene:"audio/volume",scenario:"step-right",capture:"always",renderer:"webgpu",
  viewport:{width:390,height:520},scale:2,appearance:"light"};
const input = await sources(root);
const bundle = await build(input);

test("guards detect same-size app and shared-file replacements with identical timestamps",async t=>{
  const work = await mkdtemp(join(tmpdir(),"glassloom-guard-"));
  t.after(()=>rm(work,{recursive:true,force:true}));
  for (const name of input.files.keys()) await mkdir(dirname(join(work,name)),{recursive:true});
  const app = join(work,"examples","inspect","local");
  await mkdir(app,{recursive:true});
  await writeFile(join(app,"index.html"),"<button></button>");
  const script = join(app,"app.mjs"), shared = join(work,"ports","web","input.mjs");
  async function replace(file,content) {
    const tmp = join(work,"edited.tmp");
    await writeFile(tmp,content);
    await utimes(tmp,100,100);
    await rename(tmp,file);
  }
  await replace(script,"a");
  await replace(shared,"b");
  const start = await sources(work,"local");
  assert.deepEqual([...start.files.keys()].sort(),["inspect.html","inspect.mjs","ports/web/input.mjs"]);
  for (const [path,previous] of [[script,"a"],[shared,"b"]]) {
    await replace(path,"c");
    assert.notEqual((await sources(work,"local")).id,start.id);
    await replace(path,previous);
    assert.deepEqual(await sources(work,"local"),start);
  }
  await rm(script);
  await assert.rejects(sources(work,"local"),/Incomplete fixture/);
});

test("registered apps can load the snapshotted Rust grid without an external server",async t => {
  const files = new Map(input.files);
  files.set("inspect.html",Buffer.from(`<!doctype html><meta charset="utf-8">
    <link rel="stylesheet" href="./glassloom/layout.css">
    <main style="width:160px;height:56px"><div>
      <div style="width:40px;height:16px"></div><div style="width:40px;height:16px"></div>
    </div></main><script type="module" src="./inspect.mjs"></script>`));
  files.set("inspect.mjs",Buffer.from(`import {loadIntrinsicGrid} from "./glassloom/index.mjs";
    const mount = await loadIntrinsicGrid();
    mount(document.querySelector("main"),{columns:2});`));
  const app = await build({files});
  assert.deepEqual(app.files.get(app.version+"/grid-core.wasm"),
    await readFile(join(root,"ports/web/grid-core.wasm")));
  const browser = await launch();
  t.after(()=>browser.close());
  const host = await openScene(browser,{...options,scene:"app/grid",renderer:"opaque"},app,app.id);
  await host.page.waitForSelector("main[data-gl-intrinsic]");
  const boxes = await host.page.locator("main > div > div").evaluateAll(
    cells=>cells.map(cell=>[cell.offsetLeft,cell.offsetTop,cell.offsetWidth,cell.offsetHeight]));
  assert.deepEqual(boxes,[[36,20,40,16],[84,20,40,16]]);
  assert.equal(host.errors,0);
  assert.equal(host.blocked,0);
});

test("the CLI advertises only registered scenarios and rejects unsupported targets",() => {
  const cli = (...args) => spawnSync(process.execPath,[join(root,"site/scripts/inspect.mjs"),...args],{encoding:"utf8"});
  const list = cli("list","--json");
  assert.equal(list.status,0);
  assert.deepEqual(JSON.parse(list.stdout).scenes,catalog);
  for (const args of [["run","toString"],["run","audio/volume","--scenario","eval"],
    ["run","audio/volume","--backend","macos"],
    ["run","audio/volume","--adapter","hardware","--renderer","opaque"],
    ["run","audio/volume","--adapter","unknown"],["run","audio/volume","--hz","60"],
    ["run","player/position","--hz","144"],["watch","audio/volume","--viewport","9999x9999"]])
    assert.equal(cli(...args).status,2);
  const matrix = join(root,"site/scripts/check-inspection-contacts.mjs");
  const skipped = spawnSync(process.execPath,[matrix,"--scenario","step-right"],{encoding:"utf8"});
  assert.equal(skipped.status,2);
  assert.match(skipped.stderr,/Unknown contact scenario/);
});

test("a software canvas cannot satisfy the hardware WebGPU check",async t => {
  const browser = await launch("software");
  t.after(() => browser.close());
  const config = {...options,adapter:"hardware"};
  const host = await openScene(browser,config,bundle,bundle.id);
  await assert.rejects(inspectScene(host,config,async () => {}),{
    status:"unsupported",message:"hardware-adapter-unconfirmed"
  });
});

test("mixed HTML or module changes cannot take the live stylesheet path",() => {
  const files = new Map(bundle.files);
  const html = files.get("index.html").toString();
  files.set("index.html",Buffer.from(html.replace("</style>","</STYLE><div></div><style></style>")));
  assert.equal(stylePatch(bundle,{files}),undefined);
  files.set("index.html",Buffer.from(html.replace("</style>","body{margin:1px}</style>")));
  assert(stylePatch(bundle,{files}));
  files.set("app.mjs",Buffer.from("// changed"));
  assert.equal(stylePatch(bundle,{files}),undefined);
});

test("all registered keyboard, mouse and touch paths produce named frames",async t => {
  const browser = await launch();
  t.after(() => browser.close());
  for (const [scene,definition] of Object.entries(catalog)) {
    for (const scenario of definition.scenarios) {
      await t.test(scene+" "+scenario,async () => {
        const config = {...options,scene,scenario,capture:"frames"};
        const host = await openScene(browser,config,bundle,bundle.id);
        try {
          const result = await inspectScene(host,config,async () => {});
          assert.deepEqual(result.failures,[]);
          assert.equal(result.backend,"WebGPU");
          for (const {phase} of result.observations.checkpoints) assert(result.images.has(phase),phase);
          assert(new Set([...result.images.values()].map(sha256)).size > 1,"expected a visible transition");
          if (scene==="scroll/soundings") {
            // The normal pair shares one shadow composition. Only the
            // forced artwork repaint may change the frame between captures.
            const points = result.observations.checkpoints;
            const i = points.findIndex(p=>p.phase==="scrolled");
            const pair = points.slice(i-1,i+3);
            assert.deepEqual(pair.map(p=>p.phase),["scrolled-no-shadow","scrolled","fresh","fresh-no-shadow"]);
            assert.deepEqual(pair.map(p=>p.fixed.shadow && p.moving.shadow),[false,true,true,false]);
            assert(pair.every(p=>p.scrollY===pair[0].scrollY));
            assert.equal(pair[0].frames,pair[1].frames);
            assert(pair[2].paints>pair[1].paints);
            assert.equal(pair[2].frames,pair[3].frames);
          }
        } finally { await host.context.close(); }
      });
    }
  }
});

test("virtual contacts preserve the binding and spring at 60 and 120 Hz",async t => {
  const browser = await launch();
  t.after(() => browser.close());
  for (const [scene,definition] of Object.entries(catalog)) {
    if (!definition.virtual) continue;
    for (const scenario of definition.scenarios) {
      const render = async (hz,reducedMotion) => {
        const config = {...options,scene,scenario,hz,reducedMotion,renderer:"opaque",capture:"never"};
        const host = await openScene(browser,config,bundle,bundle.id);
        try {
          // A slow browser paint must never advance a virtual control.
          // Make an escaped surface callback deterministic at the faster rate.
          if (hz===120 && !reducedMotion) await host.page.evaluate(() => {
            const request = window.requestAnimationFrame.bind(window);
            window.requestAnimationFrame = fn => request(time => fn(time+5000));
          });
          const {failures,observations} = await inspectScene(host,config,async () => {});
          assert.deepEqual(failures,[]);
          return observations.checkpoints;
        } finally { await host.context.close(); }
      };
      const base = await render(60,false), fast = await render(120,false), reduced = await render(120,true);
      for (const [i,point] of base.entries()) {
        for (const other of [fast[i],reduced[i]]) {
          assert.equal(other.value,point.value);
          assert.equal(other.ms,point.ms);
          assert.deepEqual(other.events,point.events);
        }
        for (const prop of ["width","height","center"])
          assert(Math.abs(point[prop]-fast[i][prop])<.05,scenario+" "+point.phase+" "+prop);
        assert.equal(reduced[i].width,reduced[0].width);
      }
    }
  }
});

test("player detects lost feedback, blocked grips and invisible glass",async t => {
  const browser = await launch();
  t.after(() => browser.close());
  for (const [scene,reason,mutate,scenario=catalog[scene].scenarios[0],reducedMotion=false] of [
    ["player/position","end.readout",() => { document.querySelector("#position").oninput = null; }],
    ["player/repeat","press.hit",() => {
      const b = document.querySelector(".gl-switch-thumb").getBoundingClientRect();
      const blocker = document.createElement("div");
      Object.assign(blocker.style,{position:"fixed",width:"6px",height:"6px",
        left:b.x+b.width/2-3+"px",top:b.y+b.height/2-3+"px"});
      document.body.append(blocker);
    }],
    ["player/play","held.readout",() => {
      document.querySelector("output").style.transform="translateY(-120vh)";
    }],
    ...[false,true].map(reduced => ["player/play",reduced ? "held.tint" : "third.carry",() => {
      document.addEventListener("pointerdown",event => {
        if (event.pointerId===3) event.stopImmediatePropagation();
      },true);
    },"triple-tap",reduced]),
    ...[false,true].map(reduced => ["player/position","caught.grips",() => {
      document.addEventListener("pointerdown",event => {
        if (event.pointerId===2) event.stopImmediatePropagation();
      },true);
    },"regrip",reduced]),
  ]) {
    const config = {...options,scene,scenario,reducedMotion,capture:"never",renderer:"opaque"};
    const host = await openScene(browser,config,bundle,bundle.id);
    try {
      await host.page.evaluate(mutate);
      const {failures} = await inspectScene(host,config,async () => {});
      assert(failures.some(c=>c.name===reason),reason);
    } finally { await host.context.close(); }
  }

  // Break the actual material in a disposable build, keeping the observer intact.
  const files = new Map(input.files), path = "ports/web/switch.mjs";
  const code = files.get(path).toString();
  assert.match(code,/lensOpacity:lift\*\(2-lift\)/);
  files.set(path,Buffer.from(code.replace("lensOpacity:lift*(2-lift)","lensOpacity:0")));
  const broken = await build({files});
  const config = {...options,scene:"player/repeat",scenario:"drag-on",capture:"never"};
  const host = await openScene(browser,config,broken,broken.id);
  try {
    const {failures} = await inspectScene(host,config,async () => {});
    assert(failures.some(c=>c.name==="held.opacity"));
  } finally { await host.context.close(); }
});

test("repaint comparison reports even a one-level change in one pixel",async () => {
  const {default:sharp} = await import("sharp");
  const png = value => sharp(Buffer.from([1,2,3,4,5,value]),{raw:{width:2,height:1,channels:3}}).png().toBuffer();
  const before = await png(6);
  assert.deepEqual(await compareRepaint(before,before),{changedPixels:0,maxChannelDelta:0});
  assert.deepEqual(await compareRepaint(before,await png(7)),{changedPixels:1,maxChannelDelta:1});
});

test("the first normal scroll capture waits for the restored shadows without recapturing",async t => {
  const browser = await launch();
  t.after(() => browser.close());
  const config = {...options,scene:"scroll/soundings",scenario:"wheel-overlap",capture:"frames"};
  const host = await openScene(browser,config,bundle,bundle.id);
  const {page} = host;
  try {
    // Count presentation opportunities after the first shadow override is
    // removed. Pixel rounding itself depends on the Chromium raster path.
    await page.evaluate(()=>{
      window.restoredFrames = 0;
      const observer = new MutationObserver(changes=>{
        if (!changes.some(c=>[...c.removedNodes].some(n=>
          n.nodeName==="STYLE" && n.textContent.includes("box-shadow")))) return;
        observer.disconnect();
        requestAnimationFrame(function tick() {
          if (++window.restoredFrames<4) requestAnimationFrame(tick);
        });
      });
      observer.observe(document.head,{childList:true});
    });
    const capture = page.screenshot.bind(page), frames = [];
    t.mock.method(page,"screenshot",async options=>{
      frames.push(await page.evaluate(()=>window.restoredFrames));
      return capture(options);
    });
    const {images,failures} = await inspectScene(host,config,async()=>{});
    assert.deepEqual(failures,[]);
    assert.equal(frames.length,images.size);
    const i = [...images.keys()].indexOf("scrolled");
    assert.equal(frames[i-1],0);
    assert(frames[i]>=2,"the first normal screenshot preceded shadow rasterization");
  } finally { await host.context.close(); }
});

test("a stale nested scroll and a wrong repaint cannot pass from DOM geometry alone",async t => {
  const browser = await launch();
  t.after(() => browser.close());
  const path = "site/scripts/inspect/fixtures/scroll.mjs";
  const config = {...options,scene:"scroll/soundings",scenario:"wheel-overlap",capture:"frames"};
  // First bypass scroll notifications entirely. Then keep the layout correct
  // but change the artwork on forced redraw, invisible to all DOM checks.
  for (const [from,to,expected] of [
    ['scrollSource:document.querySelector("main")','scrollSource:null',
      ["scrolled.backdrop","scrolled.moving.glassY","fresh.pixels"]],
    ['ctx.fillStyle = base;', 'ctx.fillStyle = generation ? "#583831" : base;',["fresh.pixels"]],
  ]) {
    const files = new Map(input.files);
    const code = files.get(path).toString();
    assert(code.includes(from));
    files.set(path,Buffer.from(code.replace(from,to)));
    const broken = await build({files});
    assert.equal(broken.version,bundle.version);
    assert.notEqual(broken.id,bundle.id);
    assert.equal(stylePatch(bundle,broken),undefined);
    const host = await openScene(browser,config,broken,broken.id);
    try {
      const result = await inspectScene(host,config,async()=>{});
      for (const name of expected) assert(result.failures.some(c=>c.name===name),name);
      assert.equal(result.observations.matchesFresh,false);
    } finally { await host.context.close(); }
  }
});

test("a scaled pre-resize chart fails even with correct contact and canvas geometry",async t => {
  const browser = await launch();
  t.after(() => browser.close());
  // Stretch the last unresized raster until the forced repaint. Keep the
  // new backing size, scroll offset, material measurements and inputs real.
  const path = "site/scripts/inspect/fixtures/scroll.mjs";
  const files = new Map(input.files);
  const source = files.get(path).toString();
  assert(source.includes("ctx.resetTransform();"));
  files.set(path,Buffer.from(source.replace("ctx.resetTransform();",`
    ctx.resetTransform();
    if (!generation && (!chart.cache || chart.cache.width===el.width)) {
      chart.cache = el.cloneNode();
      chart.cache.getContext("2d").drawImage(el,0,0);
    } else if (!generation) {
      ctx.drawImage(chart.cache,0,0,el.width,el.height);
    }
  `)));
  const broken = await build({files});
  const config = {...options,scene:"scroll/soundings",scenario:"touch-resize",capture:"frames"};
  const host = await openScene(browser,config,broken,broken.id);
  try {
    const {failures,observations} = await inspectScene(host,config,async()=>{});
    assert.deepEqual(failures.map(c=>c.name),["fresh.pixels","fresh.composite","resized.composite"]);
    assert(observations.repaint.withoutShadow.changedPixels>0);
    assert(observations.repaint.beforeCancel.changedPixels>0);
    const phases = Object.fromEntries(observations.checkpoints.map(p=>[p.phase,p]));
    assert.deepEqual(phases.panning.viewport,[390,520]);
    assert.deepEqual(phases.resized.viewport,[342,472]);
    assert.equal(phases.resized.input.touch.active,1);
    assert.equal(phases.scrolled.input.touch.cancel,1);
    assert.deepEqual(phases.final.actions,{fixed:0,moving:1});
  } finally { await host.context.close(); }
});

test("a pointer cancellation cannot stand in for an interrupted touch on resize",async t => {
  const browser = await launch();
  t.after(() => browser.close());
  const config = {...options,scene:"scroll/soundings",scenario:"touch-resize",renderer:"opaque",
    viewport:{width:240,height:240},scale:1,capture:"never"};
  const host = await openScene(browser,config,bundle,bundle.id);
  try {
    // Hide only the terminal touch event. The real scroll still cancelled
    // the pointer, and the next reverse pan and tap can both succeed.
    await host.page.evaluate(()=>window.addEventListener("touchcancel",e=>e.stopImmediatePropagation(),
      {capture:true,once:true}));
    const {failures,observations} = await inspectScene(host,config,async()=>{});
    assert(failures.some(c=>c.name==="scrolled.touch.active"));
    assert(failures.some(c=>c.name==="scrolled.touch.cancel"));
    assert(failures.every(c=>c.name.includes(".touch.")));
    const last = observations.checkpoints.at(-1);
    assert.equal(last.input.cancel,1);
    assert.deepEqual(last.actions,{fixed:0,moving:1});
  } finally { await host.context.close(); }
});

test("the editor cannot pass with broken selection or an occluded destination",async t => {
  const browser = await launch();
  t.after(() => browser.close());
  const config = {...options,scene:"editor/views",scenario:"key-return",renderer:"opaque",capture:"never"};
  for (const [reason,mutate] of [
    ["preview.ax",()=>document.querySelector("#preview").addEventListener("focus",event=>{
      event.target.setAttribute("aria-label","Wrong destination");
    })],
    ["initial.hit",()=>document.querySelector("#preview").style.pointerEvents="none"],
    ["preview.selected",()=>document.querySelector("#edit").addEventListener("keydown",e=>e.stopPropagation())],
  ]) {
    const host = await openScene(browser,config,bundle,bundle.id);
    try {
      await host.page.evaluate(mutate);
      const result = await inspectScene(host,config,async()=>{});
      assert(result.failures.some(c=>c.name===reason),reason);
      assert.equal(result.images.size,0);
    } finally { await host.context.close(); }
  }
});

for (const [layout,width,hold] of [["tablet",820,0],["phone",402,220]])
test(`a moving ${layout} search lens submits every step and stops at rest`,async t => {
  const browser = await launch();
  t.after(() => browser.close());
  for (const renderer of ["webgpu","webgl"]) for (const hz of [60,120]) {
    const config = {...options,scene:"coast/search",scenario:"back",renderer,viewport:{width,height:600},scale:1};
    const host = await openScene(browser,config,bundle,bundle.id);
    try {
      const backend = renderer==="webgpu" ? "WebGPU" : "WebGL 2";
      await host.page.waitForSelector('#coast[data-renderer="'+backend+'"]');
      const trace = await host.page.evaluate(async ({hz,renderer,hold})=>{
        await new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(resolve)));
        const frames=new Map();
        let id=0, count=0;
        const [api,method] = renderer==="webgpu"
          ? [GPUQueue.prototype,"submit"] : [WebGL2RenderingContext.prototype,"drawArrays"];
        const draw=api[method];
        const bar=document.querySelector(".bar");
        const field=bar.querySelector("[data-gl-search-field]");
        const position=()=>[bar.style.getPropertyValue("--gl-search-fold"),
          bar.style.getPropertyValue("--gl-search-grip")].join("/");
        let submitted;
        api[method]=function(...args) {
          if (++count===1) submitted=position();
          return draw.apply(this,args);
        };
        // Each callback sees the same timestamp. New callbacks cannot
        // run until the next frame, as in the browser's native loop.
        window.requestAnimationFrame=fn=>{frames.set(++id,fn);return id;};
        window.cancelAnimationFrame=n=>frames.delete(n);
        // A real tap queues the button's release before click starts
        // the transition. A script-only click misses this ordering.
        const button=field.querySelector("button");
        const start=performance.now()+hold;
        let now=start-hold;
        Object.defineProperty(performance,"now",{configurable:true,value:()=>now});
        for (const type of ["pointerdown","pointerup","click"]) {
          const e=new PointerEvent(type,{pointerId:1,pointerType:"touch",isPrimary:true,bubbles:true,
            button:0,buttons:type==="pointerdown"?1:0});
          Object.defineProperty(e,"timeStamp",{value:now});
          button.dispatchEvent(e);
          if (hold && type==="pointerdown") tick(0);
        }
        function tick(ms) {
          now=start+ms;
          count=0;
          for (const id of [...frames.keys()]) {
            const fn=frames.get(id);
            frames.delete(id);
            fn?.(now);
          }
          return count && submitted!==position() ? -1 : count;
        }
        const submits=[tick(1000/hz)];
        if (hold && field.getBoundingClientRect().height<=70) throw Error("Dropped the pressed face");
        if (hold) {
          // On the first phone frame the rail replaces the dock's canvas
          // artwork. The DOM must keep its selection tint without painting
          // a second background over the moving glass.
          const rail=bar.querySelector("[data-gl-tab-rail]");
          const dock=rail.querySelector(".gl-destinations");
          const face=getComputedStyle(dock.querySelector(".gl-selection-face"));
          const style=getComputedStyle(dock);
          const colors=document.createElement("canvas").getContext("2d");
          colors.fillStyle=style.getPropertyValue("--gl-tab-selection").trim();
          const expected=colors.fillStyle;
          colors.fillStyle=face.backgroundColor;
          if (!rail.hasAttribute("data-gl-live") || style.backgroundColor!=="rgba(0, 0, 0, 0)" ||
              style.boxShadow!=="none" || expected!==colors.fillStyle)
            throw Error("Search changed the tab material at handoff");
        }
        for (let i=2;i<=8;i++) submits.push(tick(i*1000/hz));
        tick(1500);
        // GL uses several draw calls to render one frame.
        const drawn=submits.map(n=>renderer==="webgpu" ? n===1 : n>0);
        return {drawn,idle:tick(2000),remaining:frames.size};
      },{hz,renderer,hold});
      assert.deepEqual(trace,{drawn:Array(8).fill(true),idle:0,remaining:0},renderer+" "+hz+" Hz");
    } finally { await host.context.close(); }
  }
});

test("tablet search catches a lost query when editing resumes",async t => {
  const browser = await launch();
  t.after(() => browser.close());
  const config = {...options,scene:"coast/search",scenario:"resume",renderer:"opaque",capture:"never",
    viewport:{width:820,height:1180},scale:1,reducedMotion:true};
  const host = await openScene(browser,config,bundle,bundle.id);
  try {
    await host.page.evaluate(()=>document.querySelector("#coast-query").addEventListener("blur",event=>{
      event.target.value="";
    },{once:true}));
    const result = await inspectScene(host,config,async()=>{});
    assert.deepEqual(result.failures.map(c=>c.name),["dismissed.query","reopened.query","final.query"]);
    assert.equal(result.images.size,0);
  } finally { await host.context.close(); }
});

test("a lost Search submission cannot pass without restoring the previous tab",async t => {
  const browser = await launch();
  t.after(() => browser.close());
  const config = {...options,scene:"coast/search",scenario:"submit",renderer:"opaque",capture:"never",
    viewport:{width:820,height:1180},scale:1,reducedMotion:true};
  const host = await openScene(browser,config,bundle,bundle.id);
  try {
    await host.page.evaluate(()=>document.querySelector("#coast-query").addEventListener("keydown",event=>{
      if (event.key==="Enter") {
        event.stopImmediatePropagation();
        event.preventDefault();
      }
    },true));
    const result = await inspectScene(host,config,async()=>{});
    for (const name of ["final.stage","final.story","final.lake"])
      assert(result.failures.some(c=>c.name===name),name);
    assert.equal(result.images.size,0);
  } finally { await host.context.close(); }
});

test("a changed value, stale document or protected surface cannot yield a passing capture",async t => {
  const browser = await launch();
  t.after(() => browser.close());
  const config = {...options,renderer:"opaque"};
  for (const [reason,mutate] of [
    ["document-identity",() => document.querySelector('meta[name="inspection-build"]').remove()],
    ["protected-content",() => document.body.attachShadow({mode:"open"})],
    ["protected-content",() => document.body.setAttribute("data-gl-private","")],
    ["observation-changed",() => {
      document.querySelector("#volume").addEventListener("input",() => {
        let left = 4;
        const change = () => {
          if (--left) requestAnimationFrame(change);
          else document.querySelector("#volume").value = "99";
        };
        requestAnimationFrame(change);
      });
    }],
  ]) {
    const host = await openScene(browser,config,bundle,bundle.id);
    try {
      await host.page.evaluate(mutate);
      await assert.rejects(inspectScene(host,config,async () => {}),{message:reason});
    } finally { await host.context.close(); }
  }
});

test("watch handles atomic edits, failed builds, duplicate targets and recovery",async () => {
  const work = await mkdtemp(join(tmpdir(),"glassloom-watch-"));
  const cancel = new AbortController();
  const bus = new EventEmitter();
  const lines = on(bus,"line",{signal:AbortSignal.timeout(90000)});
  let running;
  async function next(phase, status) {
    for (;;) {
      const {value:[report]} = await lines.next();
      if (report.status === "stale") continue;
      assert.equal(report.phase,phase,JSON.stringify(report));
      assert.equal(report.status,status,JSON.stringify(report));
      for (const artifact of report.artifacts ?? []) {
        const bytes = await readFile(join(work,artifact.path));
        assert.equal(artifact.sha256,sha256(bytes));
        assert.deepEqual([artifact.width,artifact.height],[780,1040]);
      }
      return report;
    }
  }
  try {
    for (const [name,bytes] of input.files) {
      const file = join(work,name);
      await mkdir(dirname(file),{recursive:true});
      await writeFile(file,bytes);
    }
    running = runSession(work,{...options,watch:true},line => bus.emit("line",line),cancel.signal);
    const start = await next("replay","passed");
    const html = "ports/web/example/index.html";
    const original = input.files.get(html).toString();
    async function replace(text) {
      await writeFile(join(work,"edited.tmp"),text);
      await rename(join(work,"edited.tmp"),join(work,html));
    }
    await replace(original.replace("</style>","label.gl-column {transform:translateY(3px)}</style>"));
    const moved = await next("preview","preview");
    assert.equal((await next("replay","passed")).matchesPreview,true);
    assert.notEqual(moved.artifacts[0].sha256,start.artifacts[0].sha256);
    await replace(original.replace("</style>","#volume { height:24px; min-height:24px }</style>"));
    const fast = await next("preview","preview");
    const fault = await next("replay","failed");
    assert.equal(fault.generation,fast.generation);
    assert.equal(fault.module,start.module);
    assert.notEqual(fault.build,start.build);
    assert(fault.failures.some(c => c.name === "layout.height" && c.actual === 24));
    assert.equal(fault.observations.value,51);
    await replace(original.replace("</main>",'<input id="volume" type="range"></main>'));
    const ambiguous = await next("replay","failed");
    assert(ambiguous.failures.some(c => c.name === "target.id" && c.actual === 2));
    assert.deepEqual(ambiguous.observations.checkpoints,[]);
    const shader = join(work,"shaders/glass.wgsl");
    await rename(shader,shader+".old");
    const failed = await next("replay","failed");
    assert.equal(failed.reason,"package-build");
    assert(!failed.artifacts && !failed.build);
    await replace(original);
    await rename(shader+".old",shader);
    const restored = await next("replay","passed");
    assert.equal(restored.session,start.session);
    assert.equal(restored.build,start.build);
    assert.equal(restored.artifacts[0].sha256,start.artifacts[0].sha256);
    // Save again between the provisional frame and clean confirmation.
    // The displaced build must never produce a success for this generation.
    await replace(original.replace("</style>","label.gl-column {transform:translateY(6px)}</style>"));
    const displaced = await next("preview","preview");
    await replace(original);
    const {value:[stale]} = await lines.next();
    assert.equal(stale.generation,displaced.generation);
    assert.equal(stale.status,"stale");
    assert(!stale.artifacts);
    const newest = await next("replay","passed");
    assert(newest.generation>displaced.generation);
    assert.equal(newest.build,start.build);
    assert.equal(newest.artifacts[0].sha256,start.artifacts[0].sha256);
  } finally {
    cancel.abort();
    await lines.return();
    try { await running; } finally { await rm(work,{recursive:true,force:true}); }
  }
});
