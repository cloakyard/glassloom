import assert from "node:assert/strict";

// Exercise the shipped module in a time zone west of UTC, where formatting a
// UTC timestamp in local time would announce the previous day.
export async function checkCalendarConsumer(page, src) {
  await page.evaluate(async url => {
    const api = await import(url);
    const host = document.body.appendChild(document.createElement("div"));
    host.style.cssText = "position:fixed;inset:0 auto auto 0;background:white;z-index:100";
    const changes = [];
    const blocked = Array.from({length: 30}, (_, i) => "2024-04-" + String(i+1).padStart(2, "0"));
    const picker = api.mountDatePicker(host, {label: "Départ", locale: "fr-FR", firstWeekday: 1,
      labels: {next: "Mois suivant"}, value: "2024-01-31", excluded: [...blocked, "2024-05-31"],
      onChange: date => changes.push(date)});
    picker.reveal(picker.value);
    window.trip = {host, api, picker, changes};
  }, src);
  const focus = () => page.evaluate(() => document.activeElement.dataset.date);
  async function move(key, iso) {
    await page.keyboard.press(key);
    assert.equal(await focus(), iso, key + " to " + iso);
  }
  // A controlled refresh must preserve an actionable header button.
  // If the command disappears, return to the grid's current tab stop.
  const next = page.getByRole("button", {name: "Mois suivant"});
  await next.focus();
  await page.evaluate(() => trip.picker.update({value: trip.picker.value}));
  assert(await next.evaluate(button => button.matches(":focus")));
  await move("Enter", "2024-02-29");
  await next.focus();
  await page.evaluate(() => trip.picker.update({max: "2024-02-29"}));
  assert.equal(await focus(), "2024-02-29");
  await page.evaluate(() => trip.picker.update({max: "9999-12-31", size: "desktop", today: "2024-02-10"}));
  await page.locator(".gl-calendar-today").focus();
  await page.evaluate(() => trip.picker.update({size: "large", today: null}));
  assert.equal(await focus(), "2024-02-29");
  await move("PageUp", "2024-01-31");
  await move("PageDown", "2024-02-29");
  assert.equal(await page.locator(".gl-calendar-day:focus").getAttribute("aria-label"), "29 février 2024");
  assert(await page.getByRole("button", {name: "Mois suivant"}).isVisible());
  await move("PageDown", "2024-03-31");
  await move("PageDown", "2024-05-30");
  await move("PageUp", "2024-03-31");
  await move("Home", "2024-03-01");
  await move("Shift+PageDown", "2025-03-01");
  await move("Shift+PageUp", "2024-03-01");
  await move("End", "2024-03-31");
  assert.deepEqual(await page.evaluate(() => [trip.picker.value, trip.changes]), ["2024-01-31", []]);
  await move("Enter", "2024-03-31");
  await move("Space", "2024-03-31");
  assert.deepEqual(await page.evaluate(() => trip.changes), ["2024-03-31"]);
  const bounds = await page.evaluate(() => {
    const {picker} = trip;
    const rejected = ["1900-02-29", "0000-12-31", "2024-4-1", "2024-03-01Z"].every(value => {
      try { picker.update({value}); return false; }
      catch (e) { return e instanceof RangeError && picker.value === "2024-03-31"; }
    });
    const edges = ["0001-01-01", "9999-12-31"].map((value, i) => {
      picker.update({value});
      return [document.activeElement.dataset.date, picker.element.querySelector(i ? ".gl-calendar-forward" : ".gl-calendar-back").disabled];
    });
    picker.update({min: "2024-04-01", max: "2024-04-30"});
    return {edges, rejected, inert: !picker.element.querySelector("button:enabled")};
  });
  assert.deepEqual(bounds, {edges: [["0001-01-01", true], ["9999-12-31", true]], rejected: true, inert: true});
  await page.evaluate(() => {
    trip.picker.update({min: "2000-01-01", max: "2024-05-01", value: "2000-02-29",
      size: "desktop", today: "2024-03-09", dir: "rtl", excluded: ["2024-03-17"]});
  });
  assert.equal(await focus(), "2000-02-29");
  await page.getByRole("button", {name: "Go to today"}).click();
  await move("ArrowLeft", "2024-03-10");
  await move("ArrowDown", "2024-03-24");
  await move("ArrowUp", "2024-03-10");
  await move("ArrowRight", "2024-03-09");
  assert.equal(await page.evaluate(() => trip.picker.value), "2000-02-29");
  // An availability refresh between press and lift must not choose a
  // formerly excluded date or turn a page. A new click should work.
  await page.evaluate(() => trip.picker.update({min:"2024-03-01"}));
  const cursor = () => page.evaluate(() => trip.picker.cursor);
  for (const [selector, patch, expected] of [
    ['[data-date="2024-03-17"] .gl-calendar-marker', {excluded:[]}, "2024-03-17"],
    [".gl-calendar-back", {min:"2024-01-01"}, "2024-02-17"],
  ]) {
    const target = page.locator(selector);
    assert(await target.evaluate(node => node.closest("button").matches(":disabled")));
    const before = await cursor();
    const {x,y,width,height} = await target.boundingBox();
    await page.mouse.move(x+width/2,y+height/2);
    await page.mouse.down();
    await page.evaluate(change => trip.picker.update(change),patch);
    await page.mouse.up();
    assert.equal(await cursor(),before,selector);
    await target.click();
    assert.equal(await cursor(),expected,selector);
  }
  assert.deepEqual(await page.evaluate(() => trip.changes), ["2024-03-31","2024-03-17"]);
  await page.evaluate(() => {
    const {host, api, picker, changes} = trip;
    picker.destroy();
    changes.length = 0;
    const values = new Set(["2024-05-29", "2024-01-01"]);
    trip.multi = api.mountMultiDatePicker(host, {label: "Trip", anchor: "2024-02-29", value: values,
      onChange: dates => changes.push(dates)});
    values.clear();
    trip.multi.reveal("2024-02-29");
  });
  await move("Space", "2024-02-29");
  await move("PageDown", "2024-03-29");
  const selected = await page.evaluate(() => {
    const {multi, changes} = trip;
    const dates = multi.value;
    dates.length = 0;
    multi.update({value: changes[0]});
    const retained = multi.cursor;
    multi.update({}, {resetPage: true});
    return {retained, dates: multi.value, changes: changes.length};
  });
  assert.deepEqual(selected, {retained: "2024-03-29", dates: ["2024-01-01", "2024-02-29", "2024-05-29"], changes: 1});
  await move("Enter", "2024-02-29");
  assert.deepEqual(await page.evaluate(() => trip.changes[1]), ["2024-01-01", "2024-05-29"]);
  await page.evaluate(() => {
    const {host, api, multi} = trip;
    multi.destroy();
    const title = host.appendChild(document.createElement("button"));
    title.textContent = "Choose";
    trip.title = title;
    trip.titles = [];
    trip.menu = api.mountToolbarTitleMenu(title, {label: "Season", value: "a", onChange:id => trip.titles.push(id), items: [
      {id: "a", label: "Autumn"}, {id: "b", label: "Spring", disabled: true}, {id: "c", label: "Summer"}]});
    title.focus();
  });
  for (const key of ["ArrowDown", "s", "Enter", "Space"]) await page.keyboard.press(key);
  assert.equal(await page.locator(".gl-title-menu [aria-checked=true]:focus").textContent(), "Summer");
  // A command can be disabled after the menu opens. The host can also
  // replace the selection while the native dialog is restoring focus.
  assert.deepEqual(await page.evaluate(() => {
    const {title,menu,titles} = trip;
    const dialog = title.nextElementSibling, first = dialog.querySelector("button");
    first.setAttribute("aria-disabled","true");
    first.click();
    if (!dialog.open) throw Error("Unavailable title dismissed the menu");
    first.removeAttribute("aria-disabled");
    title.addEventListener("focus",() => menu.update("c"),{once:true});
    first.focus();
    first.click();
    return [titles,menu.value,title.textContent,document.activeElement === title];
  }),[["c"],"c","Summer",true]);
  for (const key of ["ArrowUp","Home","Space"]) await page.keyboard.press(key);
  assert.deepEqual(await page.evaluate(() => [trip.titles,trip.menu.value]),[["c","a"],"a"]);
  assert.deepEqual(await page.evaluate(() => {
    const {title,menu,titles,host} = trip;
    menu.open();
    const old = title.nextElementSibling.querySelector("button:last-child");
    title.addEventListener("focus",() => menu.destroy(),{once:true});
    old.focus();
    old.click();
    old.click();
    const state = [title.textContent,title.hasAttribute("aria-controls"),host.childElementCount,titles];
    trip.host.remove();
    delete window.trip;
    return state;
  }), ["Choose",false,1,["c","a"]]);
  return {minYear: 1, maxYear: 9999, retainedAcrossPages: selected.dates, skippedMonth: "2024-04"};
}
