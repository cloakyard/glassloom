// Exercise public window and Settings controls directly from a versioned Web package.
import assert from "node:assert/strict";
import {readFile, readdir} from "node:fs/promises";
import {join} from "node:path";
import {chromium, firefox, webkit} from "playwright";

const folder = process.argv[2], baseline = process.argv.includes("--baseline");
assert(folder,"Pass an extracted Web package or Web build directory");
const entries = (await readdir(folder)).filter(n=>/^glassloom-[a-f0-9]{16}$/.test(n));
assert.equal(entries.length,1);
const [version] = entries;
const file = async path => JSON.parse(await readFile(new URL("../../evidence/interaction/"+path,import.meta.url)));
const catalog = "apple-27/catalog/";
const scenes = {}, settings = await file("apple-27/settings/return.json");
const requests = await file("apple-27/settings/tracking.json");
const profiles = [];
for (const colorScheme of ["light","dark"]) {
  const scene = scenes[colorScheme] = await file(catalog+"windows/"+colorScheme+".json");
  assert.equal(scene.appearance,colorScheme);
  assert.equal(scene.roles.tools.hidesOnDeactivate,true);
  assert(scene.roles.tools.level>scene.roles.desk.level && scene.roles.tools.panel);
  assert(scene.controls.every(row=>Object.values(row).every(c=>!c.enabled && !c.menuEnabled)));
  assert.equal(settings[colorScheme].swiftui.os,scene.os);
  assert.equal(settings[colorScheme].swiftui.states.settings.focused_role,"AXTextField");
  assert.equal(settings[colorScheme].swiftui.states["second-typed"].focused_role,"AXWindow");
  const links = requests[colorScheme].swiftui;
  assert.equal(links.second_link_action,"AXPress 0");
  assert(links.repeated_shortcut_reused_window && links.reopen_retained_window_id && links.second_library_received_edits);
  for (const device of ["iPhone","iPad","desktop"]) {
    if (device==="desktop") {
      profiles.push({device,colorScheme,width:1180,height:900,scale:scene.scale,os:scene.os});
      continue;
    }
    const source = await file(catalog+"0.3/sequence/"+device+".json");
    const {conditions,tests} = source.modes[colorScheme];
    assert.equal(tests.testDialogs,"Passed");
    assert.equal(source.plan.testDialogs.targets.alert,"cancel, reopen and confirm");
    const {width,height,scale,os,appearance} = conditions.testDialogs;
    assert.equal(appearance,colorScheme);
    profiles.push({device,colorScheme,width,height,scale,os});
  }
}

async function setup() {
  const {createWindowGroup,showAlert,mountGlassButton,mountTouchSlider} = await import("/index.mjs");
  const {mountLibrarySettings} = await import("/library-settings.mjs");
  const {mountLibrary} = await import("/library.mjs");
  document.body.innerHTML = `<nav><button id="desk"><span>Desk</span></button>
    <button id="tools"><span><b aria-hidden="true">+</b> <span data-gl-visibility-label>Tools</span></span></button>
    <button id="menu" role="menuitem">Desk</button></nav><main></main>
    <section id="library"><form><button data-open-settings id="one">Open Settings</button>
      <button data-open-settings id="two">Settings</button></form>
      <input id="find" aria-label="Find places" type="search" aria-controls="places" value="la">
      <div tabindex="0" role="listbox" id="places">
        <div role="option" id="lagoon" aria-label="Lagoon" aria-selected="true" data-preview="Shallow">Lagoon</div>
        <div role="option" id="lake" aria-label="Lake" data-preview="Still">Lake</div>
        <div role="option" id="larch" aria-label="Larch" data-preview="Canopy">Larch</div>
        <div role="option" id="pine" aria-label="Pine" data-preview="Green">Pine</div>
      </div>
      <span data-count></span><span data-empty></span><span data-title></span>
      <span data-description></span><span data-totals role="status"></span>
      <button data-previous>Previous</button><button data-next>Next</button>
      <button data-actions aria-expanded="false" aria-controls="actions" aria-haspopup="menu">Place actions</button>
      <div role="menu" id="actions" tabindex="-1" hidden>
        <button role="menuitem" data-review>Mark for review…</button>
        <button role="menuitem" data-remove>Remove place…</button>
      </div>
      <dialog aria-label="Library Settings" data-settings><form method="dialog">
        <label>Profile<input type="text" name="profile" autofocus></label>
        <label>Previews<input name="previews" type="checkbox" checked></label>
        <div role="radiogroup"><button type="button" role="radio">Small</button>
          <button type="button" role="radio">Medium</button><button type="button" role="radio">Large</button></div>
        <span data-percent></span><input type="range" name="strength" min="0" max="100" value="50">
        <button>Done</button></form></dialog></section>`;
  const el = id=>document.getElementById(id);
  const desk = el("desk"), tools = el("tools"), menu = el("menu");
  const faces = [desk,tools].map(b=>b.firstElementChild);
  const glass = [desk,tools].map(b=>mountGlassButton(b));
  const host = document.querySelector("main");
  const group = createWindowGroup(host,{detached:()=>false,returnFocus:desk});
  let number = 0, strength = 50, child, panel, submits = 0;
  const book = {title:"Writing Desk",mount({element}) {
    element.dataset.instance = ++number;
    const input = element.appendChild(document.createElement("input"));
    input.id = "title";
    input.value = "North pier";
    input.setAttribute("aria-label","Title");
    element.style.cssText = "width:min(360px,100%);height:190px";
    return {focus:()=>input.focus()};
  }};
  const utility = {title:"Desk Tools",utility:true,mount({element}) {
    element.dataset.instance = ++number;
    const slider = element.appendChild(document.createElement("input"));
    slider.type = "range";
    slider.setAttribute("aria-label","Strength");
    slider.step = "50";
    slider.value = strength;
    const mounted = mountTouchSlider(slider);
    slider.oninput = ()=>strength=slider.valueAsNumber;
    return {destroy:mounted.destroy};
  }};
  group.bindVisibility(desk,"desk",book);
  group.bindVisibility(menu,"desk",book);
  group.bindVisibility(tools,"tools",utility);
  desk.focus();
  const observer = new MutationObserver(()=>{});
  observer.observe(document.querySelector("nav"),{attributes:true,childList:true,subtree:true});
  const root = el("library"), dialog = root.querySelector("dialog");
  root.addEventListener("submit",e=>{ if (e.target.method!=="dialog") {e.preventDefault(); submits++;} });
  const library = mountLibrary(root), controller = mountLibrarySettings(root);
  const assertive = [];
  const alert = ()=>showAlert(group,"prompt",{title:"Clear stops?",message:"Remove all stops?",accept:"Clear",
    cancel:"Keep stops",destructive:true,onResult:value=>assertive.push(value)});
  const results = [];
  function mark(step) {
    const deskScene = group.isOpen("desk") && child?.element;
    const utilityScene = group.isOpen("tools") && panel?.element;
    const active = document.activeElement;
    const key = active===desk ? "catalog" : active.id==="title" ? "desk" : "other";
    const minimized = deskScene && !deskScene.getClientRects().length;
    const expanded = [desk,menu,tools].map(button=>button.getAttribute("aria-expanded")==="true");
    results.push({step,key,expanded,
      ...(deskScene && {desk:+deskScene.dataset.instance,...(minimized && {minimized:true})}),
      ...(utilityScene && {tools:+utilityScene.dataset.instance,strength:utilityScene.querySelector("input").valueAsNumber})});
  }
  window.study = {
    handoff() {
      // A selection change during restore can explicitly raise a new editor.
      // Returning from the original show call must not pull focus back.
      let redirect = false;
      const visitor = createWindowGroup(host,{detached:()=>false,onChange:keys=>{
        if (!redirect || !keys.includes("original")) return;
        redirect = false;
        visitor.show("other",{title:"Another draft",mount(){}});
      }});
      const first = visitor.show("original",book);
      first.minimize();
      redirect = true;
      visitor.show("original",book);
      const destination = document.activeElement.getAttribute("aria-label");
      visitor.destroy();
      return destination;
    },
    native() {
      mark("launch");
      child = group.show("desk",book); mark("open");
      group.show("desk",book); mark("again");
      const field = el("title");
      const size = [child.element.offsetWidth,child.element.offsetHeight];
      field.setSelectionRange(1,5,"backward");
      child.minimize?.(); mark("minimize");
      group.show("desk",book); mark("restore");
      const selection = [field.selectionStart,field.selectionEnd,field.selectionDirection];
      panel = group.show("tools",utility); mark("tools");
      group.show("tools",utility); mark("tools again");
      const slider = panel.element.querySelector("input");
      const top = ()=>{
        const box = slider.getBoundingClientRect();
        return document.elementFromPoint(box.x+box.width/2,box.y+box.height/2)===slider;
      };
      const above = top() && panel.element.matches(":popover-open");
      slider.value = 100; slider.dispatchEvent(new Event("input")); mark("tune");
      window.dispatchEvent(new Event("blur"));
      const suspended = !slider.getClientRects().length;
      window.dispatchEvent(new Event("focus"));
      const resumed = top() && slider.valueAsNumber===100;
      panel.close(); mark("close tools");
      panel = group.show("tools",utility); mark("reopen tools");
      group.hide("tools"); mark("dismiss tools");
      child.close(); mark("close desk");
      child = group.show("desk",book); mark("reopen desk");
      const labels = [desk.textContent,menu.textContent,tools.textContent];
      const retained = [desk,tools].every((b,i)=>faces[i]===b.firstElementChild);
      observer.takeRecords();
      for (let i=0;i<100;i++) {
        group.show("unrelated",{title:"Draft",mount(){}}).close();
      }
      const mutations = observer.takeRecords().length;
      observer.disconnect();
      return {results,size,selection,above,suspended,resumed,labels,retained,mutations};
    },
    utility() {
      tools.click();
      panel = group.show("tools",utility);
      panel.focus();
      return panel.element.querySelector("input").valueAsNumber;
    },
    minimize() {
      const field = el("title");
      field.focus();
      field.value = "Revised";
      field.setSelectionRange(2,4);
      child.minimize?.();
      return [group.isOpen("desk"),group.isVisible?.("desk") ?? true,desk.textContent,menu.textContent];
    },
    restored() {
      const field = el("title");
      const state = [field?.value ?? null,field===document.activeElement,field?.selectionStart ?? null,
        field?.selectionEnd ?? null,desk.textContent,menu.textContent];
      group.hide("desk");
      return state;
    },
    alert, answers:()=>assertive,
    marked() {
      const {element,close} = showAlert(group,"marked",{title:"Save?",message:"Save the title?",accept:"Save",onResult(){}});
      element.dispatchEvent(new CompositionEvent("compositionstart",{bubbles:true}));
      element.dispatchEvent(new KeyboardEvent("keydown",{key:"Enter",bubbles:true,cancelable:true}));
      const open = group.isOpen("marked");
      element.dispatchEvent(new CompositionEvent("compositionend",{bubbles:true}));
      close();
      return open;
    },
    guard() {
      const button = el("one");
      const clicked = ()=>{button.click(); const shown=dialog.open; if (shown) dialog.close(); return shown;};
      button.setAttribute("aria-disabled","true");
      const disabled = clicked();
      button.removeAttribute("aria-disabled");
      button.addEventListener("click",e=>e.preventDefault(),{once:true,capture:true});
      const veto = clicked();
      button.hidden = true;
      const hidden = clicked();
      button.hidden = false;
      const find = el("find");
      find.focus();
      find.dispatchEvent(new KeyboardEvent("keydown",{key:",",ctrlKey:true,repeat:true,bubbles:true,cancelable:true}));
      const repeated = dialog.open;
      if (dialog.open) dialog.close();
      return {disabled,veto,hidden,repeated,submits};
    },
    destroy() {
      group.destroy();
      controller.destroy();
      library.destroy();
      controller.open();
      const stale = dialog.open;
      if (dialog.open) dialog.close();
      glass.forEach(b=>b.destroy());
      return stale;
    },
  };
}

async function verify(page,profile) {
  await page.evaluate(setup);
  const native = await page.evaluate(()=>study.native());
  const expected = scenes[profile.colorScheme].steps.map(({controls, ...row})=>row);
  if (!baseline) {
    const actual = native.results.map(({expanded,...row})=>row);
    // SwiftUI may reuse a window number after Close. Each new Web mount
    // must have a fresh identity, with only one live instance of each key.
    for (const row of expected) {
      if (row.step==="reopen desk") row.desk = 4;
      if (row.step==="reopen tools") row.tools = 3;
    }
    assert.deepEqual(actual,expected);
    for (const row of native.results) {
      const shown = !!row.desk && !row.minimized;
      assert.deepEqual(row.expanded,[shown,shown,!!row.tools]);
    }
    assert.deepEqual(native.size,[360,190]);
    assert.deepEqual(native.selection,[1,5,"backward"]);
    for (const key of ["above","suspended","resumed","retained"]) assert(native[key],key);
    assert.deepEqual(native.labels,["Hide Writing Desk","Hide Writing Desk","+ Show Desk Tools"]);
    assert.equal(native.mutations,0);
  }
  const minimized = await page.evaluate(()=>study.minimize());
  await page.locator("#menu").press("Enter");
  const restored = await page.evaluate(()=>study.restored());
  if (!baseline) {
    assert.deepEqual(minimized,[true,false,"Show Writing Desk","Show Writing Desk"]);
    assert.deepEqual(restored,["Revised",true,2,4,"Hide Writing Desk","Hide Writing Desk"]);
    assert.equal(await page.evaluate(()=>study.handoff()),"Another draft");
    assert.equal(await page.evaluate(()=>study.utility()),100);
    const slider = page.getByRole("slider",{name:"Strength"});
    await slider.press("Home");
    assert.equal(await slider.inputValue(),"0");
    await page.locator("#tools").press("Enter");
    assert(!await slider.isVisible());
    await page.locator("#tools").tap();
    assert.equal(await slider.inputValue(),"0");
    await page.locator("#tools").tap();
    assert(!await slider.isVisible());
  }
  const guard = await page.evaluate(()=>study.guard());
  if (!baseline) assert.deepEqual(guard,{disabled:false,veto:false,hidden:false,repeated:false,submits:0});
  const dialog = page.getByRole("dialog",{name:"Library Settings"});
  const field = dialog.getByRole("textbox",{name:"Profile"});
  const routing = requests[profile.colorScheme].swiftui.profile_routing;
  const frame = await page.locator("[data-settings]").elementHandle();
  // Native Escape can finish after Playwright returns from keyup.
  // Wait only for dismissal. Capture focus in the very first closed
  // sample so a delayed redirect cannot rescue the wrong requester.
  async function checkReturn(expected) {
    const closed = await page.waitForFunction(element=>!element.open && ({
      connected:element.isConnected, active:document.activeElement?.id,
    }),frame);
    assert.deepEqual(await closed.jsonValue(),{connected:true, active:expected},
      [page.context().browser().browserType().name(),profile.device,profile.colorScheme,"Settings focus"].join(" "));
    await closed.dispose();
  }
  const trigger = page.locator("#two");
  await trigger.press("Enter");
  const second = await dialog.isVisible();
  if (!baseline) assert(second);
  if (second) {
    assert(await field.evaluate(f=>f===document.activeElement));
    await page.keyboard.type(routing.typed);
    await page.keyboard.press("Backspace");
    assert.equal(await field.inputValue(),routing.restored);
    await page.keyboard.press("Control+,");
    assert(await dialog.evaluate((element,first)=>element===first,frame));
    await page.keyboard.press("Escape");
    await checkReturn("two");
  }
  const primary = page.locator("#one");
  await primary.tap();
  assert(await dialog.isVisible());
  assert(await dialog.evaluate((element,first)=>element===first,frame));
  const profileText = await field.inputValue();
  if (!baseline) assert.equal(profileText,routing.restored);
  await dialog.getByRole("button",{name:"Done"}).tap();
  await checkReturn("one");
  const states = settings[profile.colorScheme].swiftui.states;
  const results = page.getByRole("option");
  const find = page.locator("#find");
  await find.focus();
  assert.deepEqual(await results.allTextContents(),states["second-filtered"].visible);
  await find.press("Control+,");
  assert(await dialog.getByRole("textbox",{name:"Profile"}).evaluate(f=>f===document.activeElement));
  await page.keyboard.press("Escape");
  assert.deepEqual(await results.allTextContents(),states["second-return"].visible);
  await page.keyboard.type("z");
  const places = await results.allTextContents();
  assert.deepEqual(places,states["second-typed"].visible);
  assert.equal(await find.inputValue(),"la");
  assert(await page.locator("#places").evaluate(f=>f===document.activeElement));
  await find.fill("lak");
  assert.deepEqual(await results.allTextContents(),states["second-refocused"].visible);
  await primary.press("Space");
  await dialog.waitFor();
  await primary.evaluate(f=>f.remove());
  await page.keyboard.press("Escape");
  await page.evaluate(()=>new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r))));
  const recovered = await page.locator("#places").evaluate(f=>f===document.activeElement);
  if (!baseline) assert(recovered,await page.evaluate(()=>document.activeElement.outerHTML.slice(0,95)));
  const alert = page.getByRole("alertdialog",{name:"Clear stops?"});
  await page.evaluate(()=>{study.alert();});
  assert.equal(await alert.getAttribute("aria-describedby"),await alert.locator("p").getAttribute("id"));
  assert.notEqual(await alert.getAttribute("aria-modal"),"true");
  const tree = await alert.ariaSnapshot();
  assert(tree.includes('alertdialog "Clear stops?"') && tree.includes('button "Keep stops"') && tree.includes('button "Clear"'));
  await alert.getByRole("button",{name:"Keep stops"}).tap();
  await page.evaluate(()=>{study.alert();});
  await page.keyboard.press("Enter");
  assert(await alert.isVisible());
  await alert.getByRole("button",{name:"Clear",exact:true}).tap();
  await page.evaluate(()=>{study.alert();});
  await alert.getByRole("button",{name:"Clear",exact:true}).press("Enter");
  const answers = await page.evaluate(()=>study.answers());
  assert.deepEqual(answers,[false,true,true]);
  const marked = await page.evaluate(()=>study.marked());
  const stale = await page.evaluate(()=>study.destroy());
  if (!baseline) {
    assert(marked);
    assert(!stale);
  }
  return {native,minimized,restored,guard,second,profileText,places,recovered,answers,tree,marked,stale};
}

async function popup(page) {
  await page.evaluate(async ()=>{
    const {createWindowGroup,showAlert} = await import("/index.mjs");
    document.body.innerHTML = '<button id="toggle"></button><button id="raise">Raise</button><button id="clear">Clear</button><main></main>';
    const toggle = document.querySelector("#toggle");
    const group = createWindowGroup(document.querySelector("main"),{returnFocus:toggle});
    const events = [];
    let handle;
    const desk = {title:"Writing Desk",mount(scene) {
      events.push("mount");
      handle = scene;
      const input = scene.element.ownerDocument.createElement("input");
      scene.element.append(input);
      return {focus:()=>input.focus(),destroy:()=>events.push(scene.signal.aborted ? "abort" : "live")};
    },onClose:reason=>events.push(reason)};
    group.bindVisibility(toggle,"desk",desk);
    document.querySelector("#raise").onclick = ()=>group.show("desk",desk);
    const answers = [];
    document.querySelector("#clear").onclick = ()=>showAlert(group,"clear",{title:"Clear stops?",
      message:"Remove all stops?",accept:"Clear",cancel:"Keep stops",destructive:true,onResult:value=>answers.push(value)});
    window.roundtrip = {events,answers,minimize:()=>handle.minimize(),destroy:group.destroy};
  });
  const toggle = page.locator("#toggle");
  async function open() {
    const [child] = await Promise.all([page.waitForEvent("popup"),toggle.click()]);
    assert.equal(await toggle.textContent(),"Hide Writing Desk");
    assert.equal(await toggle.getAttribute("aria-expanded"),"true");
    assert.equal(await child.title(),"Writing Desk");
    assert.equal(await child.evaluate(()=>window.opener),null);
    return child;
  }
  const child = await open();
  const field = child.getByRole("textbox");
  await field.fill("North pier");
  await page.locator("#raise").click();
  assert.equal(page.context().pages().length,2);
  assert.equal(await field.inputValue(),"North pier");
  assert.equal(await page.evaluate(()=>roundtrip.minimize()),false);
  await child.close();
  await page.waitForFunction(()=>document.querySelector("#toggle").textContent==="Show Writing Desk");
  assert.equal(await toggle.getAttribute("aria-expanded"),"false");
  const reopened = await open();
  assert.equal(await reopened.getByRole("textbox").inputValue(),"");
  await Promise.all([reopened.waitForEvent("close"),toggle.click()]);
  const clear = page.locator("#clear");
  for (const step of ["cancel","confirm","external"]) {
    const [child] = await Promise.all([page.waitForEvent("popup"),clear.click()]);
    const dialog = child.getByRole("alertdialog",{name:"Clear stops?"});
    await dialog.waitFor();
    await dialog.press("Enter");
    assert(await dialog.isVisible());
    if (step==="external") await child.close();
    else {
      const name = step==="cancel" ? "Keep stops" : "Clear";
      // Firefox can destroy the page before the click acknowledgement.
      const closed = child.waitForEvent("close");
      const click = dialog.getByRole("button",{name,exact:true}).click().catch(error=>{
        if (!/has been closed/i.test(error.message)) throw error;
      });
      await Promise.all([closed,click]);
    }
  }
  await page.waitForFunction(()=>roundtrip.answers.length===3);
  const {events,answers} = await page.evaluate(()=>{
    roundtrip.destroy();
    return {events:roundtrip.events,answers:roundtrip.answers};
  });
  assert.deepEqual(events,["mount","abort","external","mount","abort","close"]);
  assert.deepEqual(answers,[false,true,false]);
  return {events,answers};
}

for (const engine of [chromium,firefox,webkit]) {
  const browser = await engine.launch();
  try {
    for (const profile of profiles) {
      const {device,colorScheme,width,height,scale} = profile;
      const page = await browser.newPage({colorScheme,viewport:{width,height},deviceScaleFactor:scale,hasTouch:true});
      page.setDefaultTimeout(5500);
      await page.route("http://localhost/**",route=>{
        const path = new URL(route.request().url()).pathname;
        return path==="/" ? route.fulfill({contentType:"text/html",body:
          '<!doctype html><meta name="color-scheme" content="light dark"><link rel="stylesheet" href="/layout.css"><body></body>'}) :
          route.fulfill({path:join(folder,version,path)});
      });
      await page.goto("http://localhost/");
      assert.deepEqual(await page.evaluate(()=>[innerWidth,innerHeight,devicePixelRatio,matchMedia("(prefers-color-scheme: dark)").matches]),
        [width,height,scale,colorScheme==="dark"]);
      const result = await verify(page,profile);
      if (!baseline && device==="desktop") result.popup = await popup(page);
      assert.deepEqual(await page.pageErrors(),[]);
      console.log(JSON.stringify({version,browser:engine.name(),build:browser.version(),device,colorScheme,width,height,scale,
        referenceOS:profile.os,...result}));
      await page.close();
    }
  } finally {await browser.close();}
}
