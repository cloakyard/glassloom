import {fileURLToPath} from "node:url";
import {parseArgs} from "node:util";
import {catalog} from "./inspect/browser.mjs";
import {runSession} from "./inspect/session.mjs";

const usage = `node site/scripts/inspect.mjs list [--json]
node site/scripts/inspect.mjs run|watch SCENE [--scenario NAME] [--backend web]
  [--renderer webgpu|webgl|opaque] [--adapter software|hardware]
  [--capture always|frames|failure|never]
  [--viewport WIDTHxHEIGHT] [--scale 1|2|3] [--appearance light|dark]
  [--reduced-motion] [--hz 60|120] [--jsonl]`;
const root = fileURLToPath(new URL("../../",import.meta.url));
const string = {type:"string"}, flag = {type:"boolean"};
const send = record => console.log(JSON.stringify(record));

function parse() {
  const {values,positionals:[command,scene,...rest]} = parseArgs({allowPositionals:true,options:{
    scenario:string,hz:string,backend:string,renderer:string,adapter:string,capture:string,viewport:string,scale:string,
    appearance:string,"reduced-motion":flag,json:flag,jsonl:flag,help:flag
  }});
  if (values.help) return {command:"help"};
  if (command === "list" && !scene && Object.keys(values).every(k => k === "json" || k === "jsonl"))
    return {command};
  if (rest.length || !["run","watch"].includes(command) || !Object.hasOwn(catalog,scene)) return;
  const {scenario=catalog[scene].scenarios[0],renderer="webgpu",adapter="software",capture="always",scale="2",
    appearance="light",backend="web",viewport=scene.startsWith("editor/") || scene.startsWith("scroll/") ? "390x844" : "390x520"} = values;
  if (values.hz !== undefined && (!catalog[scene].virtual || !["60","120"].includes(values.hz))) return;
  if (backend !== "web" || !catalog[scene].scenarios.includes(scenario) ||
      !["software","hardware"].includes(adapter) || (adapter === "hardware" && renderer !== "webgpu") ||
      !["always","frames","failure","never"].includes(capture) ||
      !["webgpu","webgl","opaque"].includes(renderer) || !["light","dark"].includes(appearance) ||
      !["1","2","3"].includes(scale) || !/^\d{3,4}x\d{3,4}$/.test(viewport)) return;
  const [width,height] = viewport.split("x").map(Number);
  if (width<240 || height<240 || width>2560 || height>2560 || width*height*scale*scale>10000000) return;
  return {command,scene,scenario,watch:command==="watch",backend,renderer,adapter,capture,scale:Number(scale),
    ...(catalog[scene].virtual && {hz:Number(values.hz ?? 60)}),
    appearance,reducedMotion:!!values["reduced-motion"],viewport:{width,height}};
}

async function main() {
  let args;
  try { args = parse(); } catch { /* Invalid invocation */ }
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
  return runSession(root,options,send,controller.signal);
}

try {
  process.exitCode = await main();
} catch {
  send({schema:1,status:"failed",reason:"session-unavailable"});
  console.error("Check the workspace, output permissions and the Playwright Chromium installation.");
  process.exitCode = 2;
}
