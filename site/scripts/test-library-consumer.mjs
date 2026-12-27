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
        <span data-percent></span><input type="range" name="strength" min="0" max="100" value="50">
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
    await list.press("Home");
    await search.press("Control+,");
    await profile.fill("Atlas");
    await profile.evaluate(el=>el.setSelectionRange(1,4,"backward"));
    await page.setViewportSize({width:390,height:600});
    assert.deepEqual(await profile.evaluate(el=>[el===document.activeElement,el.value,
      el.selectionStart,el.selectionEnd,el.selectionDirection]),[true,"Atlas",1,4,"backward"]);
    await page.keyboard.press("Escape");
    await check(list);
    await list.press("Control+,");
    assert.equal(await profile.inputValue(),"Atlas");
    // Resize with an active pen preview. A delayed up must not publish
    // the cancelled edit to the Library or move the selection.
    const strength = host.getByRole("slider");
    const pen = (type,fraction) => strength.evaluate((el,[type,fraction])=>{
      const box = el.getBoundingClientRect();
      el.dispatchEvent(new PointerEvent(type,{pointerId:54,pointerType:"pen",isPrimary:true,
        bubbles:true,cancelable:true,clientX:box.left+fraction*box.width,clientY:box.top+box.height/2}));
      return el.getAttribute("aria-valuetext");
    },[type,fraction]);
    await pen("pointerdown",.5);
    assert.equal(await pen("pointermove",1),"100%");
    await page.setViewportSize(original);
    await host.locator('[name=strength][aria-valuetext="50%"]').waitFor();
    assert.equal(await pen("pointerup",1),"50%");
    await host.getByRole("button",{name:"Done"}).press("Enter");
    await check(list);
    await opener.press("Enter");
    await profile.press("Escape");
    await check(opener);
  } finally {
    await fixture.evaluate(destroy => destroy());
    await fixture.dispose();
    await page.setViewportSize(original);
  }
}
