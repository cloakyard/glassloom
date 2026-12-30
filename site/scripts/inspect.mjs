import {fileURLToPath} from "node:url";
import {parseArgs} from "node:util";
import {spawn} from "node:child_process";

const usage = `node site/scripts/inspect.mjs list [--backend web|macos] [--json]
node site/scripts/inspect.mjs tree|drive|verify SCENE [--target ID] [--at X,Y | --edges]
  Use drive for newline-delimited JSON on stdin. verify accepts one or more --target IDs.
  Add expect to a drive action to check the resulting controls, or send {"id":1,"op":"check","expect":{"play":{"visible":true}}}.
  Drive touches with touchStart, touchAdd, touchMove and touchEnd or touchCancel. Use touchStroke for a timed swipe.
  Add --edges to check the center and four edge midpoints of each target.
  Use a catalog scene, app/aperture or app/NAME from examples/inspect/NAME.
node site/scripts/inspect.mjs matrix player/position|player/repeat|player/play [--scenario NAME] [--hz 60|120]
node site/scripts/inspect.mjs diff [SCENE] --backend macos --against BASELINE --report FILE [--scenario NAME]
node site/scripts/inspect.mjs verify [SCENE] --backend macos --report FILE [--scenario NAME]
  (--target NAME | --node INDEX | --hitbox INDEX) [--stage NAME | --timeline] [--at X,Y | --edges]
node site/scripts/inspect.mjs query [SCENE] --backend macos --report FILE [--scenario NAME]
  [--stage NAME|--timeline] [--at X,Y] [--profile]
node site/scripts/inspect.mjs suite [SCENE] --backend macos [--jobs 1|2|3|4] [--tree]
  [--starter-src DIR] [--capture always|frames|failure|never]
node site/scripts/inspect.mjs run|watch SCENE --backend macos [--scenario NAME] [--tree]
  [--starter-src DIR] [--capture always|frames|failure|never] [--jsonl]
node site/scripts/inspect.mjs run|watch SCENE [--scenario NAME] [--backend web]
  [--renderer webgpu|webgl|opaque] [--adapter software|hardware]
  [--capture always|frames|failure|never]
  [--viewport WIDTHxHEIGHT] [--scale 1|2|3] [--appearance light|dark]
  [--reduced-motion] [--hz 60|120] [--jsonl]`;
const root = fileURLToPath(new URL("../../",import.meta.url));
const string = {type:"string"}, flag = {type:"boolean"};
const send = record => console.log(JSON.stringify(record));

function parse(catalog) {
  const {values,positionals:[command,scene,...rest]} = parseArgs({allowPositionals:true,options:{
    target:{type:"string",multiple:true},at:string,scenario:string,hz:string,backend:string,renderer:string,adapter:string,capture:string,viewport:string,scale:string,
    appearance:string,"reduced-motion":flag,edges:flag,json:flag,jsonl:flag,help:flag
  }});
  if (values.help) return {command:"help"};
  if (command === "list" && !scene && Object.keys(values).every(k => k === "json" || k === "jsonl" || (k === "backend" && values.backend === "web")))
    return {command};
  const interactive = ["drive","tree","verify"].includes(command);
  const local = interactive && /^app\/[a-z][a-z0-9-]{0,47}$/.test(scene);
  if (rest.length || (!interactive && !["run","watch","matrix"].includes(command)) ||
      (!local && !Object.hasOwn(catalog,scene))) return;
  if (command==="matrix" && !scene.startsWith("player/")) return;
  if (interactive && (values.scenario || values.hz)) return;
  if (command!=="verify" && (values.target!==undefined || values.at!==undefined)) return;
  if (values.edges && (command!=="verify" || values.at!==undefined)) return;
  if (command==="verify" && (!values.target?.every(id=>/^[A-Za-z][\w.-]{0,63}$/.test(id)) || (values.at!==undefined && values.target.length!==1))) return;
  if (values.at!==undefined && !/^-?\d{1,5}(?:\.\d+)?,-?\d{1,5}(?:\.\d+)?$/.test(values.at)) return;
  const definition = local ? {scenarios:["initial"]} : catalog[scene];
  const {scenario=definition.scenarios[0],renderer="webgpu",adapter="software",capture="always",scale="2",
    appearance="light",backend="web",viewport=scene.startsWith("editor/") || scene.startsWith("scroll/") || scene.startsWith("coast/") ? "390x844" : "390x520"} = values;
  if (values.hz !== undefined && (!definition.virtual || !["60","120"].includes(values.hz))) return;
  if (backend !== "web" || !definition.scenarios.includes(scenario) ||
      !["software","hardware"].includes(adapter) || (adapter === "hardware" && renderer !== "webgpu") ||
      !["always","frames","failure","never"].includes(capture) ||
      !["webgpu","webgl","opaque"].includes(renderer) || !["light","dark"].includes(appearance) ||
      !["1","2","3"].includes(scale) || !/^\d{3,4}x\d{3,4}$/.test(viewport)) return;
  const [width,height] = viewport.split("x").map(Number);
  if (width<240 || height<240 || width>2560 || height>2560 || width*height*scale*scale>10000000) return;
  return {command,scene,scenario,...(command==="matrix" && {matrix:true}),
    ...(command==="verify" && {targets:values.target,edges:values.edges,at:values.at?.split(",").map(Number)}),watch:command==="watch",backend,renderer,adapter,capture,scale:Number(scale),
    ...(definition.virtual && {hz:Number(values.hz ?? 60)}),
    appearance,reducedMotion:!!values["reduced-motion"],viewport:{width,height}};
}

// Native-only checkouts do not need Playwright or a browser installation.
function native(argv) {
  const child = spawn("python3", [fileURLToPath(new URL("../../scripts/inspect-macos.py",import.meta.url)), ...argv],
    {stdio:"inherit"});
  for (const event of ["SIGINT","SIGTERM"]) process.once(event,() => child.kill(event));
  return new Promise(resolve => {
    child.once("error",() => {
      console.error("The macOS inspector requires Python 3.");
      resolve(2);
    });
    child.once("close",code => resolve(code ?? 1));
  });
}

async function main() {
  const argv = process.argv.slice(2);
  if (argv.some((arg,i) => arg === "--backend=macos" || (arg === "--backend" && argv[i+1] === "macos")))
    return native(argv);
  const {catalog} = await import("./inspect/browser.mjs");
  const {runSession} = await import("./inspect/session.mjs");
  let args;
  try { args = parse(catalog); } catch { /* Invalid invocation */ }
  if (!args || args.command === "help") {
    console.error(usage);
    return args ? 0 : 2;
  }
  const {command,...options} = args;
  if (command === "list") {
    send({schema:1,backend:"web",scenes:catalog});
    return 0;
  }
  const controller = new AbortController();
  for (const event of ["SIGINT","SIGTERM"]) process.once(event,() => controller.abort());
  if (["drive","verify","tree"].includes(command)) {
    const {drive} = await import("./inspect/drive.mjs");
    return drive(root,command,options,send,controller.signal);
  }
  return runSession(root,options,send,controller.signal);
}

try {
  process.exitCode = await main();
} catch {
  send({schema:1,status:"failed",reason:"session-unavailable"});
  console.error("Check the workspace, output permissions and the Playwright Chromium installation.");
  process.exitCode = 2;
}
