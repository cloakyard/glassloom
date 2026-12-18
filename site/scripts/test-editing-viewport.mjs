import assert from "node:assert/strict";

// The browser lays out the real field, styled mirror and scrolling panel.
// Only the phone keyboard and visual viewport notifications are simulated.
export async function checkEditingViewport(page, src) {
  const result = await page.evaluate(async src => {
    const {mountTextEditor, createTextDocument, mountSearch} = await import(src);
    const css = document.createElement("link");
    css.rel = "stylesheet";
    css.href = new URL("documents.css", new URL(src, location.href)).href;
    await new Promise((resolve, reject) => {
      css.onload = resolve;
      css.onerror = reject;
      document.head.append(css);
    });
    const view = Object.assign(new EventTarget(), {height:innerHeight, offsetTop:0, scale:1});
    const keyboard = Object.assign(new EventTarget(), {boundingRect:new DOMRect()});
    const panel = document.body.appendChild(document.createElement("div"));
    panel.style.cssText = "position:fixed;inset:0;overflow:auto;overflow-anchor:none;background:white";
    panel.innerHTML = '<div style="height:160px"></div><div class="gl-text-editor"><textarea></textarea></div>' +
      '<div id="search"><input role="combobox" value="Lake"><div id="places" role="listbox"></div></div>' +
      '<div style="height:650px"></div>';
    const field = panel.querySelector("textarea"), query = panel.querySelector("input");
    const next = () => new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve)));
    const resize = async (height, scale=1, offsetTop=0) => {
      Object.assign(view,{height, scale, offsetTop});
      view.dispatchEvent(new Event("resize"));
      await next();
    };
    const overlay = async box => {
      keyboard.boundingRect = box;
      keyboard.dispatchEvent(new Event("geometrychange"));
      await next();
    };
    const original = (obj, key, value) => {
      const old = Object.getOwnPropertyDescriptor(obj, key);
      Object.defineProperty(obj, key, {configurable:true, value});
      return () => old ? Object.defineProperty(obj, key, old) : delete obj[key];
    };
    const restoreView = original(window, "visualViewport", view);
    const restoreKeyboard = original(navigator, "virtualKeyboard", keyboard);
    const model = createTextDocument("A\nB\nC\nD\nE\nF\nG\nNorth shore");
    const editor = mountTextEditor(field, model);
    const search = mountSearch(panel.querySelector("#search"), {matches:()=>[]});
    const scroll = scrollY;
    try {
      editor.run(doc => { doc.select(14,19); doc.format("bold"); });
      await next();
      const word = panel.querySelector(".gl-text-runs span");
      const baseline = panel.scrollTop;
      const hidden = word.getBoundingClientRect().top > 250;
      await resize(250, 2);
      const zoom = panel.scrollTop === baseline;
      await resize(250);
      const visible = word.getBoundingClientRect().bottom <= 250 && panel.scrollTop > baseline;
      const intact = document.activeElement === field && field.selectionStart === 14 &&
        field.selectionEnd === 19 && model.canUndo && word.textContent === "North";
      await resize(innerHeight);
      panel.scrollTop = 0;
      // Selecting backward keeps the first line in view, even when the other
      // endpoint and the bottom of the textarea are behind the keyboard.
      editor.run(doc => doc.select(0,19,"backward"));
      await resize(250);
      const backward = panel.scrollTop === 0 && field.selectionDirection === "backward";
      panel.scrollTop = 150;
      await resize(250,1,80);
      const above = panel.querySelector(".gl-text-runs").getBoundingClientRect().top + 12 >= 79;
      await resize(innerHeight);
      panel.scrollTop = 0;
      // If the editor itself can reveal the line, the containing panel
      // must stand still. The formatted overlay must follow native scroll.
      const longNote = createTextDocument(model.text + "\nPath".repeat(40));
      editor.setDocument(longNote);
      editor.run(doc => { doc.select(14,19); doc.format("bold"); });
      field.scrollTop = 0;
      await next();
      await resize(250);
      const mirror = field.previousElementSibling;
      const innerScroll = field.scrollTop > 0 && panel.scrollTop === 0 &&
        Math.abs(mirror.scrollTop - field.scrollTop) <= 1 &&
        mirror.querySelector("span").getBoundingClientRect().bottom <= 250;
      await resize(innerHeight);
      query.focus({preventScroll:true});
      query.setSelectionRange(1,3);
      await overlay(new DOMRect(380,190,160,180));
      const beside = panel.scrollTop === 0;
      await overlay(new DOMRect(0,270,innerWidth,370));
      const searchVisible = query.getBoundingClientRect().bottom <= 270 &&
        query.selectionStart === 1 && query.selectionEnd === 3 && document.activeElement === query;
      panel.scrollTop = 0;
      keyboard.dispatchEvent(new Event("geometrychange"));
      query.blur();
      await next();
      const blurred = panel.scrollTop === 0;
      query.focus({preventScroll:true});
      search.destroy();
      await next();
      const stopped = panel.scrollTop === 0;
      return {hidden, zoom, visible, intact, backward, above, innerScroll, beside, searchVisible, blurred, stopped,
        pageStayed:scrollY === scroll};
    } finally {
      editor.destroy();
      restoreKeyboard();
      restoreView();
      panel.remove();
      css.remove();
    }
  }, src);
  for (const [name, passed] of Object.entries(result)) assert(passed, name+" "+JSON.stringify(result));
  return result;
}
