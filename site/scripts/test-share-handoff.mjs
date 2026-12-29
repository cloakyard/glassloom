// The adapters only record approved strings. No platform share or clipboard calls.
import assert from "node:assert/strict";
import {readdir,readFile} from "node:fs/promises";
import {isDeepStrictEqual} from "node:util";
import {join} from "node:path";
import {chromium,firefox,webkit} from "playwright";

const folder = process.argv[2], baseline = process.argv.includes("--baseline");
assert(folder,"Pass an extracted Web package or Web build directory");
const versions = (await readdir(folder)).filter(s=>/^glassloom-[a-f0-9]{16}$/.test(s));
assert.equal(versions.length,1);
const root = join(folder,versions[0]);
const css = await readFile(join(root,"share.css"),"utf8");

async function setup({mode,scenario}) {
  const {mountShareLink} = await import("/share.mjs");
  window.test?.destroy();
  const host = document.body.appendChild(document.createElement("article"));
  const scope = mode==="light" ? host : host.attachShadow({mode});
  scope.innerHTML = '<form><button>Share</button></form><dialog aria-label="Review"></dialog>';
  scope.appendChild(document.createElement("style")).textContent = window.sheetCSS;
  const opener = scope.querySelector("button"), dialog = scope.querySelector("dialog");
  if (scenario!=="submit") opener.type = "button";
  let submissions = 0, reads = 0, resolve, doneAgain;
  const calls = [], results = [];
  opener.form.onsubmit = e=>{e.preventDefault(); submissions++;};
  const request = new Promise(done=>{ resolve = done; });
  const replacement = new Promise(done=>{ doneAgain = done; });
  function mount() {
    return mountShareLink(opener,{dialog,
      item:()=>({text:"Draft "+(++reads)}),
      copy:text=>{ calls.push("copy "+text); },
      share:data=>{
        calls.push("share "+data.text);
        if (scenario==="remount" && reads===2) return replacement;
        if (scenario==="remount" || scenario==="submit") return request;
      },
      onResult:value=>results.push(value),
    });
  }
  let link = mount();
  const actions = ()=>dialog.querySelectorAll("button");
  if (scenario==="inert") host.inert = true;
  opener.focus();
  window.test = {
    destroy() { link.destroy(); doneAgain(); host.remove(); },
    async point() {
      await Promise.all(dialog.getAnimations().map(a=>a.finished));
      const {x,y,width,height} = actions()[2].getBoundingClientRect();
      return [x+width/2,y+height/2];
    },
    state() {
      return {reads,calls,results,submissions,open:dialog.open,busy:link.busy,aria:opener.getAttribute("aria-busy"),
        focus:opener.getRootNode().activeElement===opener};
    },
  };
  if (scenario==="repeat" || scenario==="touch") return;
  if (scenario==="disabled") host.setAttribute("aria-disabled","true");
  if (scenario==="veto") opener.addEventListener("click",e=>e.preventDefault(),true);
  if (scenario==="restore") opener.setAttribute("aria-busy","false");
  opener.click();
  const [cancel,copy,choose] = actions();
  if (scenario==="closedCopy" || scenario==="closedShare" || scenario==="replace") {
    const closed = new Promise(done=>dialog.addEventListener("close",done,{once:true}));
    dialog.close();
    if (scenario==="replace") {
      opener.click();
      actions()[1].click();
    } else (scenario==="closedCopy" ? copy : choose).click();
    await closed;
  } else if (scenario==="oldCopy" || scenario==="oldShare") {
    cancel.click();
    opener.click();
    (scenario==="oldCopy" ? copy : choose).click();
  } else if (scenario==="submit" || scenario==="remount") {
    choose.click();
    if (scenario==="submit") {
      opener.click();
      resolve();
    } else {
      link.destroy();
      link = mount();
      opener.click();
      actions()[2].click();
      // Complete just the first adapter while a replacement owns the launcher.
      resolve();
    }
    await request;
  } else if (scenario==="restore") copy.click();
  else if (scenario==="hidden" || scenario==="locked" || scenario==="prevented") {
    if (scenario==="hidden") choose.hidden = true;
    if (scenario==="locked") choose.setAttribute("aria-disabled","true");
    if (scenario==="prevented") dialog.addEventListener("click",e=>e.preventDefault(),true);
    choose.click();
  }
}

const scenarios = ["closedCopy","closedShare","replace","oldCopy","oldShare","disabled","inert","veto",
  "hidden","locked","prevented","submit","restore","remount","repeat","touch"];

function expected(scenario) {
  const state = {reads:1,calls:[],results:[],submissions:0,open:false,busy:false,aria:null,focus:true};
  if (["closedCopy","closedShare","repeat"].includes(scenario)) state.results.push("Cancelled");
  if (scenario==="replace" || scenario.startsWith("old")) {
    state.reads = 2;
    state.results.push("Cancelled");
    if (scenario==="replace") {
      state.calls.push("copy Draft 2");
      state.results.push("Copied");
    } else state.open = true;
  }
  if (["hidden","locked","prevented"].includes(scenario)) state.open = true;
  if (["disabled","inert","veto"].includes(scenario)) state.reads = 0;
  if (scenario==="touch" || scenario==="submit") {
    state.calls.push("share Draft 1");
    state.results.push("HandedOff");
  }
  if (scenario==="restore") {
    state.calls.push("copy Draft 1");
    state.results.push("Copied");
    state.aria = "false";
  }
  if (scenario==="remount") {
    state.reads = 2;
    state.calls.push("share Draft 1","share Draft 2");
    state.aria = "true";
    state.busy = true;
  }
  if (state.open || scenario==="inert") state.focus = false;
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
    await page.evaluate(styles=>{ window.sheetCSS = styles; },css);
    for (const motion of ["no-preference","reduce"]) {
      await page.emulateMedia({reducedMotion:motion});
      for (const mode of ["light","open","closed"]) for (const scenario of scenarios) {
        await page.evaluate(setup,{mode,scenario});
        if (scenario==="repeat") {
          await page.keyboard.down("Enter");
          await page.keyboard.press("Escape");
          await page.keyboard.down("Enter");
          await page.keyboard.up("Enter");
        } else if (scenario==="touch") {
          await page.keyboard.press("Enter");
          await page.touchscreen.tap(...await page.evaluate(()=>test.point()));
        }
        const state = await page.evaluate(()=>test.state());
        const target = expected(scenario);
        const pass = isDeepStrictEqual(state,target);
        console.log(JSON.stringify({module:versions[0],engine:engine.name(),version:browser.version(),
          motion,mode,scenario,pass,...state}));
        if (!baseline) assert.deepEqual(state,target,scenario);
      }
    }
    assert.deepEqual(await page.pageErrors(),[]);
  } finally {await browser.close();}
}
