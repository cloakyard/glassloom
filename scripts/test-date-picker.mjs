// Replay keyboard and pointer input against the packaged calendar.
import assert from "node:assert/strict";
import {mkdir, writeFile} from "node:fs/promises";
import {createRequire} from "node:module";
import {basename, join} from "node:path";
const require = createRequire(new URL("../site/package.json", import.meta.url));
const {chromium, webkit, firefox} = require("playwright");
const [directory, out] = process.argv.slice(2);
assert(directory && out, "Pass a versioned module directory and destination");
const bundle = await require("esbuild").build({
  entryPoints:[join(directory, "calendar.mjs")], bundle:true, format:"iife", globalName:"calendarAPI", write:false,
});

for (const engine of [chromium, webkit, firefox]) {
  const browser = await engine.launch();
  try {
    const folder = join(out, engine.name());
    await mkdir(folder, {recursive:true});
    const rows = [];
    for (const size of ["desktop", "large"]) {
      const page = await browser.newPage({deviceScaleFactor:2, viewport:{width:308,height:328}, colorScheme:"light"});
      page.setDefaultTimeout(3000);
      await page.setContent('<!doctype html><style>body{margin:0;display:grid;place-items:center;height:100vh}</style><main></main>');
      await page.addStyleTag({path:join(directory, "layout.css")});
      await page.addScriptTag({content:bundle.outputFiles[0].text});
      await page.evaluate(size => {
        window.changes = [];
        window.picker = calendarAPI.mountDatePicker(document.querySelector("main"), {size, label:"Arrival",
          value:"2024-01-31", min:"2024-01-24", max:"2024-03-15", onChange:iso => changes.push(iso)});
        picker.reveal(picker.value);
      }, size);
      async function record(name, date) {
        const row = await page.evaluate(() => {
          const selected = picker.element.querySelectorAll('[aria-pressed="true"]');
          const enabled = [...picker.element.querySelectorAll(".gl-calendar-day:enabled")];
          return {binding:picker.value, focus:document.activeElement.dataset.date,
            selected:[...selected].map(el => el.dataset.date), first:enabled[0].dataset.date,
            last:enabled.at(-1).dataset.date, changes:[...changes]};
        });
        const label = new Intl.DateTimeFormat("en-US",{dateStyle:"long",timeZone:"UTC"}).format(new Date(date));
        assert.equal(await page.getByRole("button",{name:label,exact:true,pressed:true}).count(),1);
        assert.deepEqual([row.binding,row.focus,...row.selected],[date,date,date]);
        if (size === "desktop") await page.screenshot({path:join(folder,name+".png")});
        rows.push({name,size,...row});
      }
      await record("winter","2024-01-31");
      await page.keyboard.press("PageDown");
      assert.deepEqual(await page.evaluate(() => [picker.value,picker.cursor,...changes]),["2024-01-31","2024-02-29"]);
      await page.keyboard.press("Enter");
      await record("leap","2024-02-29");
      await page.keyboard.press("ArrowRight");
      await page.keyboard.press("Space");
      await record("first","2024-03-01");
      await page.locator('[data-date="2024-03-15"]').click();
      await page.keyboard.press("ArrowRight");
      await record("commit","2024-03-15");
      await page.evaluate(() => picker.update({min:"2024-02-05",max:"2024-02-24",value:"2024-02-05"}));
      await page.keyboard.press("ArrowLeft");
      await record("narrow","2024-02-05");
      await page.close();
    }
    await writeFile(join(folder,"report.json"), JSON.stringify({engine:engine.name(),version:browser.version(),
      module:basename(directory),rows},null,2)+"\n");
    console.log(engine.name(),browser.version(),rows.length);
  } finally { await browser.close(); }
}
