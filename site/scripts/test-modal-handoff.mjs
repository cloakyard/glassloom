// Exercise the extracted Web package or the output of ports/web/build.mjs.
import assert from "node:assert/strict";
import {readdir,readFile} from "node:fs/promises";
import {join} from "node:path";
import {chromium,firefox,webkit} from "playwright";

const folder = process.argv[2], baseline = process.argv.includes("--baseline");
assert(folder,"Pass an extracted Web package");
const versions = (await readdir(folder)).filter(s=>/^glassloom-[a-f0-9]{16}$/.test(s));
assert.equal(versions.length,1);

async function setup({mode,kind,action}) {
  const {mountPresentation,mountPopover} = await import("/index.mjs");
  window.test?.destroy();
  document.querySelector("#notes").value = "";
  const host = document.body.appendChild(document.createElement("article"));
  const scope = mode==="light" ? host : host.attachShadow({mode});
  scope.innerHTML = `<style>button{min-height:44px}</style>
    <fieldset><button id="launch">Details</button></fieldset><input id="editor" aria-label="Title">
    <dialog aria-label="Details">
      <button id="done" type="button">Close</button>
      <form method="dialog"><button id="save">Save</button></form>
    </dialog>`;
  const get = selector=>scope.querySelector(selector);
  const dialog = get("dialog"), opener = get("#launch"), initial = get("#done"), editor = get("#editor");
  const notifications = [];
  let shown = 0;
  const sheet = kind==="sheet";
  if (sheet) {
    scope.appendChild(document.createElement("style")).textContent = window.sheetCSS;
    dialog.classList.add("gl-sheet");
    const grip = document.createElement("div");
    grip.id = "grip";
    grip.setAttribute("aria-label","Sheet height");
    dialog.prepend(grip);
  }
  const control = sheet ? mountPresentation(dialog,{initial,closeButton:initial,grip:get("#grip"),detents:[280,460],
    onDismiss:()=>notifications.push("dismiss")}) : mountPopover({dialog,opener,initial,fallbackFocus:editor,
    onShow:()=>shown++,onClose:reason=>notifications.push(reason)});
  if (sheet) opener.addEventListener("click",()=>control.open(opener));
  else initial.addEventListener("click",()=>control.dismiss());
  // A host update can dismiss a menu from the very first focus transfer,
  // while showModal is still on the stack.
  if (action==="focusDismiss" || action==="focusReopen") dialog.addEventListener("focusin",()=>{
    control.dismiss();
    if (action==="focusReopen") control.open();
  },{once:true});
  opener.focus();
  window.test = {
    destroy:()=>{ control.destroy(); host.remove(); },
    explicit:()=>control.open(sheet ? editor : {returnFocus:editor}),
    ready:()=>Promise.all(dialog.getAnimations().map(a=>a.finished)),
    arm:()=>{
      if (action==="disabled") get("fieldset").disabled = true;
      if (action==="inert") get("fieldset").inert = true;
      if (["escape","tap","backdrop","outside"].includes(action)) opener.addEventListener("focus",()=>{
        (action==="outside"?document.querySelector("#notes"):editor).focus();
      },{once:true});
      if (action==="native") {
        get("#save").click();
        editor.focus();
      }
      if (action==="reopen") {
        dialog.close();
        if (sheet) control.open(opener);
        else control.open();
      }
      if (action==="redirectOpen") opener.addEventListener("focus",()=>control.open(),{once:true});
    },
    point:()=>{
      const {left,top,width,height} = initial.getBoundingClientRect();
      return [left+width/2,top+height/2];
    },
    state:()=>{
      const focused = opener.getRootNode().activeElement ?? document.activeElement;
      return {open:dialog.open,focus:focused?.id,expanded:opener.getAttribute("aria-expanded"),
        typed:editor.value+document.querySelector("#notes").value,notifications,shown};
    },
  };
}

async function run(engine) {
  const browser = await engine.launch();
  try {
    const page = await browser.newPage({viewport:{width:820,height:1180},hasTouch:true,reducedMotion:"reduce"});
    page.setDefaultTimeout(3000);
    const client = engine===chromium && await page.context().newCDPSession(page);
    async function focusedAX() {
      if (!client) return;
      const {nodes} = await client.send("Accessibility.getFullAXTree");
      const node = nodes.find(n=>!n.ignored && n.role.value!=="RootWebArea" &&
        n.properties?.some(p=>p.name==="focused" && p.value.value));
      return node ? [node.role.value,node.name.value] : null;
    }
    await page.route("http://localhost/**",route=>{
      const path = new URL(route.request().url()).pathname;
      return path==="/" ? route.fulfill({contentType:"text/html",body:
        '<!doctype html><input id="notes" aria-label="Notes">'})
        : route.fulfill({path:join(folder,versions[0],path)});
    });
    const state = ()=>page.evaluate(()=>test.state());
    await page.goto("http://localhost/");
    await page.evaluate(css=>{ window.sheetCSS = css; },await readFile(join(folder,versions[0],"presentation.css"),"utf8"));
    for (const motion of ["no-preference","reduce"]) {
      await page.emulateMedia({reducedMotion:motion});
      for (const kind of ["sheet","popover"]) for (const mode of ["light","open","closed"]) {
        const fallback = kind==="popover" ? ["disabled","inert"] : [];
        const interrupt = kind==="popover" ? ["focusDismiss","focusReopen"] : [];
        for (const action of ["escape","tap","backdrop","outside","native","reopen","redirectOpen","hold","plain","explicit",...fallback,...interrupt]) {
          await page.evaluate(setup,{mode,kind,action});
          if (action==="explicit") await page.evaluate(()=>test.explicit());
          else await page.keyboard.down("Enter");
          if (!interrupt.includes(action)) assert.equal((await state()).focus,"done");
          if (action==="hold") await page.keyboard.down("Enter");
          if (action!=="explicit") await page.keyboard.up("Enter");
          if (action==="tap") await page.evaluate(()=>test.ready());
          await page.evaluate(()=>test.arm());
          if (action==="tap") await page.touchscreen.tap(...await page.evaluate(()=>test.point()));
          else if (action==="backdrop") await page.touchscreen.tap(800,580);
          else if (!["hold","native","reopen",...interrupt].includes(action)) await page.keyboard.press("Escape");
          await page.evaluate(()=>new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(()=>resolve()))));
          const writing = ["escape","tap","backdrop","outside","native","explicit",...fallback].includes(action);
          if (writing) await page.keyboard.type("Q");
          const result = await state();
          const ax = await focusedAX();
          console.log(JSON.stringify({module:versions[0],engine:engine.name(),version:browser.version(),kind,mode,motion,action,...result,ax}));
          if (baseline) continue;
          const open = ["hold","reopen","redirectOpen","focusReopen"].includes(action);
          assert.equal(result.open,open);
          assert.equal(result.focus,open?"done":action==="outside"?"notes":writing?"editor":"launch");
          assert.equal(result.typed,writing?"Q":"");
          if (client) assert.deepEqual(ax,writing ? ["textbox",action==="outside"?"Notes":"Title"] :
            ["button",open?"Close":"Details"]);
          assert.equal(result.notifications.length,action==="hold"?0:1);
          if (interrupt.includes(action)) {
            assert.equal(result.shown,Number(open));
            assert.deepEqual(result.notifications,["action"]);
          }
          if (kind==="popover") assert.equal(result.expanded,String(open));
          if (open) {
            await page.keyboard.press("Escape");
            const final = await state();
            assert.equal(final.open,false);
            assert.equal(final.notifications.length,result.notifications.length+1);
          }
          assert.deepEqual(await page.pageErrors(),[]);
        }
      }
    }
  } finally { await browser.close(); }
}
for (const engine of [chromium,firefox,webkit]) await run(engine);
