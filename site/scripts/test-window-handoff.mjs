// Exercise a real inline window group inside a form. No form may leave the page.
import assert from "node:assert/strict";
import {readdir} from "node:fs/promises";
import {isDeepStrictEqual} from "node:util";
import {join} from "node:path";
import {chromium,firefox,webkit} from "playwright";

const folder = process.argv[2], baseline = process.argv.includes("--baseline");
assert(folder,"Pass an extracted Web package or Web build directory");
const versions = (await readdir(folder)).filter(s=>/^glassloom-[a-f0-9]{16}$/.test(s));
assert.equal(versions.length,1);
const root = join(folder,versions[0]);

async function setup({mode,scenario}) {
  const {createWindowGroup,showAlert} = await import("/windows.mjs");
  window.test?.destroy();
  const host = document.body.appendChild(document.createElement("article"));
  const scope = mode==="light" ? host : host.attachShadow({mode});
  scope.innerHTML = '<form><button>Tools</button><input><div></div></form>';
  const form = scope.querySelector("form"), toggle = scope.querySelector("button");
  const editor = scope.querySelector("input"), desk = scope.querySelector("div");
  let submits = 0, yes, disposing = false;
  const answers = [];
  form.onsubmit = e=>{ e.preventDefault(); submits++; };
  const edit = {title:"Editor",mount({element}) {
    const input = element.appendChild(document.createElement("input"));
    return {focus:()=>input.focus()};
  }};
  const group = createWindowGroup(desk,{detached:()=>false,returnFocus:toggle,onChange(keys) {
    if (disposing || keys.length) return;
    if (scenario==="late") yes.click();
    if (scenario==="redirect") editor.focus();
    if (scenario==="replace") group.show("prompt",edit);
  }});
  group.bindVisibility(toggle,"tools",edit);
  toggle.focus();
  const active = ()=>toggle.getRootNode().activeElement;
  window.test = {
    state:()=>({answers,submits,tools:group.isOpen("tools"),prompt:group.isOpen("prompt"),
      focus:active()===toggle ? "launcher" : active()===editor ? "editor" :
        active()===desk.querySelector("section input") && !!active() ? "scene" :
        active()?.getAttribute("role")==="alertdialog" ? "alert" : "other",
      text:editor.value || desk.querySelector("section input")?.value || ""}),
    point() {
      const {x,y,width,height} = yes.getBoundingClientRect();
      return [x+width/2,y+height/2];
    },
    destroy(){disposing = true;group.destroy();host.remove();},
  };
  if (scenario.startsWith("toggle")) {
    if (scenario==="toggleDisabled") form.setAttribute("aria-disabled","true");
    if (scenario==="toggleVeto") toggle.addEventListener("click",e=>e.preventDefault(),true);
    toggle.click();
    if (scenario==="toggleForm") toggle.click();
    return;
  }
  const scene = showAlert(group,"prompt",{title:"Erase draft",message:"Remove this draft?",accept:"Erase",
    destructive:scenario!=="safe" && scenario!=="repeat",onResult:ok=>answers.push(ok)});
  const [cancel,accept] = scene.element.querySelectorAll("button");
  yes = accept;
  if (scenario==="late") scene.signal.addEventListener("abort",()=>yes.click());
  if (["late","replace","redirect"].includes(scenario)) cancel.click();
  if (scenario==="disabled") form.setAttribute("aria-disabled","true");
  if (scenario==="hidden") yes.hidden = true;
  if (scenario==="veto") form.addEventListener("click",e=>e.preventDefault(),true);
  if (scenario==="moved") form.append(yes);
  if (["disabled","hidden","veto","moved"].includes(scenario)) yes.click();
  if (scenario==="focused") yes.focus();
  if (scenario==="repeat")
    scene.element.dispatchEvent(new KeyboardEvent("keydown",{key:"Enter",repeat:true,cancelable:true}));
}

const scenarios = ["late","replace","redirect","disabled","hidden","veto","moved","repeat","safe",
  "destructive","focused","touch","escape","toggleForm","toggleDisabled","toggleVeto"];
function expected(scenario) {
  const state = {answers:[],submits:0,tools:false,prompt:true,focus:"alert",text:""};
  if (scenario.startsWith("toggle")) return {...state,prompt:false,focus:"launcher"};
  if (["safe","focused","touch","escape","late"].includes(scenario))
    return {...state,answers:[!["escape","late"].includes(scenario)],prompt:false,focus:"launcher"};
  if (["replace","redirect"].includes(scenario))
    return {...state,answers:[false],prompt:scenario==="replace",focus:scenario==="replace"?"scene":"editor",text:"Q"};
  return state;
}

for (const engine of [chromium,firefox,webkit]) {
  const browser = await engine.launch();
  try {
    const page = await browser.newPage({viewport:{width:390,height:844},hasTouch:true});
    await page.route("http://localhost/**",route=>{
      const path = new URL(route.request().url()).pathname;
      return path==="/" ? route.fulfill({contentType:"text/html",body:"<!doctype html><body></body>"}) :
        route.fulfill({path:join(root,path)});
    });
    await page.goto("http://localhost/");
    for (const mode of ["light","open","closed"]) for (const scenario of scenarios) {
      await page.evaluate(setup,{mode,scenario});
      if (["safe","destructive","focused"].includes(scenario)) await page.keyboard.press("Enter");
      if (scenario==="touch") await page.touchscreen.tap(...await page.evaluate(()=>test.point()));
      if (scenario==="escape") await page.keyboard.press("Escape");
      if (["replace","redirect"].includes(scenario)) await page.keyboard.type("Q");
      const state = await page.evaluate(()=>test.state());
      const target = expected(scenario);
      const pass = isDeepStrictEqual(state,target);
      console.log(JSON.stringify({module:versions[0],engine:engine.name(),version:browser.version(),
        mode,scenario,pass,...state}));
      if (!baseline) assert.deepEqual(state,target,scenario);
    }
    assert.deepEqual(await page.pageErrors(),[]);
  } finally {await browser.close();}
}
