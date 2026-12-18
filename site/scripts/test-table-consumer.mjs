import assert from "node:assert/strict";

// Exercise the installed ESM directory without importing any showcase code.
export async function checkTableConsumer(page, src) {
  const result = await page.evaluate(async src => {
    const {mountTable, moveTableRow} = await import(src);
    const host = document.body.appendChild(document.createElement("div"));
    host.style.cssText = "position:fixed;inset:0 auto auto 0;width:337px;height:153px;background:white;z-index:10";
    const rows = Array.from({length: 10000}, (_, i) => ({id: "row/" + i, label: "Row " + i, n: i}));
    let built = 0;
    const changes = [], moves = [];
    const sizeInput = document.body.appendChild(document.createElement("input"));
    sizeInput.id = "item-width";
    sizeInput.type = "number";
    const table = mountTable(host, {label: "Inventory", multiple: true, items: rows,
      columns: [{id: "label", label: "Item", sizeInput, width: 160, min: 80, max: 225},
        {id: "n", label: "Count", width: 140, min: 100, max: 220, create() {
          built++;
          return document.createElement("input");
        }, patch(el, item) { el.setAttribute("aria-label", item.label); }}],
      onChange: state => changes.push(state.columns.map(c => c.width)),
      onMove: request => moves.push(request)});
    const grid = host.querySelector('[role="treegrid"]');
    const key = key => grid.dispatchEvent(new KeyboardEvent("keydown", {key, bubbles: true, cancelable: true}));
    const mounted = () => [...host.querySelectorAll('[role="rowgroup"] [role="row"]')];
    const start = built;
    grid.focus();
    key("End");
    const jump = [table.value.cursor, built, mounted().length, mounted().at(-1).id === grid.getAttribute("aria-activedescendant")];
    key("Home");
    // Changing density must keep the live editor even when the last
    // compact row would be outside the new virtualized viewport.
    const editing = mounted().at(-1).querySelector("input");
    editing.value = "Draft";
    editing.focus();
    editing.setSelectionRange(1,4);
    table.setDensity("comfortable");
    const density = [editing.closest('[role="row"]')?.offsetHeight,
      document.activeElement === editing,editing.selectionStart,editing.selectionEnd];
    grid.focus();
    key("PageDown");
    density.push(table.value.cursor);
    table.setDensity("auto");
    density.push(mounted()[0].offsetHeight,grid.getAttribute("aria-activedescendant") ===
      mounted().find(el => el.dataset.key === table.value.cursor)?.id);
    // An unselected viewport keeps its leading row and partial offset.
    const body = host.querySelector('[role="rowgroup"]');
    body.scrollTop = 5+20*24+12;
    body.dispatchEvent(new Event("scroll"));
    table.setDensity("comfortable");
    density.push(mounted()[0].dataset.key,body.scrollTop);
    table.setDensity("compact");
    density.push(body.scrollTop);
    key("Home");
    const editor = host.querySelector("input");
    editor.value = "unfinished";
    editor.focus();
    editor.setSelectionRange(3, 6);
    editor.dispatchEvent(new KeyboardEvent("keydown", {key: "End", bubbles: true}));
    const inserted = [{id: "new", label: "New"}, ...rows];
    table.update(inserted);
    const retained = [document.activeElement === editor, editor.value, editor.selectionStart, editor.selectionEnd, table.value.cursor];
    let rejected = false;
    try { table.update([{id: "invalid", children: [rows[0]]}, ...rows]); }
    catch (error) { rejected = error instanceof TypeError; }
    const unchanged = [rejected, table.ids.length, editor.isConnected, document.activeElement === editor];
    table.update(rows.slice(1));
    const removed = [table.value.selection, document.activeElement === grid, grid.hasAttribute("aria-activedescendant")];
    const group = [{id: "g", label: "Group", children: [{id: "c", n: 3}, {id: "d", n: 2}]},
      {id: "z", n: 12}, {id: "a", n: 2}, {id: "b", n: 2}];
    table.update(group, {sort: {id: "n"}});
    const asc = table.ids;
    table.update(group, {sort: {id: "n", descending: true}});
    const desc = table.ids;
    const moved = moveTableRow(group, {row: "c", parent: "g", before: null});
    const immutable = [group[0].children[0].id, moved[0].children[0].id, group[1] === moved[1],
      moveTableRow(group, {row: "c", parent: "g", before: "a"}) === group];
    table.update(group, {sort: null});
    changes.length = 0;
    window.inventory = {table, changes, host, moves, rows, group};
    return {start, jump, density, retained, unchanged, removed, asc, desc, immutable};
  }, src);
  assert.deepEqual(result, {start: 5, jump: ["row/9999", 10, 5, true],
    density: [44,true,1,4,"row/2",24,true,"row/20",907,497],
    retained: [true, "unfinished", 3, 6, "row/0"], unchanged: [true, 10001, true, true],
    removed: [[], true, false], asc: ["a", "b", "z", "g"], desc: ["z", "a", "b", "g"],
    immutable: ["c", "d", true, true]});
  const grid = page.getByRole("treegrid", {name: "Inventory"});
  await interruptDrags(page, grid);
  const divider = grid.getByRole("separator", {name: "Resize Item"});
  const box = await divider.boundingBox();
  await page.mouse.move(box.x + 4, box.y + 10);
  await page.mouse.down();
  await page.mouse.move(box.x + 110, box.y + 10);
  assert.equal(await divider.getAttribute("aria-valuenow"), "200");
  await page.keyboard.press("Escape");
  await page.mouse.up();
  assert.equal(await divider.getAttribute("aria-valuenow"), "160");
  // Hit the neighbour's minimum and reverse without lifting. The cell
  // changes width on every sample but the table itself hasn't moved.
  await page.mouse.move(box.x + 4, box.y + 10);
  await page.mouse.down();
  await page.mouse.move(box.x + 66, box.y + 10, {steps: 4});
  assert.equal(await divider.getAttribute("aria-valuenow"), "200");
  await page.mouse.move(box.x + 28, box.y + 10, {steps: 3});
  assert.equal(await divider.getAttribute("aria-valuenow"), "184");
  assert.deepEqual(await page.evaluate(() => window.inventory.changes), []);
  await page.mouse.up();
  assert.equal(await divider.getAttribute("aria-valuenow"), "184");
  const width = page.locator("#item-width");
  await divider.press("Enter");
  assert(await width.evaluate(el => el === document.activeElement));
  assert.equal(await width.inputValue(), "184");
  await width.fill("172.5");
  await width.press("Enter");
  assert.equal(await divider.getAttribute("aria-valuenow"), "172.5");
  assert(await divider.evaluate(el => el === document.activeElement));
  await divider.press("End");
  await divider.press("Home");
  assert.deepEqual(await page.evaluate(() => window.inventory.changes), [[184, 116], [172.5, 127.5], [200, 100], [80, 220]]);
  await grid.getByRole("row", {name: "Group"}).getByRole("gridcell").first().click();
  await grid.getByRole("row", {name: "z"}).getByRole("gridcell").first().click({modifiers: ["Control"]});
  assert.deepEqual(await page.evaluate(() => window.inventory.table.value.selection), ["g", "z"]);
  await page.keyboard.press("Alt+ArrowDown");
  // The scrollbar gutter is outside the drop area. Even a valid request
  // leaves the order intact when the host declines to publish a snapshot.
  const source = await grid.getByRole("row", {name: "z"}).boundingBox();
  await page.mouse.move(source.x + 50, source.y + 10);
  await page.mouse.down();
  await page.mouse.move(source.x + source.width - 5, source.y + 42);
  await page.mouse.up();
  assert.deepEqual(await page.evaluate(() => window.inventory.moves), []);
  await page.keyboard.press("Alt+ArrowDown");
  assert.deepEqual(await page.evaluate(() => [window.inventory.moves, window.inventory.table.ids]),
    [[{row: "z", parent: null, before: "b"}], ["g", "z", "a", "b"]]);
  assert.deepEqual(await page.evaluate(() => {
    const {table, host} = window.inventory;
    const rejected = !table.select("c",{extend:true}) && !table.select("removed",{toggle:true});
    const preserved = table.value.selection;
    const hidden = table.toggleColumn("label"), last = table.toggleColumn("n");
    const field = document.querySelector("#item-width");
    const disabled = field.disabled && !field.value;
    table.destroy();
    const clean = host.childElementCount === 0 && disabled && !field.disabled && !field.value;
    field.remove();
    host.remove();
    delete window.inventory;
    return [rejected, preserved, hidden, last, clean, table.select("g")];
  }), [true, ["z"], true, false, true, false]);
  return {rows: 10000, interruptedDrags: ["release", "edge", "thumb"], builtThroughJump: result.jump[1], rowHeights: [result.density[0],result.density[5]], editorSelection: result.retained.slice(2, 4)};
}

async function interruptDrags(page, grid) {
  await page.evaluate(() => {
    const {table, rows} = window.inventory;
    table.update(rows);
  });
  const body = grid.getByRole("rowgroup"), line = grid.locator(".gl-table-line");
  const {x, y, height} = await body.boundingBox();
  const drag = async end => {
    await page.mouse.move(x + 63, y + 18);
    await page.mouse.down();
    await page.mouse.move(x + 63, end);
    assert(await line.isVisible());
  };
  // Simulate an ancestor reflow between the last move and the release.
  // No resize notification can reach the table in this interval.
  await drag(y + 69);
  await page.evaluate(() => window.addEventListener("pointerup", () => {
    window.inventory.host.style.top = "8px";
  }, {capture:true, once:true}));
  await page.mouse.up();
  assert.deepEqual(await page.evaluate(() => window.inventory.moves), []);
  await page.evaluate(() => { window.inventory.host.style.top = "0"; });

  // A shrinking pane must stop edge scrolling even without another event.
  await drag(y + height - 3);
  await page.waitForFunction(() => document.querySelector(".gl-table-body").scrollTop > 30);
  await page.evaluate(() => { window.inventory.host.style.height = "140px"; });
  await line.waitFor({state:"hidden"});
  await page.mouse.up();
  assert.equal(await body.evaluate(el => el.scrollTop), 0);

  const thumb = await grid.locator(".gl-table-thumb").boundingBox();
  await page.mouse.move(thumb.x + 5, thumb.y + 5);
  await page.mouse.down();
  await page.mouse.move(thumb.x + 5, thumb.y + 30);
  assert(await body.evaluate(el => el.scrollTop > 100));
  await page.evaluate(() => { window.inventory.host.style.height = "153px"; });
  await page.mouse.up();
  assert.equal(await body.evaluate(el => el.scrollTop), 0);
  assert.deepEqual(await page.evaluate(() => {
    const {table, group, moves, changes} = window.inventory;
    table.update(group);
    changes.length = 0;
    return moves;
  }), []);
}
