import assert from "node:assert/strict";
import {tabKey} from "./tab-key.mjs";

// The IME may own a key even when that event lacks isComposing.
// Keep the current selection and let the operating system handle it.
async function checkFindComposition(page, search, list) {
  await search.focus();
  assert.deepEqual(await search.evaluate(el => {
    const host = el.closest("section"), results = host.querySelector('[role="listbox"]');
    const state = () => [el === document.activeElement, host.querySelector("dialog").open,
      results.getAttribute("aria-activedescendant"), host.querySelector("[data-count]").textContent];
    const shortcut = init => el.dispatchEvent(new KeyboardEvent("keydown",
      {bubbles:true, cancelable:true, key:",", ...init}));
    el.dispatchEvent(new CompositionEvent("compositionstart",{bubbles:true}));
    el.value = "pin";
    el.dispatchEvent(new InputEvent("input",{bubbles:true}));
    const draft = state();
    const ctrl = shortcut({ctrlKey:true});
    const during = state();
    el.value = "";
    el.dispatchEvent(new CompositionEvent("compositionend",{bubbles:true}));
    const cmd = shortcut({metaKey:true,keyCode:229});
    const cancelled = state();
    // The toolbar can act before the field blurs. Its own list refresh
    // must not apply the pending filter, even when no input event fired.
    el.dispatchEvent(new CompositionEvent("compositionstart",{bubbles:true}));
    el.value = "zzz";
    host.querySelector("[data-next]").click();
    const next = state();
    el.value = "";
    el.dispatchEvent(new CompositionEvent("compositionend",{bubbles:true}));
    host.querySelector("[data-previous]").click();
    el.focus();
    return {ctrl,cmd,draft,during,cancelled,next};
  }), {ctrl:true,cmd:true,draft:[true,false,"lake","2 places"],
    during:[true,false,"lake","2 places"],cancelled:[true,false,"lake","2 places"],
    next:[false,false,"pine","2 places"]});
  if (page.context().browser().browserType().name() !== "chromium") return;
  // Exercise a browser-owned marked range across a resize, cancellation
  // and replacement. No temporary text may reach the option list.
  const session = await page.context().newCDPSession(page);
  const original = page.viewportSize();
  const mark = text => session.send("Input.imeSetComposition",{
    text, selectionStart:text.length, selectionEnd:text.length,
  });
  try {
    await mark("ピ");
    await page.setViewportSize({width:390,height:500});
    await mark("ピン");
    assert.equal(await search.inputValue(),"ピン");
    assert.equal(await list.getAttribute("aria-activedescendant"),"lake");
    await mark("");
    assert.equal(await search.inputValue(),"");
    await mark("pin");
    await session.send("Input.insertText",{text:"p"});
    assert.equal(await search.inputValue(),"p");
    assert.deepEqual(await list.getByRole("option").allTextContents(),["Pine"]);
    assert.equal(await list.getAttribute("aria-activedescendant"),null);
  } finally {
    await session.detach();
    await page.setViewportSize(original);
  }
}

// Use the distributed controllers and a modal, without the showcase.
// The first bare key after Settings closes must leave Pine selected.
export async function checkLibraryReturn(page, src, {baseline = false} = {}) {
  const original = page.viewportSize();
  const fixture = await page.evaluateHandle(async ([libraryURL, settingsURL]) => {
    const {mountLibrary} = await import(libraryURL);
    const {mountLibrarySettings} = await import(settingsURL);
    const root = document.body.appendChild(document.createElement("section"));
    root.id = "library-return";
    root.style.cssText = "position:fixed;inset:0;z-index:1000;background:Canvas";
    root.innerHTML = `<button data-open-settings>Settings</button><span data-summary></span>
      <input type="search" autocomplete="off" spellcheck="false" aria-label="Find places" aria-controls="place-results">
      <div role="listbox" id="place-results" tabindex="0">
        <div role="option" id="lake" aria-label="Lake" data-preview="Still" aria-selected="true">Lake</div>
        <div role="option" id="pine" aria-label="Pine" data-preview="Green">Pine</div>
      </div>
      <span data-count></span><span data-empty></span><span data-title></span>
      <span data-description></span><span data-totals></span>
      <button data-previous>Previous</button><button data-next>Next</button><button data-actions>Actions</button>
      <div role="menu" hidden><button data-review>Review</button><button data-remove>Remove</button></div>
      <dialog data-settings><form method="dialog">
        <label>Profile<input name="profile" type="text" autocomplete="off" maxlength="40" autofocus></label>
        <label>Previews<input name="previews" type="checkbox" checked></label>
        <div role="radiogroup">
          <button type="button" role="radio">Small</button><button type="button" role="radio">Medium</button>
          <button type="button" role="radio">Large</button>
        </div>
        <span data-percent style="display:block"></span>
        <input type="range" name="strength" min="0" max="100" value="50">
        <button>Done</button>
      </form></dialog>`;
    const library = mountLibrary(root), settings = mountLibrarySettings(root);
    return () => { settings.destroy(); library.destroy(); root.remove(); };
  },Array.isArray(src) ? src : [src,src]);
  try {
    const host = page.locator("#library-return"), search = host.getByRole("searchbox");
    const list = host.getByRole("listbox"), profile = host.getByRole("textbox");
    const opener = host.getByRole("button",{name:"Settings",exact:true});
    const check = async (target, expectEscape = false) => {
      const [focused,delivered] = await target.evaluate(el => [document.activeElement===el,
        el.closest("section").querySelector("[name=profile]").dataset.escape]);
      if (expectEscape) assert.equal(delivered,"trusted","Profile did not receive a trusted Escape keydown outside composition");
      assert(focused,"Settings did not restore focus");
      await page.keyboard.press("z");
      assert.equal(await search.inputValue(),"p");
      assert.equal(await list.getAttribute("aria-activedescendant"),"pine");
      assert.deepEqual(await list.getByRole("option",{selected:true}).allTextContents(),["Pine"]);
      assert.equal(await host.locator("[data-count]").textContent(),"1 place");
      assert.equal(await host.locator("[data-summary]").textContent(),"Atlas · Previews on · Medium · 50%");
    };
    await checkFindComposition(page,search,list);
    await search.fill("p");
    // Reselecting a filtered option must leave every option untouched.
    // A host can rename that option before the next step, without input.
    assert.deepEqual(await list.evaluate(list=>{
      const pine = list.querySelector("#pine");
      const home = () => list.dispatchEvent(new KeyboardEvent("keydown",{key:"Home",bubbles:true}));
      const state = () => [list.getAttribute("aria-activedescendant"),pine.hidden,pine.getAttribute("aria-selected")];
      const observer = new MutationObserver(()=>{});
      observer.observe(list,{attributes:true,subtree:true});
      home();
      const writes = () => observer.takeRecords().filter(r=>r.target!==list).map(r=>r.target.id+" "+r.attributeName);
      const first = writes();
      home();
      const repeated = writes();
      observer.disconnect();
      pine.setAttribute("aria-label","Cedar");
      home();
      const renamed = state();
      pine.setAttribute("aria-label","Pine");
      list.parentNode.querySelector('[type="search"]').dispatchEvent(new Event("input"));
      return {first,repeated,renamed,restored:state()};
    }),{first:["pine aria-selected"],repeated:[],renamed:[null,true,"false"],restored:["pine",false,"true"]});
    await list.press("Home");
    await search.press("Control+,");
    // Type over the selected profile without refocusing it. Firefox can send
    // only Escape keyup after a resize. Distinguish missing input from a
    // failure to restore focus without waiting or sending a second Escape.
    await page.keyboard.type("Atlas");
    await profile.evaluate(el=>{
      el.setSelectionRange(1,4,"backward");
      el.addEventListener("keydown",event=>{
        if (event.key==="Escape" && event.isTrusted && !event.isComposing && event.keyCode!==229)
          el.dataset.escape = "trusted";
      },{once:true});
    });
    await page.setViewportSize({width:390,height:600});
    // WebKit can dispatch this first resize after setViewportSize resolves.
    // Let it reach the dialog before starting the pen gesture below. Only
    // the second resize should cancel that gesture.
    await page.evaluate(() => new Promise(done => requestAnimationFrame(() => requestAnimationFrame(done))));
    assert.deepEqual(await profile.evaluate(el=>[el===document.activeElement,el.value,
      el.selectionStart,el.selectionEnd,el.selectionDirection]),[true,"Atlas",1,4,"backward"]);
    await page.keyboard.press("Escape");
    await check(list,true);
    await list.press("Control+,");
    assert.equal(await profile.inputValue(),"Atlas");
    // Resize with an active pen preview. A delayed up must not publish
    // the cancelled edit to the Library or move the selection.
    const strength = host.getByRole("slider");
    const pen = (type,fraction,reopen=false) => strength.evaluate(async (el,[type,fraction,reopen])=>{
      let closed;
      if (reopen) {
        // A new contact can begin before the previous presentation's
        // close event. Wait for that event before moving the pen again.
        const modal = el.closest("dialog");
        closed = new Promise(done => modal.addEventListener("close",done,{once:true}));
        modal.close();
        document.querySelector("#library-return [data-open-settings]").click();
      }
      const box = el.getBoundingClientRect();
      el.dispatchEvent(new PointerEvent(type,{pointerId:54,pointerType:"pen",isPrimary:true,
        bubbles:true,cancelable:true,clientX:box.left+fraction*box.width,clientY:box.top+box.height/2}));
      if (closed) await closed;
      return el.getAttribute("aria-valuetext");
    },[type,fraction,reopen]);
    await pen("pointerdown",.5);
    assert.equal(await pen("pointermove",1),"100%");
    await page.setViewportSize(original);
    await host.locator('[name=strength][aria-valuetext="50%"]').waitFor();
    assert.equal(await pen("pointerup",1),"50%");
    await host.getByRole("button",{name:"Done"}).press("Enter");
    await check(list);
    // The first Escape rolls back the mouse drag. A late move and up
    // cannot commit it, and only a second Escape dismisses the modal.
    await list.press("Control+,");
    await strength.evaluate(el => {
      el.dataset.changes = "";
      el.addEventListener("change",() => el.dataset.changes += el.value+" ");
    });
    const track = await strength.boundingBox(), y = track.y+track.height/2;
    await page.mouse.move(track.x+track.width/2,y);
    await page.mouse.down();
    await page.mouse.move(track.x+track.width*.9,y);
    assert(Number(await strength.inputValue())>80, "No mouse preview");
    await page.keyboard.press("Escape");
    await page.mouse.move(track.x+track.width*.25,y);
    await page.mouse.up();
    assert(await host.getByRole("dialog").isVisible());
    assert.equal(await strength.inputValue(),"50");
    assert.equal(await strength.getAttribute("data-changes"),"");
    assert(await strength.evaluate(el=>el===document.activeElement));
    await page.keyboard.press("Escape");
    await check(list);

    // A close and reopen in a single turn must not cancel this fresh
    // stroke. Each release and the first keyboard step commit once.
    await list.press("Control+,");
    assert.equal(await pen("pointerdown",.5,true),"50%");
    assert.equal(await pen("pointermove",0),"0%");
    assert.equal(await pen("pointerup",0),"0%");
    await page.keyboard.press("ArrowRight");
    assert.equal(await strength.getAttribute("aria-valuetext"),"1%");
    await pen("pointerdown",.5);
    assert.equal(await pen("pointerup",.5),"50%");
    assert.equal(await strength.getAttribute("data-changes"),"0 1 50 ");
    await page.keyboard.press("Escape");
    await check(opener);
    await opener.press("Enter");
    await profile.press("Escape");
    await check(opener);
    return await settingsFocus(page,host,baseline);
  } finally {
    await fixture.evaluate(destroy => destroy());
    await fixture.dispose();
    await page.setViewportSize(original);
  }
}

// Stay within the active modal when a field changes availability. Leaving a
// marked range behind must not disable editing in the next presentation.
async function settingsFocus(page,host,baseline) {
  const opener = host.locator("[data-open-settings]");
  const modal = host.locator("[data-settings]");
  const profile = modal.locator("[name=profile]");
  const tab = await tabKey(page);
  const active = () => host.evaluate(root => {
    const el = document.activeElement;
    if (el === root.querySelector("[data-open-settings]")) return "opener";
    if (el.matches("button")) return el.textContent;
    return el.getAttribute("name") || el.localName;
  });
  const held = async () => {
    const sequence = [];
    for (let i=0; i<4; i++) {
      await page.keyboard.down("Enter");
      sequence.push(await active());
    }
    await page.keyboard.up("Enter");
    return sequence;
  };
  const reopen = async () => {
    await modal.evaluate(dialog => {
      dialog.close();
      dialog.closest("section").querySelector("[data-open-settings]").click();
    });
    assert.equal(await active(),"profile");
  };
  await opener.focus();
  const open = await held();
  if (!baseline) assert.deepEqual(open,Array(4).fill("profile"));
  await reopen();
  await modal.getByRole("button",{name:"Done"}).focus();
  const close = await held();
  if (!baseline) assert.deepEqual(close,Array(4).fill("opener"));
  await reopen();
  const traverse = async (reverse,count) => {
    const result = [];
    for (let i=0; i<count; i++) {
      await page.keyboard.press((reverse?"Shift+":"")+tab);
      result.push(await active());
    }
    return result;
  };
  const reverse = await traverse(true,5);
  await profile.focus();
  const forward = await traverse(false,5);
  await profile.focus();
  await modal.evaluate(dialog => {
    dialog.querySelector("[name=previews]").disabled = true;
    dialog.querySelector("[role=radiogroup]").inert = true;
    dialog.querySelector("button:not([type])").hidden = true;
  });
  const conditional = await traverse(true,2);
  if (!baseline) {
    assert.deepEqual(reverse,["Done","strength","Medium","previews","profile"]);
    assert.deepEqual(forward,["previews","Medium","strength","Done","profile"]);
    assert.deepEqual(conditional,["strength","profile"]);
  }
  await profile.focus();
  const delegated = await profile.evaluate(field=>{
    const modal = field.closest("dialog");
    const child = modal.appendChild(document.createElement("dialog"));
    child.innerHTML = "<button>Close</button>";
    child.showModal();
    const key = (target,init) => target.dispatchEvent(new KeyboardEvent("keydown",
      {bubbles:true,cancelable:true,...init}));
    const nested = key(child.querySelector("button"),{key:"Tab"});
    child.close();
    child.remove();
    field.focus();
    const modified = key(field,{key:"Tab",ctrlKey:true});
    const translated = key(field,{key:"Tab",keyCode:229});
    field.dispatchEvent(new CompositionEvent("compositionstart",{bubbles:true}));
    field.value = "未確定";
    field.dispatchEvent(new InputEvent("input",{isComposing:true,bubbles:true}));
    const composing = key(field,{key:"Tab"});
    return {nested,modified,translated,composing};
  });
  assert(Object.values(delegated).every(Boolean));
  await reopen();
  const restored = await profile.inputValue();
  await page.keyboard.type("Shore");
  const edited = await host.locator("[data-summary]").textContent();
  if (!baseline) {
    assert.equal(restored,"Atlas");
    assert.equal(edited,"Shore · Previews on · Medium · 50%");
  }
  return {tab,open,close,reverse,forward,conditional,delegated,restored,edited};
}
