// Supply the extracted Web archive or the output of ports/web/build.mjs.
import assert from "node:assert/strict";
import {readdir} from "node:fs/promises";
import {join} from "node:path";
import {chromium,firefox,webkit} from "playwright";

const folder = process.argv[2], baseline = process.argv.includes("--baseline");
assert(folder,"Pass the extracted Web package directory");
const modules = (await readdir(folder)).filter(name=>/^glassloom-[0-9a-f]{16}$/.test(name));
assert.equal(modules.length,1,"Expected one Web module");

async function setup(mode) {
  const {mountLibrary} = await import("/library.mjs");
  const host = document.querySelector("article");
  let tree = mode==="light" ? host : host.attachShadow({mode:mode==="nested"?"closed":mode});
  let sibling;
  if (mode==="nested") {
    sibling = tree.appendChild(document.createElement("input"));
    tree = tree.appendChild(document.createElement("div")).attachShadow({mode:"open"});
    host.remove();
  }
  tree.innerHTML = `<section>
    <input aria-label="Find places" type="search">
    <div role="listbox" id="places" tabindex="0" aria-label="Places">
      <div role="option" id="lake" aria-label="Lake" aria-selected="true" data-preview="Still">Lake</div>
      <div role="option" id="pine" aria-label="Pine" data-preview="Green">Pine</div>
    </div>
    <span data-count></span><span data-empty></span><span data-title></span>
    <span data-description></span><span data-totals role="status"></span>
    <button data-previous>Previous</button><button data-next>Next</button>
    <button data-actions aria-expanded="false" aria-controls="actions" aria-haspopup="menu">Place actions</button>
    <div role="menu" id="actions" tabindex="-1" hidden style="position:fixed;background:Canvas">
      <button role="menuitem" data-review tabindex="-1">Mark for review…</button>
      <button role="menuitem" data-remove tabindex="-1">Remove place…</button>
    </div>
    <template data-confirmation>
      <dialog aria-labelledby="question" aria-describedby="prompt">
        <h2 id="question" tabindex="-1"></h2><p id="prompt" data-prompt></p>
        <button data-cancel>Cancel</button><button data-accept></button>
      </dialog>
    </template>
  </section>`;
  const root = tree.querySelector("section"), library = mountLibrary(root);
  if (sibling) document.body.prepend(host);
  const get = selector=>root.querySelector(selector);
  window.test = {
    focus:selector=>(selector==="sibling"?sibling:get(selector)).focus(),
    center:selector=>{
      const {x,y,width,height} = get(selector).getBoundingClientRect();
      return [x+width/2,y+height/2];
    },
    settled:()=>Promise.all(get("#actions").getAnimations().map(a=>a.finished)),
    state:()=>{
      const focused = root.getRootNode().activeElement;
      const dialog = get("dialog");
      return {
        focus:focused?.id || focused?.textContent,
        selected:get("#places").getAttribute("aria-activedescendant"),
        menu:get("#actions").hidden ? null : get("#actions").getAttribute("aria-label"),
        expanded:get("[data-actions]").getAttribute("aria-expanded"),
        prompt:dialog && [dialog.getAttribute("role"),get("#question").textContent,get("#prompt").textContent],
        counts:get("[data-totals]").textContent,
      };
    },
    destroy:()=>library.destroy(),
  };
}

async function run(engine) {
  const browser = await engine.launch();
  try {
    const page = await browser.newPage({hasTouch:true,viewport:{width:820,height:1180}});
    const client = engine===chromium && await page.context().newCDPSession(page);
    async function accessibility() {
      if (!client) return;
      const {nodes} = await client.send("Accessibility.getFullAXTree");
      const active = nodes.filter(node=>!node.ignored && node.role?.value!=="RootWebArea");
      const focused = active.find(node=>node.properties?.some(p=>p.name==="focused" && p.value.value));
      const panel = active.find(node=>["menu","dialog","alertdialog"].includes(node.role.value));
      const selected = active.find(node=>node.role.value==="option" &&
        node.properties?.some(p=>p.name==="selected" && p.value.value));
      return {focus:focused && [focused.role.value,focused.name.value],
        ...(selected ? {selected:selected.name.value} : {}),
        panel:panel && [panel.role.value,panel.name.value,panel.description?.value??""]};
    }
    await page.route("http://localhost/**",route=>{
      const path = new URL(route.request().url()).pathname;
      return path==="/" ? route.fulfill({contentType:"text/html",body:
        '<!doctype html><article></article><button id="outside" style="position:fixed;top:640px">Outside</button>'})
        : route.fulfill({path:join(folder,modules[0],path)});
    });
    for (const motion of ["reduce","no-preference"]) for (const mode of ["light","open","closed","nested"]) {
      await page.emulateMedia({reducedMotion:motion});
      await page.goto("http://localhost/");
      await page.evaluate(setup,mode);
      const key = name=>page.keyboard.press(name);
      const focus = selector=>page.evaluate(s=>test.focus(s),selector);
      const read = ()=>page.evaluate(()=>test.state());
      await focus("#places");
      await key("ArrowDown");
      await key("Shift+F10");
      const first = await read();
      await key("ArrowDown");
      const next = await read();
      const commandAX = await accessibility();
      await key("Enter");
      const confirmation = await read();
      const removalAX = await accessibility();
      await key("Escape");
      const returned = await read();
      await focus("[data-actions]");
      await key("Enter");
      const actions = await read();
      await page.evaluate(()=>test.settled());
      await page.touchscreen.tap(...await page.evaluate(()=>test.center("[data-review]")));
      const review = await read();
      const reviewAX = await accessibility();
      const result = {module:modules[0],engine:engine.name(),version:browser.version(),motion,mode,
        first:first.focus,next:next.focus,confirmation:confirmation.prompt,returned:returned.focus,
        menu:actions.menu,review:review.prompt,commandAX,removalAX,reviewAX};
      if (baseline) {
        console.log(JSON.stringify(result));
        continue;
      }
      if (client) {
        assert.deepEqual(commandAX,{focus:["menuitem","Remove place…"],panel:["menu","Pine",""],selected:"Pine"});
        assert.deepEqual(removalAX,{focus:["heading","Remove Pine?"],panel:confirmation.prompt});
        assert.deepEqual(reviewAX,{focus:["button","Mark reviewed"],panel:review.prompt});
      }
      assert.deepEqual([first.focus,first.menu,first.expanded,next.focus],["Mark for review…","Pine","false","Remove place…"]);
      assert.deepEqual(confirmation.prompt,["dialog","Remove Pine?","Remove this place from this tab."]);
      assert.equal(confirmation.focus,"question");
      assert.deepEqual([returned.focus,returned.selected,returned.counts],["places","pine","Reviews: 0 · Removed: 0"]);
      assert.deepEqual([actions.menu,actions.expanded],["Pine","true"]);
      assert.deepEqual(review.prompt,["alertdialog","Review Pine?","Mark this place for review."]);
      assert.equal(review.focus,"Mark reviewed");
      await key("Enter");
      const done = await read();
      assert.deepEqual([done.focus,done.selected,done.expanded,done.counts],["places","pine","false","Reviews: 1 · Removed: 0"]);
      const doneAX = await accessibility();
      if (client) assert.deepEqual(doneAX,{focus:["listbox","Places"],panel:undefined,selected:"Pine"});
      for (const destination of ["input","outside",...(mode==="nested"?["sibling"]:[])]) {
        await focus("[data-actions]");
        await key("Enter");
        assert.equal((await read()).menu,"Pine");
        if (destination==="outside") await page.locator("#outside").tap();
        else await focus(destination);
        assert.equal((await read()).menu,null);
      }
      await page.evaluate(()=>test.destroy());
      assert.deepEqual(await page.pageErrors(),[]);
      console.log(JSON.stringify({...result,doneAX,counts:done.counts}));
    }
  } finally { await browser.close(); }
}

for (const engine of [chromium,firefox,webkit]) await run(engine);
