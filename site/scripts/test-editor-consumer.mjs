import assert from "node:assert/strict";

export async function checkOverflow(page, src) {
  await page.evaluate(async src => {
    const {mountToolbar} = await import(src);
    const root = document.body.appendChild(document.createElement("div"));
    root.className = "gl-toolbar";
    root.style.cssText = "position:fixed;inset:0 auto auto 0;width:164px;z-index:500";
    root.innerHTML = '<span data-toolbar-title>Edit</span>' +
      '<div class="gl-control-group"><button aria-disabled="true">Undo</button></div>' +
      '<div class="gl-control-group"><button disabled>Redo</button></div>' +
      '<div class="gl-control-group"><button>Save</button></div><button data-more>Options</button>';
    const [undo, redo, save, more] = root.querySelectorAll("button"), clicks = [];
    for (const button of [undo, redo, save]) button.onclick = () => clicks.push(button.textContent);
    window.commands = {root, undo, redo, save, more, clicks, bar:mountToolbar(root)};
  }, src);
  const more = page.getByRole("button", {name:"Options", exact:true});
  const undo = page.getByRole("menuitem", {name:"Undo"});
  const clicks = () => page.evaluate(() => commands.clicks);
  for (const key of ["click", "Enter", "Space"]) {
    await more.click();
    assert(await undo.isDisabled());
    assert(await page.getByRole("menuitem", {name:"Redo"}).isDisabled());
    await page.evaluate(() => {
      const {root, undo, redo, save} = commands;
      const [a,b,c] = root.querySelectorAll("dialog button");
      // Synchronous dispatch beats the observer. A moved command may even
      // remain connected, but no longer belongs to this toolbar.
      undo.removeAttribute("aria-disabled");
      redo.disabled = false;
      a.disabled = b.disabled = false;
      undo.setAttribute("aria-disabled","true");
      redo.disabled = true;
      document.body.append(save);
      a.click(); b.click(); c.click();
      root.querySelectorAll(".gl-control-group")[2].append(save);
    });
    const n = ["click", "Enter", "Space"].indexOf(key);
    assert.deepEqual(await clicks(), Array(n).fill("Undo"));
    await page.evaluate(() => commands.undo.removeAttribute("aria-disabled"));
    assert(await undo.isEnabled());
    await undo.focus();
    await page.evaluate(() => commands.undo.setAttribute("aria-disabled","true"));
    assert(await undo.isDisabled());
    assert(await page.evaluate(() => document.activeElement.textContent === "Save"));
    await page.evaluate(() => commands.undo.removeAttribute("aria-disabled"));
    if (key === "click") await undo.click();
    else await undo.press(key);
    assert.deepEqual(await clicks(), Array(n+1).fill("Undo"));
    assert(await more.evaluate(el => el === document.activeElement));
    await page.evaluate(() => commands.undo.setAttribute("aria-disabled","true"));
  }
  await more.click();
  await page.keyboard.press("Escape");
  assert(await more.evaluate(el => el === document.activeElement));
  await page.evaluate(() => {
    commands.bar.destroy();
    commands.root.remove();
    delete window.commands;
  });
}
