// Resizing a virtualized table should not lose a keyboard target or revive a command.
import assert from "node:assert/strict";
import {readFile} from "node:fs/promises";
import {resolve} from "node:path";
import {fileURLToPath} from "node:url";
import {chromium,firefox,webkit} from "playwright";

const root = fileURLToPath(new URL("../../",import.meta.url));
const modules = resolve(process.argv[2] ?? root+"ports/web");
const baseline = process.argv.includes("--baseline");
const recorded = async name => JSON.parse(await readFile(root+"evidence/interaction/table/"+name+".json","utf8"));
const columns = (await recorded("columns")).reference;
const groups = (await recorded("groups")).table.swiftui;

async function start({dir,density,scale}) {
  const {mountTable,moveTableRows} = await import("/table.mjs");
  const {mountTree} = await import("/collections.mjs");
  const rtl = dir==="rtl";
  document.documentElement.dir = dir;
  document.documentElement.style.colorScheme = "light dark";
  document.documentElement.style.fontSize = scale+"%";
  const labels = rtl ? ["اسم الألبوم","النوع الموسيقي","المسارات"] : ["Title","Genre","Tracks"];
  const digits = new Intl.NumberFormat("ar");
  const names = ["Albums","Cascade","Dawn","Fields","Glass","Harbor","Moss","North","Orbit","Pine","Rain","Surf","Wind"];
  const items = names.map((label,i)=>({id:String(i+1),label,genre:"Ambient",tracks:i+1}));
  const host = document.querySelector("main");
  const commands = [], moves = [];
  let data = [items[1],items[2],items[0],...items.slice(3)];
  const actions = item => [
    {label:rtl?"غير متاح":"Unavailable",disabled:true},
    {label:rtl?"نقل المجموعة إلى البداية":"Move selection to top",run() {
      commands.push(item.id);
      table.moveSelectionTo(1);
    }},
    {label:rtl?"نقل المجموعة إلى النهاية":"Move selection to end",run() {
      commands.push(item.id);
      table.moveSelectionTo(table.selectionPosition().count);
    }},
  ];
  const table = mountTable(host,{items:data,label:"Albums",multiple:true,reorderableColumns:true,density,
    selection:["2","3"],actions,columns:["label","genre","tracks"].map((id,i)=>({
      id,label:labels[i],width:[233,144,100][i],min:[233,144,100][i],
      resizeLabel:rtl ? "تغيير عرض "+labels[i] : undefined,
      widthText:rtl ? pixels=>digits.format(pixels)+" بكسل" : undefined
    })),
    onMoveRows(request) {
      moves.push(request);
      data = moveTableRows(data,request);
      table.update(data);
    }});
  const tree = document.querySelector("aside");
  mountTree(tree,{sections:[{id:"library",name:"Library",items:[{id:"wind",name:"Wind"}]}],
    actions:item=>[{label:"Show in library",run:()=>commands.push(item.id)}]});
  const grid = host.querySelector(".gl-table-grid"), body = grid.querySelector(".gl-table-body");
  Object.assign(window,{host,grid,body,table,moves,commands,labels});
  grid.focus();
}

function heading() {
  const focused = document.activeElement;
  const box = focused.getBoundingClientRect(), view = host.getBoundingClientRect();
  const row = body.querySelector(".gl-table-row");
  const cells = [...row.children];
  const headings = [...grid.querySelectorAll(".gl-table-heading")];
  return {
    focus:focused.closest(".gl-table-heading")?.dataset.key,
    visible:box.left >= view.left - 1 && box.right <= view.right + 1,
    slots:headings.map(c=>labels.indexOf(c.getAttribute("aria-label"))),
    widths:headings.map(c=>c.offsetWidth),
    aligned:headings.length===cells.length && headings.every((c,i)=>{
      const h = c.getBoundingClientRect(), r = cells[i].getBoundingClientRect();
      return h.left===r.left && h.right===r.right && c.ariaColIndex===String(i+1);
    })
  };
}

function selections() {
  const current = document.getElementById(grid.getAttribute("aria-activedescendant"));
  const rows = [...body.querySelectorAll(".gl-table-row")];
  const ids = table.ids;
  return {ids:ids.map(Number),members:table.value.selection.map(Number),
    selected:rows.filter(row=>row.ariaSelected==="true").map(row=>Number(row.dataset.key)),
    focus:document.activeElement===grid && current?.dataset.key===table.value.cursor,
    indexed:rows.every(row=>row.ariaRowIndex===String(ids.indexOf(row.dataset.key)+2))};
}

function measure() {
  const entries = Array.from({length:10000},(_,i)=>({id:"r"+i,label:"Album "+i}));
  table.update(entries);
  body.scrollTop = 0;
  body.dispatchEvent(new Event("scroll"));
  const thumb = grid.querySelector(".gl-table-thumb");
  const read = Object.getOwnPropertyDescriptor(Element.prototype,"scrollHeight").get;
  let reads = 0;
  Object.defineProperty(body,"scrollHeight",{get() { reads++; return read.call(this); },configurable:true});
  const top = thumb.style.top;
  for (let i=0;i<64;i++) table.select("r"+i%2);
  const selectionReads = reads;
  reads = 0;
  const step = body.querySelector(".gl-table-row").offsetHeight;
  for (let i=1;i<=48;i++) {
    body.scrollTop = i * step;
    body.dispatchEvent(new Event("scroll"));
  }
  delete body.scrollHeight;
  const moved = parseFloat(thumb.style.top)>parseFloat(top);
  table.update(entries.slice(0,2));
  const hidden = thumb.hidden;
  table.update(entries);
  return {selectionReads,scrollReads:reads,thumb:moved && hidden && !thumb.hidden};
}

async function exercise(page,profile) {
  const cdp = page.context().browser().browserType()===chromium ? await page.context().newCDPSession(page) : null;
  const roles = async role => (await cdp.send("Accessibility.getFullAXTree")).nodes
    .filter(node=>!node.ignored && node.role.value===role);
  const property = (node,key)=>node.properties.find(p=>p.name===key)?.value.value;
  await page.route("http://localhost/**",route=>{
    const path = new URL(route.request().url()).pathname;
    if (path==="/") return route.fulfill({contentType:"text/html",body:'<!doctype html><link href="/layout.css" rel="stylesheet"><style>main{width:238px;height:325px;overflow-x:auto}</style><main></main><aside></aside>'});
    if (!/^\/[a-z0-9.-]+\.(mjs|css)$/.test(path)) return route.abort();
    return route.fulfill({path:resolve(modules,path.slice(1))});
  });
  await page.goto("http://localhost/");
  await page.evaluate(start,profile);
  assert.equal(await page.evaluate(()=>getComputedStyle(grid).backgroundColor),
    profile.theme==="dark" ? "rgb(30, 30, 30)" : "rgb(255, 255, 255)");
  const frame = () => page.evaluate(()=>new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(resolve))));
  await frame();
  const press = key=>page.keyboard.press(key);
  const headers = [];
  for (const key of ["F6","Alt+End",profile.dir==="rtl"?"ArrowRight":"ArrowLeft","Home","End","Alt+Home"]) {
    await press(key);
    headers.push(await page.evaluate(heading));
    if (cdp && key==="Alt+End" && profile.dir==="rtl" && process.env.GLASSLOOM_TABLE_REFLOW) {
      const path = resolve(process.env.GLASSLOOM_TABLE_REFLOW,baseline ? "before.png" : "current.png");
      await page.locator("main").screenshot({path});
    }
  }
  for (const [i,{slots,widths}] of columns[profile.theme].entries()) {
    assert.deepEqual(headers[i].slots,slots);
    assert.deepEqual(headers[i].widths,widths);
  }
  assert.deepEqual(headers.map(h=>h.focus),["label","label","tracks","genre","label","label"]);
  const visible = headers.map(h=>h.visible);
  if (!baseline) assert.ok(visible.every(Boolean),JSON.stringify({profile,headers}));
  await page.evaluate(()=>{ host.style.width="580px"; });
  await frame();
  const grip = page.getByRole("separator").first();
  await grip.focus();
  await press("End");
  const width = Number(await grip.getAttribute("aria-valuenow"));
  assert.equal(width,299);
  const resizeLabel = await grip.getAttribute("aria-label");
  const widthText = await grip.getAttribute("aria-valuetext");
  if (profile.dir==="rtl" && !baseline) {
    assert.equal(resizeLabel,"تغيير عرض اسم الألبوم");
    assert.equal(widthText,await page.evaluate(()=>new Intl.NumberFormat("ar").format(299)+" بكسل"));
  } else assert.equal(widthText,"299 pixels");
  if (cdp) {
    const first = (await roles("separator"))[0];
    assert.equal(first.name.value,resizeLabel);
    assert.equal(first.value.value,width);
    assert.deepEqual(["focused","valuemin","valuemax"].map(k=>property(first,k)),[true,233,299]);
  }
  headers.push(await page.evaluate(heading));
  await press("Home");
  for (let i=0;i<2;i++) {
    await page.evaluate(()=>table.toggleColumn("genre"));
    headers.push(await page.evaluate(heading));
    assert.equal(await grip.getAttribute("aria-label"),resizeLabel);
    const current = Number(await grip.getAttribute("aria-valuenow"));
    assert.equal(current,headers.at(-1).widths[0]);
    const text = profile.dir==="rtl" && !baseline
      ? await page.evaluate(w=>new Intl.NumberFormat("ar").format(w)+" بكسل",current)
      : current+" pixels";
    assert.equal(await grip.getAttribute("aria-valuetext"),text);
  }
  assert.ok(headers.every(h=>h.aligned),JSON.stringify(headers));
  const grid = page.getByRole("treegrid"), menu = page.getByRole("menu");
  const row = grid.locator('.gl-table-row[data-key="2"]');
  await grid.focus();
  await grid.evaluate(el=>el.setAttribute("aria-disabled","true"));
  await row.click({button:"right",force:true});
  const disabled = await menu.isVisible();
  if (disabled) await press("Escape");
  await grid.evaluate(el=>el.removeAttribute("aria-disabled"));
  await press("Shift+F10");
  await press("ArrowDown");
  const label = profile.dir==="rtl"?"نقل المجموعة إلى البداية":"Move selection to top";
  assert.equal(await page.evaluate(()=>document.activeElement.textContent),label);
  assert.ok((await menu.ariaSnapshot()).includes(label));
  if (cdp) {
    const buttons = await roles("menuitem");
    assert.equal(property(buttons[0],"disabled"),true);
    assert.equal(property(buttons[1],"focused"),true);
    assert.equal(buttons[1].name.value,label);
  }
  await page.evaluate(()=>{
    const button = document.activeElement;
    button.addEventListener("click",()=>{
      host.setAttribute("aria-disabled","true");
      host.removeAttribute("aria-disabled");
    },{capture:true,once:true});
    button.click();
  });
  const stale = await page.evaluate(()=>commands.splice(0).length);
  assert.ok(await menu.isHidden());
  if (!baseline) assert.deepEqual({disabled,stale},{disabled:false,stale:0});

  const replayed = [];
  async function compare(state) {
    const expected = groups[replayed.length];
    assert.equal(expected.state,"group-"+state);
    const report = await page.evaluate(selections);
    for (const k of ["ids","members","selected"]) assert.deepEqual(report[k],expected[k],state);
    assert.ok(report.focus && report.indexed,state);
    replayed.push(state);
  }
  await compare("pair");
  const from = await row.boundingBox();
  const to = await grid.locator('.gl-table-row[data-key="4"]').boundingBox();
  await page.mouse.move(from.x+from.width/2,from.y+from.height/2);
  await page.mouse.down();
  await page.mouse.move(to.x+to.width/2,to.y+to.height*.8,{steps:6});
  assert.ok(await page.locator(".gl-table-line").isVisible());
  await page.mouse.up();
  await compare("drag");
  for (const state of ["up","down"]) {
    await press(state==="up"?"Alt+ArrowUp":"Alt+ArrowDown");
    await compare(state);
  }
  for (const state of ["top","append"]) {
    await press("Shift+F10");
    await press(state==="top"?"Home":"End");
    await press("Enter");
    await compare(state);
  }
  const counts = await page.evaluate(()=>[moves.length,commands.length]);
  assert.deepEqual(counts,[5,2]);
  if (cdp) {
    const rows = await roles("row");
    assert.deepEqual(rows.filter(n=>property(n,"selected")).map(n=>n.name.value),["Cascade","Dawn"]);
    assert.equal(property((await roles("treegrid"))[0],"focused"),true);
  }
  const tree = page.getByRole("tree");
  await tree.evaluate(el=>el.setAttribute("aria-disabled","true"));
  await tree.getByRole("treeitem").click({button:"right",force:true});
  const disabledTree = await menu.isVisible();
  if (disabledTree) await press("Escape");
  if (!baseline) assert.equal(disabledTree,false);
  await tree.evaluate(el=>el.removeAttribute("aria-disabled"));
  await tree.getByRole("treeitem").click({button:"right"});
  await press("Home");
  await press("Enter");
  assert.equal(await page.evaluate(()=>commands.at(-1)),"wind");
  const work = await page.evaluate(measure);
  if (!baseline) assert.deepEqual(work,{selectionReads:0,scrollReads:48,thumb:true});
  return {...profile,visible,width,resizeLabel,widthText,axTree:!!cdp,disabled,disabledTree,stale,replayed,counts,...work};
}

// Closing a popover synchronously focuses its owner. The application can
// replace the data in that very callback, before the command is delivered.
async function focusHandoff() {
  const {mountTable} = await import("/table.mjs");
  const {mountTree} = await import("/collections.mjs");
  const cases = [];
  for (const kind of ["table","tree"]) {
    const root = document.body.appendChild(document.createElement("div"));
    root.style.cssText = "width:300px;height:180px";
    for (const change of ["replace","same-key","same-object","lock","reopen","detach","fresh"]) {
      const host = root.appendChild(document.createElement("div"));
      host.style.height = "100%";
      const items = [{id:"x",label:"Album",name:"Album"}], calls = [];
      const actions = item=>[{label:"Play",run:()=>calls.push(item.id)}];
      const sections = items=>[{id:"library",name:"Library",items}];
      const isTable = kind==="table";
      const owner = isTable ? mountTable(host,{label:"Songs",columns:[{id:"label"}],selection:["x"],items,actions})
        : mountTree(host,{sections:sections(items),actions});
      const target = isTable ? host.firstElementChild : host;
      const popup = root.querySelector(".gl-row-menu");
      const open = ()=>target.dispatchEvent(new KeyboardEvent("keydown",{
        key:"F10",shiftKey:true,bubbles:true,cancelable:true}));
      const update = data=>owner.update(isTable ? data : sections(data));
      target.focus();
      open();
      let restored = false;
      target.addEventListener("focus",()=>{
        restored = true;
        if (change==="replace" || change==="same-key")
          update([{id:change==="replace" ? "new" : "x",label:"Other",name:"Other"}]);
        if (change==="same-object") update(items);
        if (change==="lock") {
          target.setAttribute("aria-disabled","true");
          target.removeAttribute("aria-disabled");
        }
        if (change==="reopen") open();
        if (change==="detach") {
          target.remove();
          (isTable ? host : root).prepend(target);
        }
      },{once:true});
      popup.firstElementChild.click();
      cases.push({kind,change,restored,calls,open:popup.matches(":popover-open")});
      owner.destroy();
      host.remove();
    }
    root.remove();
  }
  return cases;
}

const results = [], handoffs = [];
const focusBefore = process.argv.includes("--focus-before");
for (const engine of [chromium,firefox,webkit]) {
  const browser = await engine.launch();
  try {
    const profiles = [
      {theme:"light",dir:"ltr",density:"compact",scale:100},
      {theme:"dark",dir:"ltr",density:"comfortable",scale:100},
      {theme:"light",dir:"rtl",density:"comfortable",scale:200},
    ];
    for (const profile of profiles) {
      const errors = [];
      const page = await browser.newPage({viewport:{width:820,height:1180},hasTouch:profile.density==="comfortable",
        deviceScaleFactor:2,colorScheme:profile.theme,reducedMotion:profile.dir==="rtl"?"reduce":"no-preference"});
      page.on("pageerror",error=>errors.push(error.message));
      page.setDefaultTimeout(5000);
      results.push({engine:engine.name(),version:browser.version(),...await exercise(page,profile)});
      if (profile.density==="compact" && !baseline) {
        const cases = await page.evaluate(focusHandoff);
        for (const row of cases) {
          assert.ok(row.restored,JSON.stringify(row));
          assert.equal(row.open,row.change==="reopen");
          assert.deepEqual(row.calls,focusBefore || row.change==="fresh" ? ["x"] : [],JSON.stringify(row));
        }
        handoffs.push({engine:engine.name(),version:browser.version(),cases});
      }
      assert.deepEqual(errors,[]);
      await page.close();
    }
  } finally { await browser.close(); }
}
console.log(JSON.stringify(focusBefore || process.argv.includes("--focus") ? handoffs : results,null,2));
