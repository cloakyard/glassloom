import assert from "node:assert/strict";

// Work through the versioned JS and CSS with live, nested children.
export async function checkPaneConsumer(page, src) {
  const result = await page.evaluate(async src => {
    const {mountSplitPanes, mountArrangement} = await import(src);
    const settle = () => new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r)));
    const root = document.body.appendChild(document.createElement("div"));
    root.style.cssText = "position:fixed;left:0;top:0;width:520px;height:302px";
    root.innerHTML = '<div></div><div id="detail"><div><input></div><div></div></div>';
    const [first, detail] = root.children;
    const changes = [];
    const options = {label: "Sidebar", min: 88, secondMin: 112, initial: 240, onResize: v => changes.push(v)};
    const columns = mountSplitPanes(root, options);
    const rows = mountSplitPanes(detail, {axis: "vertical", min: 48, secondMin: 64, initial: 110});
    const editor = detail.querySelector("input");
    editor.value = "draft";
    editor.focus();
    editor.setSelectionRange(1, 3);
    const read = () => [first.offsetWidth, detail.offsetWidth, detail.firstElementChild.offsetHeight,
      detail.lastElementChild.offsetHeight, columns.value, columns.preferred];
    await settle();
    const full = read();
    root.style.width = "280px";
    await settle();
    const narrow = read();
    root.style.width = "150px";
    await settle();
    const clipped = read();
    root.style.width = "520px";
    await settle();
    const restored = read();
    const draft = [editor === document.activeElement, editor.value, editor.selectionStart, editor.selectionEnd];
    root.dir = "rtl";
    columns.divider.focus();
    columns.divider.dispatchEvent(new KeyboardEvent("keydown", {key: "ArrowLeft", bubbles: true}));
    const rtl = [first.offsetWidth, first.offsetLeft, columns.divider.getAttribute("aria-controls") === first.id];
    const saved = columns.preferred;
    rows.destroy();
    columns.destroy();
    const remount = mountSplitPanes(root, {...options, initial: saved});
    const savedSize = first.offsetWidth;
    const invalid = remount.update(NaN);
    remount.update(null);
    const reset = remount.value;
    remount.destroy();
    const clean = [root.childElementCount, first.hasAttribute("id"), root.querySelector("[role=separator]") === null];
    const layout = mountArrangement(root, {primary: {width: 300, height: 158}, secondary: {width: 160, height: 92},
      fraction: .32, gap: 12});
    const placements = [];
    for (const [w, h] of [[472, 282], [471.75, 262], [471.75, 261.75], [152, 220], [472, 282]]) {
      root.style.width = w + "px";
      root.style.height = h + "px";
      await settle();
      const {primary, secondary, placement} = layout.frames;
      for (const [el, frame] of [[first, primary], [detail, secondary]]) {
        const rect = el.getBoundingClientRect();
        for (const k of ["x", "y", "width", "height"]) {
          if (Math.abs(rect[k] - frame[k]) > .05) throw new Error([placement, k, rect[k], frame[k]]);
        }
      }
      placements.push(placement);
    }
    layout.update({overlay: true});
    const cover = [first.offsetWidth, detail.offsetLeft, detail.contains(document.elementFromPoint(70, 70)),
      document.elementFromPoint(250, 70) === first];
    layout.destroy();
    root.remove();
    return {full, narrow, clipped, restored, draft, rtl, changes, savedSize, invalid, reset, clean, placements, cover};
  }, src);
  const full = [240, 279, 110, 191, 240, 240];
  assert.deepEqual(result, {full, narrow: [167, 112, 110, 191, 167, 240], clipped: [88, 112, 110, 191, 88, 240],
    restored: full, draft: [true, "draft", 1, 3], rtl: [248, 272, true], changes: [248],
    savedSize: 248, invalid: false, reset: 259.5, clean: [2, false, true],
    placements: ["beside", "below", "trailing overlay", "bottom overlay", "beside"], cover: [472, 0, true, true]});
}
