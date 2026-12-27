import assert from "node:assert/strict";

// A scroll should not write values from the backing model over a live
// editor. A host update, even with the same objects, must still repatch it.
async function checkTableScroll(page, src) {
  const result = await page.evaluate(async src => {
    const {mountTable} = await import(src);
    const host = document.body.appendChild(document.createElement("div"));
    host.style.cssText = "position:fixed;inset:0 auto auto 0;width:380px;height:153px";
    const items = Array.from({length:32},(_,i)=>({id:"r"+i,label:"Row "+i}));
    const patches = [];
    const table = mountTable(host,{label:"Draft test",items,density:"compact",selection:["r2"],
      columns:[{id:"label"},{id:"edit",create:()=>document.createElement("input"),
        patch(el,item) { patches.push(item.id); el.value = item.label; }}]});
    const grid = host.firstElementChild, body = grid.querySelector('[role="rowgroup"]');
    const current = () => document.getElementById(grid.getAttribute("aria-activedescendant"));
    const row = current(), input = row.querySelector("input");
    const scroll = top => {
      body.scrollTop = top;
      body.dispatchEvent(new Event("scroll"));
    };
    const observer = new MutationObserver(()=>{});
    try {
      input.focus({preventScroll:true});
      input.value = "in progress";
      input.setSelectionRange(3,7);
      observer.observe(row,{attributes:true,subtree:true,childList:true});
      patches.length = 0;
      scroll(29);
      const draft = [document.activeElement===input,input.value,input.selectionStart,input.selectionEnd,
        row===current(),observer.takeRecords().length,[...patches]];
      items[2].label = "Updated";
      table.update(items);
      const changed = [row===current(),input.value,row.getAttribute("aria-label"),row.getAttribute("aria-rowindex")];
      scroll(245);
      const away = [document.activeElement===grid,current(),table.value.selection];
      scroll(0);
      const reentered = [current()!==row,current().dataset.key,current().getAttribute("aria-selected"),
        current().querySelector("input").value];
      return {draft,changed,away,reentered};
    } finally {
      observer.disconnect();
      table.destroy();
      host.remove();
    }
  },src);
  assert.deepEqual(result,{draft:[true,"in progress",3,7,true,0,["r5","r6"]],
    changed:[true,"Updated","Updated","4"],away:[true,null,["r2"]],reentered:[true,"r2","true","Updated"]});
}

// Exercise the installed ESM directory without importing any showcase code.
export async function checkTableConsumer(page, src) {
  await checkTableScroll(page,src);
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
    const moveForm = document.body.appendChild(document.createElement("form"));
    moveForm.innerHTML = '<label>Move to <input type="number" name="position" min="4" value="8"></label><button type="submit">Move</button>';
    const table = mountTable(host, {label: "Inventory", multiple: true, items: rows, moveForm,
      columns: [{id: "label", label: "Item", sizeInput, width: 160, min: 80, max: 225},
        {id: "n", label: "Count", width: 140, min: 100, max: 220, create() {
          built++;
          return document.createElement("input");
        }, patch(el, item) { el.setAttribute("aria-label", item.label); }}],
      onChange: state => {
        changes.push(state.columns.map(c => c.width));
        window.inventory?.onSelection?.();
      },
      onMove: request => {
        moves.push(request);
        if (request.row === "row/0") table.update(moveTableRow(rows, request));
      }});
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
    window.inventory = {table, changes, host, moves, rows, group, moveForm};
    return {start, jump, density, retained, unchanged, removed, asc, desc, immutable};
  }, src);
  assert.deepEqual(result, {start: 5, jump: ["row/9999", 10, 5, true],
    density: [44,true,1,4,"row/2",24,true,"row/20",907,497],
    retained: [true, "unfinished", 3, 6, "row/0"], unchanged: [true, 10001, true, true],
    removed: [[], true, false], asc: ["a", "b", "z", "g"], desc: ["z", "a", "b", "g"],
    immutable: ["c", "d", true, true]});
  const grid = page.getByRole("treegrid", {name: "Inventory"});
  await interruptDrags(page, grid);
  const positions = await checkPositions(page, grid);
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
    const {table, host, moveForm} = window.inventory;
    const rejected = !table.select("c",{extend:true}) && !table.select("removed",{toggle:true});
    const preserved = table.value.selection;
    const hidden = table.toggleColumn("label"), last = table.toggleColumn("n");
    const field = document.querySelector("#item-width");
    const disabled = field.disabled && !field.value;
    table.destroy();
    const input = moveForm.elements.position;
    const clean = host.childElementCount === 0 && disabled && !field.disabled && !field.value &&
      input.value === "8" && input.min === "4" && !input.max && !input.disabled && !input.required &&
      !table.moveTo("z", 1);
    moveForm.remove();
    field.remove();
    host.remove();
    delete window.inventory;
    return [rejected, preserved, hidden, last, clean, table.select("g")];
  }), [true, ["z"], true, false, true, false]);
  const group = await checkGroupMoves(page, src);
  return {rows: 10000, positions, group, columns: await checkColumnMoves(page, src),
    interruptedDrags: ["release", "edge", "thumb", "appMove", "headerShift", "headerFocus",
      "redirectFocus", "selectionFocus", "selectionUpdate", "freeze", "focusFreeze",
      "focusCaptureLoss", "focusRelease", "focusShift", "panelLock", "inert", "lockedStart", "reopen", "releaseLock"],
    builtThroughJump: result.jump[1], rowHeights: [result.density[0],result.density[5]],
    editorSelection: result.retained.slice(2, 4)};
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
  const row = grid.locator('.gl-table-row[data-key="row/1"]');
  const start = await row.boundingBox();
  const request = {row:"row/1",parent:null,before:"row/0"};
  // Focus can go back to the editor before selection or inside onChange.
  // Replacing the snapshot can also leave the same row under the pointer.
  for (const action of ["redirectFocus","selectionFocus","selectionUpdate","freeze","panelLock","focusFreeze"]) {
    await grid.evaluate((grid,action) => {
      const {table,rows} = window.inventory;
      table.select("row/0");
      const field = grid.querySelector('.gl-table-row[data-key="row/0"] input');
      const edit = () => { field.focus({preventScroll:true}); field.setSelectionRange(1,4); };
      field.value = "draft";
      edit();
      if (action === "redirectFocus") grid.addEventListener("focus", edit, {once:true});
      if (action === "focusFreeze") grid.addEventListener("focus", () => {
        document.dispatchEvent(new Event("freeze"));
        document.dispatchEvent(new Event("resume"));
      }, {once:true});
      if (action === "selectionFocus") window.inventory.onSelection = edit;
      if (action === "selectionUpdate") window.inventory.onSelection = () => table.update(rows);
    },action);
    await page.mouse.move(x + 63, start.y + 10);
    await page.mouse.down();
    await page.mouse.move(x + 63, y + 10);
    if (action === "panelLock") {
      assert(await line.isVisible());
      await grid.evaluate(() => {
        const {host} = window.inventory;
        host.setAttribute("aria-disabled","true");
        host.removeAttribute("aria-disabled");
      });
    }
    if (action === "freeze") {
      assert(await line.isVisible());
      await page.evaluate(() => {
        document.dispatchEvent(new Event("freeze"));
        document.dispatchEvent(new Event("resume"));
      });
    }
    assert(await line.isHidden(),action);
    await page.mouse.up();
    const selected = ["redirectFocus","focusFreeze"].includes(action) ? "row/0" : "row/1";
    assert.deepEqual(await grid.evaluate(grid => {
      const {table,moves} = window.inventory;
      delete window.inventory.onSelection;
      const active = document.getElementById(grid.getAttribute("aria-activedescendant"));
      const field = document.activeElement;
      return [moves,table.value.selection,active.dataset.key,active.getAttribute("aria-selected"),
        field === grid ? null : [field.value,field.selectionStart,field.selectionEnd]];
    }),[[],[selected],selected,"true",action.endsWith("Focus") ? ["draft",1,4] : null],action);
  }
  // A valid app command owns the move even if it delays publishing
  // the next snapshot. A late release cannot send a second request.
  for (const override of [true,false]) {
    await page.mouse.move(x + 63, start.y + 10);
    await page.mouse.down();
    await page.mouse.move(x + 63, override ? y + 74 : y + 10);
    assert(await line.isVisible());
    if (override) {
      assert(await page.evaluate(() => window.inventory.table.moveSelectionTo(1)));
      assert(await line.isHidden());
    }
    await page.mouse.up();
    assert.deepEqual(await page.evaluate(() => window.inventory.moves.splice(0)), [request]);
    assert.equal(await grid.getAttribute("aria-activedescendant"), await row.getAttribute("id"));
    assert.equal(await row.getAttribute("aria-selected"), "true");
    assert(await grid.evaluate(el => el === document.activeElement));
  }
  // Start unfocused so removing the host cannot cancel via blur.
  // Restore the same node and key before the observer's microtask.
  await grid.blur();
  assert.deepEqual(await grid.evaluate(grid => {
    const {host, table} = window.inventory;
    const row = host.querySelector('.gl-table-row[data-key="row/0"]');
    const {left,top} = row.getBoundingClientRect();
    const point = type => row.dispatchEvent(new PointerEvent(type, {bubbles:true, isPrimary:true,
      pointerId:13, pointerType:"touch", clientX:left+64, clientY:top+10}));
    const cursors = [];
    for (const action of ["remount","pagehide","freeze","capture-loss","redirect","focusFreeze","tap"]) {
      point("pointerdown");
      if (action === "capture-loss") document.body.dispatchEvent(new PointerEvent("lostpointercapture",
        {bubbles:true, pointerId:13, pointerType:"touch"}));
      if (action === "remount") { host.remove(); document.body.append(host); }
      if (action === "freeze") {
        document.dispatchEvent(new Event("freeze"));
        document.dispatchEvent(new Event("resume"));
      }
      if (action === "pagehide") {
        for (const name of ["pagehide","pageshow"]) {
          window.dispatchEvent(new PageTransitionEvent(name,{persisted:true}));
        }
      }
      if (action === "redirect") grid.addEventListener("focus", () => {
        row.querySelector("input").focus({preventScroll:true});
      }, {once:true});
      if (action === "focusFreeze") grid.addEventListener("focus", () => {
        document.dispatchEvent(new Event("freeze"));
        document.dispatchEvent(new Event("resume"));
      }, {once:true});
      point("pointerup");
      cursors.push(table.value.cursor);
    }
    return cursors;
  }), ["row/1","row/1","row/1","row/1","row/1","row/1","row/0"]);

  // The grip takes focus on press, unlike an ordinary touch tap. Follow
  // each redirected press with a real drop target on the same rows.
  assert.deepEqual(await grid.evaluate(grid => {
    const {table,moves} = window.inventory;
    table.setDensity("comfortable");
    const field = grid.querySelector('.gl-table-row[data-key="row/0"] input');
    const grip = grid.querySelector('.gl-table-row[data-key="row/1"] .gl-table-move');
    const {left,top,width,height} = grip.getBoundingClientRect();
    const result = [];
    for (const pointerType of ["pen","touch"]) {
      for (const interrupt of ["redirect","capture-loss","release","shift","inert","drop"]) {
        field.focus({preventScroll:true});
        if (interrupt === "redirect") grid.addEventListener("focus", () => field.focus({preventScroll:true}), {once:true});
        if (interrupt === "capture-loss") grid.addEventListener("focus", () => {
          document.body.dispatchEvent(new PointerEvent("lostpointercapture", {pointerId:17, pointerType, bubbles:true}));
        }, {once:true});
        const point = (type,y) => grip.dispatchEvent(new PointerEvent(type, {bubbles:true, cancelable:true,
          pointerType, pointerId:17, isPrimary:true, clientX:left+width/3, clientY:y}));
        if (interrupt === "release") grid.addEventListener("focus", () => point("pointerup",top), {once:true});
        if (interrupt === "shift") grid.addEventListener("focus", () => {
          window.inventory.host.style.top = "6px";
        }, {once:true});
        point("pointerdown",top+height/2);
        point("pointermove",top-height+10);
        if (interrupt === "inert") {
          window.inventory.host.inert = true;
          window.inventory.host.inert = false;
        }
        point("pointerup",top-height+10);
        window.inventory.host.style.top = "0";
        result.push([pointerType,interrupt,document.activeElement === field,moves.splice(0)]);
      }
    }
    table.setDensity("compact");
    return result;
  }), ["pen","touch"].flatMap(type => [
    [type,"redirect",true,[]], [type,"capture-loss",false,[]], [type,"release",false,[]],
    [type,"shift",false,[]], [type,"inert",false,[]], [type,"drop",false,[request]]
  ]));

  // A disabled panel can reopen before release. A host can also lock and
  // unlock inside pointerup, after window capture and before grid bubble.
  // Neither case may move a row, and a new edit must still work.
  assert.deepEqual(await grid.evaluate(grid => {
    const {host,table,moves,moveForm} = window.inventory;
    table.setDensity("comfortable");
    table.select("row/1");
    grid.focus();
    const row = grid.querySelector('.gl-table-row[data-key="row/1"]');
    const grip = row.querySelector(".gl-table-move");
    const {left,top,width,height} = grip.getBoundingClientRect();
    const marker = grid.querySelector(".gl-table-line");
    const result = [];
    const lock = () => host.setAttribute("aria-disabled","true");
    const unlock = () => host.removeAttribute("aria-disabled");
    const record = (type,action,preview=false) => result.push([type,action,moves.splice(0),preview,marker.hidden,
      document.activeElement===grid,grid.getAttribute("aria-activedescendant")===row.id,
      row.getAttribute("aria-selected"),table.value.selection]);
    for (const pointerType of ["mouse","pen","touch"]) {
      const point = (type,y) => grip.dispatchEvent(new PointerEvent(type, {bubbles:true, cancelable:true,
        pointerType, pointerId:19, isPrimary:true, buttons:type==="pointerup"?0:1, clientX:left+width/3, clientY:y}));
      for (const action of ["locked","reopen","late-lock","retry"]) {
        if (action==="locked" || action==="reopen") lock();
        point("pointerdown",top+height/2);
        if (action==="reopen") unlock();
        point("pointermove",top-height+10);
        const preview = !marker.hidden;
        if (action==="late-lock") grip.addEventListener("pointerup",()=>{lock();unlock();},{once:true});
        point("pointerup",top-height+10);
        unlock();
        record(pointerType,action,preview);
      }
    }
    for (const type of ["keyboard","form"]) for (const action of ["locked","retry"]) {
      if (action==="locked") lock();
      if (type==="form") {
        moveForm.elements.position.value = "1";
        moveForm.requestSubmit();
      } else grid.dispatchEvent(new KeyboardEvent("keydown",{key:"ArrowUp",altKey:true,bubbles:true,cancelable:true}));
      unlock();
      record(type,action);
    }
    table.setDensity("compact");
    return result;
  }), ["mouse","pen","touch","keyboard","form"].flatMap(type =>
    (type==="keyboard" || type==="form" ? ["locked","retry"] : ["locked","reopen","late-lock","retry"]).map(action =>
      [type,action,action==="retry" ? [request] : [],
        ["mouse","pen","touch"].includes(type) && ["late-lock","retry"].includes(action),
        true,true,true,"true",["row/1"]])));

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
  await grid.evaluate(grid => {
    const field = grid.querySelector(".gl-table-row input");
    field.focus({preventScroll:true});
    grid.addEventListener("focus", () => field.focus({preventScroll:true}), {once:true});
  });
  await page.mouse.move(thumb.x + 5, thumb.y + 5);
  await page.mouse.down();
  await page.mouse.move(thumb.x + 5, thumb.y + 30);
  await page.mouse.up();
  assert.equal(await body.evaluate(el => el.scrollTop), 0);
  assert(await grid.evaluate(el => el.querySelector(".gl-table-row input") === document.activeElement));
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

async function checkPositions(page, grid) {
  const field = page.getByRole("spinbutton", {name: "Move to"});
  const requests = () => page.evaluate(() => window.inventory.moves);
  assert(await field.isDisabled());
  await page.evaluate(() => window.inventory.table.select("z"));
  await grid.press("Enter");
  assert(await field.evaluate(el => el === document.activeElement));
  assert.equal(await field.inputValue(), "2");
  await field.fill("3");
  await field.press("Escape");
  assert.equal(await field.inputValue(), "2");
  await field.fill("3");
  await field.press("Tab");
  const onSubmit = () => field.evaluate(el => el.form.querySelector('button[type="submit"]') ===
    el.ownerDocument.activeElement);
  // macOS WebKit can skip native buttons with plain Tab. Option-Tab
  // includes them in that mode. Exercise keyboard navigation in both.
  if (process.platform === "darwin" && page.context().browser()?.browserType().name() === "webkit" &&
      !await onSubmit()) await field.press("Alt+Tab");
  assert(await onSubmit(), "Keyboard traversal must reach the Move button");
  assert.deepEqual(await requests(), []);
  await page.keyboard.press("Enter");
  // The host declined a valid request, so the field must revert too.
  assert.deepEqual(await requests(), [{row: "z", parent: null, before: "b"}]);
  assert.equal(await field.inputValue(), "2");
  await field.fill("4");
  assert.deepEqual(await page.evaluate(() => {
    const {table, group, moves} = window.inventory;
    moves.length = 0;
    const invalid = [0, 2, 3.5, "4", 5, NaN].some(n => table.moveTo("z", n));
    const hidden = table.moveTo("c", 2);
    table.select("a", {toggle:true});
    const multiple = document.querySelector('[name="position"]').disabled;
    table.select("g");
    table.update(group, {sort: {id: "n"}});
    return [invalid, hidden, multiple, table.moveTo("g", 2)];
  }), [false, false, true, false]);
  assert(await field.isDisabled());
  assert.equal(await field.inputValue(), "");
  assert.deepEqual(await requests(), []);
  await page.evaluate(() => {
    const {table, rows} = window.inventory;
    table.update(rows, {sort:null});
    table.select("row/0");
  });
  await grid.press("Enter");
  await field.fill("10000");
  await field.press("Enter");
  assert.deepEqual(await requests(), [{row:"row/0", parent:null, before:null}]);
  const position = await grid.evaluate(el => {
    const row = document.getElementById(el.getAttribute("aria-activedescendant"));
    return [row?.dataset.key, row?.getAttribute("aria-posinset"), row?.getAttribute("aria-selected"),
      el === document.activeElement];
  });
  assert.deepEqual(position, ["row/0", "10000", "true", true]);
  assert.equal(await field.inputValue(), "10000");
  await page.evaluate(() => {
    const {table, group, moves, changes} = window.inventory;
    table.update(group);
    moves.length = changes.length = 0;
  });
  return {accepted: Number(position[1]), declined: 2};
}

async function checkGroupMoves(page, src) {
  const invalid = await page.evaluate(async src => {
    const {mountTable, moveTableRows} = await import(src);
    const host = document.body.appendChild(document.createElement("div"));
    host.style.cssText = "position:fixed;inset:0 auto auto 0;width:337px;height:300px;background:white;z-index:10";
    const row = id => ({id});
    const children = ["a","b","c","d"].map(row);
    let items = [{id:"g",children}, row("z"), row("x"), row("y")];
    const requests = [];
    const table = mountTable(host, {label:"Groups", multiple:true, expanded:["g"], items,
      columns:[{id:"id"}], onMoveRows(request) {
        requests.push(request);
        items = moveTableRows(items,request);
        table.update(items);
      }});
    const rejected = [["a","a"],["a","x"],["a","missing"]].every(rows =>
      moveTableRows(items,{rows,parent:"g"}) === items);
    table.select("a");
    table.select("z",{toggle:true});
    const mixed = !table.selectionPosition() && !table.moveSelectionTo(2);
    table.select("d");
    table.select("b",{toggle:true});
    const scattered = table.selectionPosition();
    table.moveSelectionTo(2);
    window.groups = {table, host, requests};
    return [rejected, mixed, scattered, table.ids, requests.slice()];
  }, src);
  assert.deepEqual(invalid, [true, true, {current:null,count:3,parent:"g"},
    ["g","a","b","d","c","z","x","y"], [{rows:["b","d"],parent:"g",before:"c"}]]);
  const grid = page.getByRole("treegrid",{name:"Groups"});
  const at = async id => {
    const box = await grid.locator('.gl-table-row[data-key="' + id + '"]').boundingBox();
    return [box.x + 110, box.y + 15];
  };
  await page.mouse.click(...await at("z"));
  await grid.locator('[data-key="g"].gl-table-row').click({modifiers:["Control"],position:{x:100,y:10}});
  const start = await at("g"), end = await at("x");
  for (const cancel of [true,false]) {
    await page.mouse.move(...start);
    await page.mouse.down();
    await page.mouse.move(...end);
    assert(await grid.locator(".gl-table-line").isVisible());
    if (cancel) await page.keyboard.press("Escape");
    await page.mouse.up();
    assert.deepEqual(await page.evaluate(() => window.groups.table.value.selection), ["z","g"]);
    assert.equal(await page.evaluate(() => window.groups.requests.length), cancel ? 1 : 2);
  }
  const moved = await page.evaluate(() => {
    const {table,host,requests} = window.groups;
    const result = [requests.at(-1), table.ids, table.value.cursor, table.selectionPosition()];
    table.destroy();
    host.remove();
    delete window.groups;
    return result;
  });
  assert.deepEqual(moved, [{rows:["g","z"],parent:null,before:"y"},
    ["x","g","a","b","d","c","z","y"], "g", {current:2,count:3,parent:null}]);
  return {nested: invalid[4][0], expanded: moved[0]};
}

// This fixture deliberately gives the first column an editable value.
// A layout change must keep its DOM node, selection range and unsubmitted text.
async function checkColumnMoves(page, src) {
  const retained = await page.evaluate(async src => {
    const {mountTable} = await import(src);
    const host = document.body.appendChild(document.createElement("div"));
    host.id = "column-test";
    host.style.cssText = "position:fixed;inset:0 auto auto 0;width:337px;height:156px;background:white;z-index:10";
    const items = [{id:"a", name:"Aspen", count:8, code:"x", children:[{id:"child",name:"Spruce"}]},
      {id:"b", name:"Beech", count:3, code:"y"}];
    const changes = [];
    const table = mountTable(host, {label:"Inventory", reorderableColumns:true, items, selection:["a"],
      columnOrder:["name","hidden","removed","name"], sort:{id:"name"},
      columns:[{id:"name", width:120, create:() => document.createElement("input")},
        {id:"hidden", hidden:true, width:80}, {id:"count", width:80}, {id:"code", width:100, sortable:false}],
      onChange:state => changes.push(state.columnOrder)});
    const editor = host.querySelector("input");
    editor.value = "unfinished";
    editor.focus();
    editor.setSelectionRange(3, 6);
    const invalid = [table.moveColumn("hidden",2), table.moveColumn("name",4), table.moveColumn("name",1)];
    const before = changes.length;
    table.moveColumn("name",3);
    const result = [invalid, before, editor === document.activeElement, editor.selectionStart, editor.selectionEnd,
      editor.value, table.value.columnOrder, table.value.columns.map(c => c.width), table.value.cursor,
      editor.parentElement.contains(host.querySelector(".gl-table-disclosure"))];
    table.restoreColumnOrder([]);
    changes.length = 0;
    window.columnTest = {host,table,changes,items};
    return result;
  }, src);
  assert.deepEqual(retained, [[false,false,false],0,true,3,6,"unfinished",
    ["count","hidden","code","name"],[80,100,120],"a",true]);
  const grid = page.locator("#column-test .gl-table-grid");
  const heading = id => grid.locator('.gl-table-heading[data-key="'+id+'"] .gl-table-title');
  const state = () => page.evaluate(() => {
    const {table,changes,host} = window.columnTest;
    return [[...host.querySelectorAll(".gl-table-heading")].map(c => c.dataset.key).join(","),
      document.activeElement.closest(".gl-table-heading")?.dataset.key ?? null,
      table.value.sort.id, table.value.cursor, changes.length];
  });
  const press = key => page.keyboard.press(key);
  await grid.focus();
  await press("F6");
  await press("Alt+ArrowRight");
  assert.deepEqual(await state(), ["count,name,code","name","name","a",1]);
  await press("ArrowLeft");
  await press("Enter");
  await press("Alt+End");
  assert.deepEqual(await state(), ["name,code,count","count","count","a",3]);
  await press("Escape");
  assert(await grid.evaluate(el => el === document.activeElement));
  await grid.evaluate(el => el.dir = "rtl");
  await grid.focus();
  await press("F6");
  await press("Alt+ArrowRight");
  assert.deepEqual(await state(), ["name,count,code","count","count","a",4]);
  const at = async id => {
    const {x,y,width,height} = await heading(id).boundingBox();
    return [x+width/2, y+height/2];
  };
  const start = await at("name"), [x,y] = await at("code");
  for (const cancel of [true,false]) {
    await page.mouse.move(...start);
    await page.mouse.down();
    await page.mouse.move(x-24,y,{steps:4});
    assert.equal(await grid.locator("[data-drop=end]").count(), 1);
    assert.equal((await state())[4],4);
    if (cancel) await press("Escape");
    await page.mouse.up();
    assert.equal(await grid.locator("[data-drop]").count(), 0);
  }
  const after = await state();
  assert.equal(after[0],"count,code,name");
  assert.deepEqual(after.slice(2), ["count","a",5]);
  const [from] = await at("name"), [first] = await at("count");
  const touch = async (type, id = 1, pointerType = "touch") => heading("name").dispatchEvent(type, {
    pointerType,pointerId:id,isPrimary:id === 1,bubbles:true,cancelable:true,
    clientX:type === "pointerdown" ? from : first+18,clientY:y,button:0,buttons:1});
  // Keyboard focus and geometry can change without a window resize.
  // A stale release must neither move the column nor sort the table.
  for (const interrupt of ["shift","focus","key","limit","rtl"]) {
    await heading("name").focus();
    await touch("pointerdown",1,"pen");
    await touch("pointermove",1,"pen");
    assert.equal(await grid.locator("[data-drop]").count(),1);
    if (interrupt === "focus") await grid.focus();
    if (interrupt === "key") await press("ArrowRight");
    if (interrupt === "limit") await press("Alt+End");
    if (interrupt === "shift") await grid.evaluate(el => el.parentElement.style.left = "9px");
    if (interrupt === "rtl") await grid.evaluate(el => el.dir = "ltr");
    await touch("pointerup",1,"pen");
    const active = interrupt === "focus" ? null : interrupt === "key" ? "code" : "name";
    assert.deepEqual(await state(), ["count,code,name",active,"count","a",5], interrupt);
    assert.equal(await grid.locator("[data-moving],[data-drop]").count(),0);
    await grid.evaluate(el => { el.parentElement.style.left = "0"; el.dir = "rtl"; });
  }
  for (const interrupt of ["second","cancel","host","drop"]) {
    await touch("pointerdown");
    await touch("pointermove");
    assert.equal(await grid.locator('[data-key="count"][data-drop=start]').count(), 1);
    if (interrupt === "second") await touch("pointerdown",2);
    if (interrupt === "cancel") await touch("pointercancel");
    if (interrupt === "host") await page.evaluate(() => window.columnTest.table.update(window.columnTest.items));
    await touch("pointerup");
    assert.equal(await grid.locator("[data-drop]").count(), 0);
    assert.equal((await state())[4], interrupt === "drop" ? 6 : 5);
  }
  const result = await page.evaluate(() => {
    const {host,table,changes} = window.columnTest;
    table.toggleColumn("hidden");
    const answer = [table.value.columnOrder, table.value.columns.map(c => c.id), table.value.selection, changes.length];
    table.destroy();
    host.remove();
    delete window.columnTest;
    return answer;
  });
  assert.deepEqual(result, [["name","hidden","count","code"],["name","hidden","count","code"],["a"],7]);
  return {restored:result[0], cursor:result[2][0], draftRange:retained.slice(3,5), changes:result[3]};
}
