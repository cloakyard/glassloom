// Run against an extracted Web package or ports/web/build.mjs output.
import assert from "node:assert/strict";
import {readFile,readdir} from "node:fs/promises";
import {join} from "node:path";
import {chromium,firefox,webkit} from "playwright";

const folder = process.argv[2], baseline = process.argv.includes("--baseline");
assert(folder,"Pass a Web package directory");
const versions = (await readdir(folder)).filter(name=>/^glassloom-[a-f0-9]{16}$/.test(name));
assert.equal(versions.length,1);
const css = await readFile(join(folder,versions[0],"presentation.css"),"utf8");

async function setup({mode,action}) {
  const {mountConfirmation} = await import("/index.mjs");
  window.test?.destroy();
  const host = document.body.appendChild(document.createElement("article"));
  const tree = mode==="light" ? host : host.attachShadow({mode});
  const safe = ["hold","hiddenDefault","default"].includes(action);
  tree.innerHTML = `<form id="host"><fieldset><button id="show" ${action==="form"?"":'type="button"'}>Show</button></fieldset></form>
    <input id="title" aria-label="Title">
    <dialog id="prompt" class="gl-confirmation" aria-labelledby="question">
      <h2 id="question">${safe?"Save":"Remove"} note?</h2>
      <form method="dialog" id="choices"></form>
      <footer>
        <button form="choices" id="cancel" autofocus>Cancel</button>
        <button form="choices" id="confirm">${safe?"Save":"Remove"}</button>
      </footer>
    </dialog>`;
  tree.appendChild(document.createElement("style")).textContent = window.sheetCSS;
  const get = selector=>tree.querySelector(selector);
  const opener = get("#show"), dialog = get("dialog"), cancel = get("#cancel"), confirm = get("#confirm");
  const editor = get("#title"), outside = document.querySelector("#outside");
  outside.value = "";
  if (!safe) confirm.dataset.destructive = "";
  if (action==="disabledCancel") cancel.disabled = true;
  if (action==="hiddenCancel") cancel.style.display = "none";
  if (action==="hiddenDefault") confirm.style.visibility = "hidden";
  if (action==="locked") confirm.inert = true;
  if (action==="lockOnFocus") cancel.addEventListener("focus",()=>{ confirm.inert = true; },{once:true});
  if (action==="first") {
    cancel.autofocus = false;
    cancel.before(confirm);
  }
  const results = [];
  let confirmFocused = false, submits = 0;
  get("#host").addEventListener("submit",event=>{ event.preventDefault(); submits++; });
  confirm.addEventListener("focus",()=>{ confirmFocused = true; });
  const panel = mountConfirmation({opener,dialog,cancel,confirm,defaultReturn:safe,fallbackFocus:editor,
    onClose:accepted=>{
      results.push(accepted);
      if (results.length===1 && ["reopenConfirm","reopenCancel"].includes(action)) panel.open();
    }});
  opener.focus();
  window.test = {
    destroy:()=>{ panel.destroy(); host.remove(); },
    initial:()=>({initial:(opener.getRootNode().activeElement ?? document.activeElement)?.id,confirmFocused,submits}),
    state:()=>({open:dialog.open,focus:(opener.getRootNode().activeElement ?? document.activeElement)?.id,
      results,typed:editor.value+outside.value}),
    arm:()=>{
      if (["escape","touch","external"].includes(action)) opener.addEventListener("focus",()=>{
        (action==="external"?outside:editor).focus();
      },{once:true});
      if (action==="disabledOpener") get("fieldset").disabled = true;
      if (action==="inertOpener") get("fieldset").inert = true;
      if (action==="reopenFocus") opener.addEventListener("focus",()=>panel.open(),{once:true});
    },
    async point() {
      await Promise.all(dialog.getAnimations().map(a=>a.finished));
      const {left,top,width,height} = cancel.getBoundingClientRect();
      return [left+width/2,top+height/2];
    },
  };
}

async function run(engine) {
  const browser = await engine.launch();
  try {
    const page = await browser.newPage({hasTouch:true,viewport:{width:820,height:1180}});
    const client = engine===chromium && await page.context().newCDPSession(page);
    async function focusedAX() {
      if (!client) return;
      const {nodes} = await client.send("Accessibility.getFullAXTree");
      const focused = nodes.find(node=>!node.ignored && node.role.value!=="RootWebArea" &&
        node.properties?.some(p=>p.name==="focused" && p.value.value));
      return focused ? [focused.role.value,focused.name.value] : null;
    }
    await page.route("http://localhost/**",route=>{
      const path = new URL(route.request().url()).pathname;
      return path==="/" ? route.fulfill({contentType:"text/html",body:
        '<!doctype html><input id="outside" aria-label="Notes">'}) : route.fulfill({path:join(folder,versions[0],path)});
    });
    await page.goto("http://localhost/");
    await page.evaluate(css=>{ window.sheetCSS = css; },css);
    const key = name=>page.keyboard.press(name);
    const read = ()=>page.evaluate(()=>test.state());
    const actions = ["escape","touch","external","reopenConfirm","reopenCancel","disabledOpener","inertOpener",
      "disabledCancel","hiddenCancel","hiddenDefault","hold","default","plain","form",
      "locked","lockOnFocus","first","reopenFocus"];
    for (const motion of ["no-preference","reduce"]) {
      await page.emulateMedia({reducedMotion:motion});
      for (const mode of ["light","open","closed"]) for (const action of actions) {
        const locked = ["locked","lockOnFocus"].includes(action);
        await page.evaluate(setup,{mode,action});
        await page.keyboard.down("Enter");
        if (action==="hold") await page.keyboard.down("Enter");
        await page.keyboard.up("Enter");
        const {initial,confirmFocused,submits} = await page.evaluate(()=>test.initial());
        await page.evaluate(()=>test.arm());
        if (action==="touch" || action==="reopenCancel")
          await page.touchscreen.tap(...await page.evaluate(()=>test.point()));
        else if (action==="external" || action==="reopenConfirm") {
          await key("Tab");
          await key("Enter");
        } else if (locked) await key("Shift+Tab");
        else if (["disabledCancel","hiddenCancel","hiddenDefault","default"].includes(action)) await key("Enter");
        else if (action!=="hold") await key("Escape");
        await page.evaluate(()=>new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(()=>resolve()))));
        const writing = ["escape","touch","external","disabledOpener","inertOpener"].includes(action);
        if (writing) await page.keyboard.type("Q");
        const result = await read();
        const ax = await focusedAX();
        console.log(JSON.stringify({module:versions[0],engine:engine.name(),version:browser.version(),motion,mode,
          action,initial,confirmFocused,submits,...result,ax}));
        if (baseline) continue;
        const noCancel = ["disabledCancel","hiddenCancel"].includes(action);
        const pending = noCancel || locked || ["hold","hiddenDefault"].includes(action);
        const open = pending || action.startsWith("reopen");
        const focus = open ? noCancel?"prompt":"cancel" : writing ? action==="external"?"outside":"title" : "show";
        const accepted = ["external","reopenConfirm","default"].includes(action);
        assert.equal(confirmFocused,false);
        assert.equal(submits,0);
        assert.equal(initial,noCancel?"prompt":"cancel");
        assert.deepEqual(result,{open,focus,typed:writing?"Q":"",results:pending?[]:[accepted]});
        if (client) assert.deepEqual(ax,writing ? ["textbox",action==="external"?"Notes":"Title"] :
          noCancel ? ["dialog","Remove note?"] : ["button",open?"Cancel":"Show"]);
        if (open) {
          await key("Tab");
          assert.equal((await read()).focus,locked || action==="hiddenDefault"?"cancel":"confirm");
          await key("Escape");
          const final = await read();
          assert.deepEqual(final,{open:false,focus:"show",typed:"",results:[...result.results,false]});
        }
        assert.deepEqual(await page.pageErrors(),[]);
      }
    }
  } finally { await browser.close(); }
}

for (const engine of [chromium,firefox,webkit]) await run(engine);
