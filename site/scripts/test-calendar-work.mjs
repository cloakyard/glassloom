// Count work on a held arrow and a selection inside a mounted month.
// Use --baseline after a previous module directory to record the old behavior.
import assert from "node:assert/strict";
import {join,resolve} from "node:path";
import {fileURLToPath} from "node:url";
import {build} from "esbuild";
import {chromium,firefox,webkit} from "playwright";

const root = resolve(process.argv[2] || fileURLToPath(new URL("../../ports/web/",import.meta.url)));
const baseline = process.argv[3] === "--baseline";
const bundle = await build({entryPoints:[join(root,"calendar.mjs")],bundle:true,format:"iife",
  globalName:"calendar",write:false});

function replay(multiple) {
  const main = document.querySelector("main"), day = i => "2024-03-"+String(i).padStart(2,"0");
  const changes = [];
  const mount = multiple ? calendar.mountMultiDatePicker : calendar.mountDatePicker;
  const picker = mount(main,{label:"Trip",value:multiple?[day(1)]:day(1),anchor:day(1),today:day(1),
    locale:multiple?"ar-EG":"fr-FR",dir:multiple?"rtl":"ltr",size:multiple?"desktop":"large",
    onChange:value => changes.push(value)});
  const el = picker.element;
  const key = key => document.activeElement.dispatchEvent(new KeyboardEvent("keydown",
    {bubbles:true,cancelable:true,key,repeat:true}));
  const next = multiple?"ArrowLeft":"ArrowRight", back = multiple?"ArrowRight":"ArrowLeft";
  const check = () => {
    const focus = document.activeElement;
    if (focus.dataset.date !== picker.cursor || focus.tabIndex !== 0 ||
        el.querySelectorAll(".gl-calendar-day[tabindex='0']").length !== 1) throw Error("tab stop");
    const pressed = [...el.querySelectorAll(".gl-calendar-day[aria-pressed=true]")].map(b=>b.dataset.date);
    const selected = multiple ? picker.value : [picker.value];
    if (pressed.join() !== selected.filter(date=>date.startsWith(picker.cursor.slice(0,7))).join()) throw Error("pressed dates");
  };
  const run = () => {
    for (const arrow of [next,back]) for (let n=0;n<30;n++) key(arrow);
  };
  picker.reveal(day(1));
  const observer = new MutationObserver(()=>{});
  observer.observe(el,{subtree:true,attributes:true,childList:true});
  function work() {
    const records = observer.takeRecords();
    return {mutations:records.length,children:records.filter(r=>r.type==="childList").length,
      tabs:records.filter(r=>r.attributeName==="tabindex").length,
      pressed:records.filter(r=>r.attributeName==="aria-pressed").length};
  }
  for (const arrow of [next,back]) {
    for (let n=0;n<30;n++) {
      key(arrow);
      if (picker.cursor !== day(arrow===next?n+2:30-n)) throw Error("arrow");
      check();
    }
  }
  const navigation = work();
  if (changes.length) throw Error("navigation committed a date");
  for (let i=0;i<30;i++) {
    document.activeElement.click();
    check();
  }
  const selection = work();
  observer.disconnect();
  if (changes.length !== (multiple?30:0)) throw Error("repeated callback");
  // Time focus movement without observers, selection or assertions.
  run();
  const samples = [];
  for (let i=0;i<7;i++) {
    const start = performance.now();
    run();
    samples.push(performance.now()-start);
  }
  const medianMs = Number(samples.sort((a,b)=>a-b)[3].toFixed(2));
  check();
  // Commit a different date and remove the old selection even if the
  // keyboard cursor has moved away from it before the click.
  key(next);
  el.querySelector('[data-date="2024-03-31"]').click();
  check();
  if (changes.at(-1).toString() !== (multiple?[day(1),day(31)]:day(31)).toString()) throw Error("wrong callback");
  const page = (direction,expected) => {
    el.querySelector(".gl-calendar-"+direction).click();
    if (picker.cursor !== expected) throw Error("paging to "+expected);
    check();
  };
  page("back","2024-02-29");
  page("forward",day(31));
  page("back","2024-02-29");
  // Choosing the already focused cell resets the preferred day to 29.
  document.activeElement.click();
  check();
  page("forward",day(29));
  picker.update({excluded:[day(30)]});
  key(next);
  if (picker.cursor !== day(31)) throw Error("excluded day");
  check();
  picker.destroy();
  return {multiple,navigation,selection,medianMs};
}

const report = [];
for (const engine of [chromium,firefox,webkit]) {
  const browser = await engine.launch();
  try {
    const page = await browser.newPage();
    await page.setContent('<!doctype html><main></main>');
    await page.addStyleTag({path:join(root,"layout.css")});
    await page.addScriptTag({content:bundle.outputFiles[0].text});
    for (const multiple of [false,true]) {
      const result = await page.evaluate(replay,multiple);
      report.push({engine:engine.name(),version:browser.version(),...result});
      if (baseline) continue;
      assert.equal(result.navigation.children,0);
      assert.equal(result.navigation.tabs,120);
      assert.equal(result.navigation.pressed,0);
      assert(result.navigation.mutations<=240);
      const pressed = multiple?30:0;
      assert.deepEqual(result.selection,{mutations:pressed,children:0,tabs:0,pressed});
    }
  } finally { await browser.close(); }
}
console.log(JSON.stringify(report,null,2));
