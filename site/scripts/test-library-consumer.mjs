import assert from "node:assert/strict";

// Use the distributed controllers and a modal, without the showcase.
// The first bare key after Settings closes must leave Pine selected.
export async function checkLibraryReturn(page, src) {
  const original = page.viewportSize();
  const fixture = await page.evaluateHandle(async src => {
    const {mountLibrary,mountLibrarySettings} = await import(src);
    const root = document.body.appendChild(document.createElement("section"));
    root.id = "library-return";
    root.style.cssText = "position:fixed;inset:0;z-index:1000;background:Canvas";
    root.innerHTML = `<button data-open-settings>Settings</button><span data-summary></span>
      <input type="search" aria-label="Find places" aria-controls="place-results">
      <div role="listbox" id="place-results" tabindex="0">
        <div role="option" id="lake" aria-label="Lake" data-preview="Still" aria-selected="true">Lake</div>
        <div role="option" id="pine" aria-label="Pine" data-preview="Green">Pine</div>
      </div>
      <span data-count></span><span data-empty></span><span data-title></span>
      <span data-description></span><span data-totals></span>
      <button data-previous>Previous</button><button data-next>Next</button><button data-actions>Actions</button>
      <div role="menu" hidden><button data-review>Review</button><button data-remove>Remove</button></div>
      <dialog data-settings><form method="dialog">
        <label>Profile<input name="profile" maxlength="40" autofocus></label>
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
  },src);
  try {
    const host = page.locator("#library-return"), search = host.getByRole("searchbox");
    const list = host.getByRole("listbox"), profile = host.getByRole("textbox");
    const opener = host.getByRole("button",{name:"Settings",exact:true});
    const check = async target => {
      assert(await target.evaluate(el => document.activeElement===el));
      await page.keyboard.press("z");
      assert.equal(await search.inputValue(),"p");
      assert.equal(await list.getAttribute("aria-activedescendant"),"pine");
      assert.deepEqual(await list.getByRole("option",{selected:true}).allTextContents(),["Pine"]);
      assert.equal(await host.locator("[data-count]").textContent(),"1 place");
      assert.equal(await host.locator("[data-summary]").textContent(),"Atlas · Previews on · Medium · 50%");
    };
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
    await profile.fill("Atlas");
    await profile.evaluate(el=>el.setSelectionRange(1,4,"backward"));
    await page.setViewportSize({width:390,height:600});
    // WebKit can dispatch this first resize after setViewportSize resolves.
    // Let it reach the dialog before starting the pen gesture below. Only
    // the second resize should cancel that gesture.
    await page.evaluate(() => new Promise(done => requestAnimationFrame(() => requestAnimationFrame(done))));
    assert.deepEqual(await profile.evaluate(el=>[el===document.activeElement,el.value,
      el.selectionStart,el.selectionEnd,el.selectionDirection]),[true,"Atlas",1,4,"backward"]);
    await page.keyboard.press("Escape");
    await check(list);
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
  } finally {
    await fixture.evaluate(destroy => destroy());
    await fixture.dispose();
    await page.setViewportSize(original);
  }
}
