import assert from "node:assert/strict";
import {spawnSync} from "node:child_process";
import {EventEmitter,on} from "node:events";
import {mkdir,mkdtemp,readFile,rename,rm,writeFile} from "node:fs/promises";
import {dirname,join} from "node:path";
import {tmpdir} from "node:os";
import {test} from "node:test";
import {fileURLToPath} from "node:url";
import {catalog,launch,openScene,inspectScene} from "./inspect/browser.mjs";
import {build,sha256,sources,stylePatch} from "./inspect/package.mjs";
import {runSession} from "./inspect/session.mjs";

const root = fileURLToPath(new URL("../../",import.meta.url));
const options = {scene:"audio/volume",scenario:"step-right",capture:"always",renderer:"webgpu",
  viewport:{width:390,height:520},scale:2,appearance:"light"};
const input = await sources(root);
const bundle = await build(input);

test("the CLI advertises only registered scenarios and rejects unsupported targets",() => {
  const cli = (...args) => spawnSync(process.execPath,[join(root,"site/scripts/inspect.mjs"),...args],{encoding:"utf8"});
  const list = cli("list","--json");
  assert.equal(list.status,0);
  assert.deepEqual(JSON.parse(list.stdout).scenes,catalog);
  for (const args of [["run","toString"],["run","audio/volume","--scenario","eval"],
    ["run","audio/volume","--backend","macos"],
    ["run","audio/volume","--adapter","hardware","--renderer","opaque"],
    ["run","audio/volume","--adapter","unknown"],["watch","audio/volume","--viewport","9999x9999"]])
    assert.equal(cli(...args).status,2);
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
        } finally { await host.context.close(); }
      });
    }
  }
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
