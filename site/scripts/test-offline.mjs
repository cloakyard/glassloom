import assert from "node:assert/strict";
import {mkdtemp,readFile,rm} from "node:fs/promises";
import {tmpdir} from "node:os";
import {join} from "node:path";
import {pathToFileURL} from "node:url";
import {chromium,firefox,webkit} from "playwright";
import {buildOffline, buildOfflineEditor} from "./build-offline.mjs";
import {checkPhoto} from "./test-editor-consumer.mjs";
import {disableGlassAPIs} from "./opaque-rendering.mjs";

async function exercise(page,name,live) {
  const el = selector => page.locator(selector);
  const tap = selector => el(selector).tap();
  if (name === "editor-check") {
    const mode = live ? "WebGL 2" : "Solid";
    await page.waitForFunction(mode => document.querySelector("output").value === mode,mode);
    await tap("#title");
    await el("#title").fill("Private draft");
    await page.getByRole("slider").press("ArrowUp");
    // WebKit updates innerWidth before delivering resize. Give landscape
    // a painted frame so the two rotations cannot coalesce into one.
    await page.setViewportSize({width:844,height:390});
    await page.waitForFunction(() => innerWidth > innerHeight);
    await page.evaluate(() => new Promise(done => requestAnimationFrame(() => requestAnimationFrame(done))));
    await page.setViewportSize({width:390,height:844});
    await page.waitForFunction(() => innerWidth < innerHeight);
    await page.getByRole("button",{name:"Device check"}).tap();
    const panel = page.getByRole("dialog",{name:"Device check"});
    const field = panel.getByLabel("Device report");
    const report = await field.inputValue();
    assert(report.includes("Renderer · "+mode),report);
    if (live) assert.match(report,/WebGPU offered no adapter/);
    assert.match(report,/Layouts · portrait, landscape/);
    assert.match(report,/Input · touch, keyboard/);
    assert.match(report,/Slider changes · 1/);
    assert.doesNotMatch(report,/Private draft|file:|blob:|Above the tree line/);
    for (const [width,height] of [[320,568],[844,390]]) {
      await page.setViewportSize({width,height});
      await page.waitForFunction(width => innerWidth === width,width);
      // The report itself can scroll. All actions must stay in view.
      assert(await panel.evaluate(d => d.scrollHeight <= d.clientHeight+1 && d.scrollWidth <= d.clientWidth+1),
        `Clipped report controls at ${width}×${height}`);
    }
    await page.evaluate(() => Object.defineProperty(navigator,"clipboard",{value:undefined}));
    await panel.getByRole("button",{name:"Copy report"}).tap();
    await panel.getByText("Use Copy on the selected report.").waitFor();
    assert.equal(await field.evaluate(f => f.selectionEnd-f.selectionStart),report.length);
    await panel.getByRole("button",{name:"Close"}).tap();
    assert.equal(await el("#title").inputValue(),"Private draft");
    assert.equal(await page.getByRole("slider").inputValue(),"37");
    await page.setViewportSize({width:390,height:844});
    const check = page.getByRole("button",{name:"Device check"});
    // Change context with a local photo, then switch back after revocation.
    // The old canvas must release its pixels before the replacement appears.
    await checkPhoto(page,async preference => {
      const auto = preference === "Auto";
      const old = await el("#glass").elementHandle();
      await check.tap();
      await panel.getByRole("button",{name:auto ? "Use Auto" : "Try WebGL 2"}).tap();
      assert(await old.evaluate(c => !c.isConnected && c.hidden && c.width === 1 && c.height === 1));
      await old.dispose();
      await page.waitForFunction(([mode,auto]) => {
        const out = document.querySelector("output");
        return out.value === mode && out.title && out.title.includes("disabled for this surface") !== auto;
      },[mode,auto]);
      await check.tap();
      const next = await field.inputValue();
      assert(next.includes("Preference · "+preference) && next.includes("Renderer · "+mode),next);
      assert.doesNotMatch(next,/Private draft|file:|blob:|photo\.png/);
      await panel.getByRole("button",{name:"Close"}).tap();
      assert.equal(await page.getByRole("slider").inputValue(),"37");
    });
    return;
  }
  if (name === "palette" && live) {
    await page.waitForFunction(() => !document.querySelector("#glass").disabled);
    await tap("#glass");
  }
  const status = {web:"#render-status",palette:"#mode",library:"[data-renderer]",editor:"output"}[name] ?? "#renderer";
  const expected = live ? "WebGL 2" : {palette:"Lens off",editor:"Solid"}[name] ?? "Opaque";
  await page.waitForFunction(([id,text]) => document.querySelector(id)?.textContent.includes(text),[status,expected]);
  switch (name) {
  case "toolbar": {
    const width = async () => (await el("#commands").boundingBox()).width;
    const full = await width();
    await tap("#width");
    const narrow = await width();
    assert(narrow < full, "A tap in the middle of the track should narrow the toolbar");
    assert.equal(await el("#width").getAttribute("aria-valuetext"), narrow + " pixels");
    assert.equal(await el("#size").innerText(), narrow + " px");
    const openGroup = async name => {
      await tap("[data-more]");
      await page.getByRole("menuitem",{name,exact:true}).tap();
    };
    await openGroup("Organize");
    assert(await page.getByRole("menuitem",{name:"Copy"}).isDisabled());
    await page.getByRole("menuitemcheckbox",{name:"Pin"}).tap();
    assert.match(await el("#position").innerText(), /Pinned/);
    await tap("#rtl");
    await openGroup("Navigation");
    await page.getByRole("menuitem",{name:"Next"}).tap();
    assert.match(await el("#last").innerText(), /^Next/);
    assert.equal(await el("#commands").getAttribute("dir"), "rtl");
    await page.setViewportSize({width:844,height:390});
    await page.waitForFunction(() => {
      const slider = document.querySelector("#width");
      return Number(slider.max) + Number(slider.dataset.minWidth) === 640;
    });
    assert.equal(await width(), narrow);
    await page.setViewportSize({width:390,height:844});
    break;
  }
  case "editor": {
    assert.equal(await el("#device-check").count(),0);
    await checkPhoto(page);
    const lens = page.getByRole("switch",{name:"Tab lens"});
    const face = el("#dock .gl-selection[data-gl-live] .gl-selection-face");
    assert(await lens.isChecked());
    if (live) await face.waitFor();
    await tap("#lens");
    assert(!await lens.isChecked());
    await face.waitFor({state:"detached"});
    await lens.tap();
    if (live) await face.waitFor();
    // Drag without the compatibility click that would normally set the
    // browser's focus modality. Keyboard navigation must keep its ring.
    const tapped = await page.evaluate(() => {
      const from = document.querySelector("#edit"), to = document.querySelector("#preview");
      const send = (type,tab) => {
        const box = tab.getBoundingClientRect();
        from.dispatchEvent(new PointerEvent(type,{bubbles:true,pointerId:7,isPrimary:true,
          pointerType:"touch",buttons:type === "pointerup" ? 0 : 1,
          clientX:box.left+box.width/2,clientY:box.top+box.height/2}));
      };
      send("pointerdown",from);
      send("pointermove",to);
      send("pointerup",to);
      if (!to.matches(':focus[aria-selected="true"]')) throw Error("Lost drag destination");
      const outline = getComputedStyle(to).outlineStyle;
      // After a drag Chrome can deliver the direct tap with no click.
      // If it does send one, it must not trigger a second activation.
      let clicks = 0;
      const count = () => clicks++;
      from.addEventListener("click",count);
      send("pointerdown",from);
      send("pointerup",from);
      const immediate = from.matches(':focus[aria-selected="true"]') && clicks === 1;
      from.dispatchEvent(new MouseEvent("click",{bubbles:true,detail:1}));
      from.removeEventListener("click",count);
      return {outline,immediate,clicks};
    });
    assert(tapped.immediate);
    assert.equal(tapped.clicks,1);
    if (live) assert.equal(tapped.outline,"none");
    await page.keyboard.press("ArrowRight");
    assert(await el("#preview").evaluate(e => e.matches(':focus-visible[aria-selected="true"]')));
    await page.keyboard.press("ArrowLeft");
    assert(await el("#edit").evaluate(e => e.matches(':focus-visible[aria-selected="true"]')));
    await tap(".gl-find");
    await tap('.gl-result[data-key="type"]');
    const size = page.getByRole("spinbutton");
    await size.press("ArrowUp");
    await tap("#preview");
    const heading = el("article h1");
    assert.equal(await heading.innerText(),"Private draft");
    assert.equal(await heading.evaluate(node => node.style.fontSize),"37px");
    await tap("#edit");
    await tap("#undo");
    assert.equal(await size.inputValue(),"36");
    assert(await el("#undo").isDisabled());
    break;
  }
  case "interaction": {
    const read = () => el("#report").evaluate(node => JSON.parse(node.value));
    const frost = page.getByRole("switch",{name:"Frosted"});
    const rail = el("[data-gl-switch] .gl-switch-track[data-gl-on]");
    const settled = value => page.waitForFunction(value => {
      const state = JSON.parse(document.querySelector("#report").value);
      return state.slider === value && state.paintedPosition === value;
    }, value);
    await tap("#position");
    const range = page.getByRole("slider",{name:"Sun position"});
    await range.press("End");
    await settled(100);
    const capture = () => el(".scene").screenshot({scale:"css"});
    const right = await capture();
    await range.press("Home");
    await settled(0);
    const left = await capture();
    assert(!right.equals(left), "Moving the backdrop left the pixels unchanged");
    await range.press("End");
    await settled(100);
    assert(right.equals(await capture()), "Returning to the same position left a stale frame");
    await range.press("Home");
    await settled(0);
    const scenery = () => el("#art").evaluate(canvas => canvas.toDataURL());
    const still = await scenery();
    await tap("#lens");
    const lens = page.getByRole("slider",{name:"Lens position"});
    await settled(80);
    assert.equal((await read()).sun,0);
    await lens.press("Home");
    await settled(0);
    const firstLens = await capture();
    await lens.press("End");
    await settled(100);
    assert(!firstLens.equals(await capture()),"The small lens must travel across the panel");
    assert.equal(await scenery(),still,"Moving the small lens changed the landscape");
    await lens.press("Home");
    await settled(0);
    assert(firstLens.equals(await capture()),"A moving lens left a trace on the panel");
    await tap("#sun");
    await page.waitForFunction(() => JSON.parse(document.querySelector("#report").value).target === "sun");
    assert.equal(await range.inputValue(),"0");
    assert.equal((await read()).lens,0);
    await tap("#frost");
    await rail.waitFor();
    await tap("#sweep");
    await page.waitForFunction(() => document.querySelector("#sweep").textContent === "Stop sweep");
    await tap("#solid");
    await page.waitForFunction(() => document.querySelector("#renderer").textContent === "Opaque");
    const state = await read();
    assert.equal(state.lastSweep,null);
    assert(state.inputs.includes("touch") && state.inputs.includes("keyboard"));
    assert(state.reversals >= 1 && state.commits >= 2 && state.frosted && state.opaqueRequested);
    assert.equal(state.paintedPosition,0);
    await tap("#solid");
    await page.waitForFunction(text => document.querySelector("#renderer").textContent.includes(text),expected);
    const restored = await read();
    assert.equal(restored.backend,live ? "WebGL 2" : null);
    assert.equal(await el("#compare").isEnabled(), live);
    if (live) assert.equal(restored.webgpuReason,"no-adapter");
    if (live) {
      // Drive the study clock, not the browser clock. Real draw rate on
      // software graphics must not decide whether the comparison is tested.
      const measure = (both = false) => page.evaluate(async both => {
        const button = document.querySelector(both ? "#compare" : "#sweep");
        const running = () => button.textContent.startsWith("Stop");
        let time = 0;
        performance.now = () => time += both && !document.querySelector("#frost").checked ? 80 : 100;
        try {
          button.click();
          for (let i = 0; i < 60 && running(); i++) {
            await new Promise(requestAnimationFrame);
          }
          if (running()) throw new Error("Sweep did not finish after 60 frames");
          return JSON.parse(document.querySelector("#report").value);
        } finally { delete performance.now; }
      }, both);
      const first = await measure();
      assert.equal(first.sweeps.Frosted.p95Ms, 100);
      assert.equal(first.paintedPosition, 0);
      await tap("#frost");
      await page.waitForFunction(() => !JSON.parse(document.querySelector("#report").value).frosted);
      assert.equal((await read()).lastSweep, null);
      const pair = await measure();
      assert.deepEqual(pair.sweeps.Frosted, first.lastSweep);
      assert.deepEqual(pair.sweeps.Clear, pair.lastSweep);
      await el("#comparison").waitFor();
      await tap("#lens");
      await el("#comparison").waitFor({state:"hidden"});
      assert.deepEqual((await read()).sweeps, {});
      const motion = await measure();
      assert.equal(motion.target,"lens");
      assert.equal(motion.lastSweep.p95Ms,100);
      assert.equal(motion.lens,0);
      assert.equal(motion.sun,0);
      await tap("#frost");
      await page.waitForFunction(() => JSON.parse(document.querySelector("#report").value).frosted);
      const automatic = await measure(true);
      assert.equal(automatic.sweeps.Clear.p95Ms,80);
      assert.equal(automatic.sweeps.Frosted.maxGapMs,100);
      assert.equal(automatic.frosted,true);
      assert.equal(automatic.lens,0);
      assert.equal(automatic.paintedPosition,automatic.slider);
      await el("#comparison").waitFor();
      // A file opened from Downloads can lack clipboard permission.
      await page.evaluate(() => Object.defineProperty(navigator,"clipboard",{value:undefined}));
      await tap("details summary");
      await tap("#copy");
      assert.equal(await el("#report").evaluate(node =>
        node.selectionStart === 0 && node.selectionEnd === node.value.length),true);
      await tap("details summary");
      await page.setViewportSize({width:360,height:780});
      await el("#comparison").waitFor({state:"hidden"});
      assert.deepEqual((await read()).sweeps, {});
      await tap("#compare");
      // Chromium can dispatch click after touchend on a resized page.
      await page.getByRole("button",{name:"Stop comparison"}).waitFor();
      assert.equal(await frost.isChecked(),false);
      assert(await frost.isDisabled());
      await rail.waitFor({state:"detached"});
      assert(await el("#sweep").isDisabled());
      await tap("#sun");
      await page.waitForFunction(() => JSON.parse(document.querySelector("#report").value).target === "sun");
      await rail.waitFor();
      assert(await frost.isEnabled());
      assert.equal((await read()).frosted,true);
      assert.deepEqual((await read()).sweeps,{});
    }
    await page.emulateMedia({reducedMotion:"reduce"});
    await page.waitForFunction(() => document.querySelector("#sweep").disabled && document.querySelector("#compare").disabled);
    await range.press("ArrowRight");
    await settled(1);
    await page.emulateMedia({reducedMotion:"no-preference"});
    break;
  }
  case "calibration": {
    await el("#activity").selectOption("inactive");
    assert.equal(await el("#scene").inputValue(),"steps");
    assert(await el("#scene").isDisabled());
    await tap("#increase-contrast");
    assert.equal(await el("#scene").inputValue(),"chart");
    assert(await el("#saturation").isDisabled());
    await el("#appearance").selectOption("dark");
    await el("#brightness").fill("24");
    await page.waitForFunction(text => document.querySelector("#renderer").textContent.includes(text),expected);
    assert.equal(await el("#difference").isEnabled(),live);
    if (live) {
      await tap("#difference");
      await page.waitForFunction(() => document.querySelector("#label").hidden);
      assert(Number.isFinite(Number(await el("#rim-error").innerText())));
      assert(Number.isFinite(Number(await el("#shoulder-error").innerText())));
    } else assert.equal(await el("#rim-error").innerText(),"—");
    await tap("#reset");
    assert.equal(await el("#brightness").inputValue(),"0");
    break;
  }
  case "waypoints": {
    await tap('[data-book="1"]');
    assert(await el('[data-index="1"] [data-page="0"]').evaluate(el => el === document.activeElement));
    const pages = page.getByRole("region", {name:"Pages",exact:true});
    assert.equal(await pages.getByRole("heading").innerText(),"Highlands");
    await tap('[data-index="1"] [data-page="2"]');
    const note = page.getByRole("region", {name:"Note",exact:true});
    assert.equal(await note.getByRole("heading").innerText(),"Last light");
    await el("#draft").fill("Return before dusk");
    await tap("#remember");
    assert(!await el("#remember").isChecked());
    assert.match(await el("#memory").innerText(), /stay in this page/);
    await tap('[data-to="sidebar"]');
    await tap('[data-book="0"]');
    await tap('[data-index="0"] [data-page="0"]');
    assert.equal(await note.getByRole("heading").innerText(),"Low tide");
    await tap("#mirror");
    await tap('[data-to="sidebar"]');
    await tap('[data-book="1"]');
    await tap('[data-index="1"] [data-page="2"]');
    assert.equal(await el("#draft").inputValue(),"Return before dusk");
    assert.equal(await el("#columns [role=separator]:visible").count(),0);
    assert(await el("#columns").evaluate(el => el.scrollWidth <= el.clientWidth));
    break;
  }
  case "dispatch": {
    const message = el(".message").first();
    await message.tap();
    await el(".gl-sheet[open]").waitFor();
    await el("#grip").press("End");
    assert.equal(await el("#grip").getAttribute("aria-valuenow"),"456");
    await tap("#read");
    await el(".gl-cover[open]").waitFor();
    assert.equal(await el("#headline").textContent(),await message.getAttribute("aria-label"));
    await tap("#back");
    await tap("#close");
    assert(await message.evaluate(node => node === document.activeElement));
    break;
  }
  case "daybreak": {
    const press = name => page.getByRole("button",{name,exact:true}).tap();
    await press("Step");
    assert.equal(await el("#time").textContent(),"0.30 s");
    await press("Peaks");
    await el('#daybreak[data-state="ready"]').waitFor();
    assert.equal(await el("#scene").textContent(),"Peaks");
    break;
  }
  case "atlas": {
    const stop = await el("#stop").textContent();
    await tap("#next");
    assert.notEqual(await el("#stop").textContent(),stop);
    await tap("#notes");
    await el("#journal").fill("Check the tide 🌊");
    await tap("#weather");
    await tap("#notes");
    assert.equal(await el("#journal").inputValue(),"Check the tide 🌊");
    break;
  }
  case "shapes":
    await page.getByRole("radio",{name:"All nine"}).tap();
    assert.equal(await el(".sample:visible").count(),9);
    await tap("#tuning summary");
    assert.equal(await el("#highlight").isEnabled(),live);
    if (live) {
      await el("#highlight").tap({position:{x:16,y:20}});
      assert(Number(await el("#highlight").inputValue()) < 100);
      await tap("#restore");
      assert.equal(await el("#highlight-value").textContent(),"100%");
    }
    break;
  case "almanac":
    await tap("#arrival .gl-calendar-forward");
    await el('#arrival [data-date="2024-02-29"]').tap({position:{x:2,y:2}});
    assert.equal(await el("#arrival-date").innerText(),"2024-02-29");
    break;
  case "web":
    await el("#volume").tap({position:{x:5,y:12}});
    assert.equal(await el("#volume").getAttribute("aria-valuetext"),"0%");
    break;
  case "splits":
    await tap("#preview-height");
    await el("#preview-height").fill("265.5");
    await el("#note").fill("Lake light");
    await tap("#save");
    assert.match(await el("#status").innerText(), /page only/);
    await tap("#reset");
    await tap("#restore");
    assert.equal(await el("#preview-height").inputValue(), "265.5");
    assert.equal(await page.getByRole("separator", {name:"Preview height"}).getAttribute("aria-valuenow"), "265.5");
    await tap("#next");
    assert.equal(await el("#note").inputValue(),"");
    await el(".view").first().tap();
    assert.equal(await el("#note").inputValue(),"Lake light");
    break;
  case "scroll-bars": {
    await tap("#middle");
    const selected = page.getByRole("option",{name:"Sample 17",exact:true});
    await selected.tap();
    const offset = await el("#samples").evaluate(node => node.scrollTop);
    await tap("#details");
    assert.equal(await el("#name").textContent(),"Sample 17");
    const layout = el("#layout"), divider = el("#divider");
    let touch;
    if (live) {
      // Keep a real captured touch active as the inspector replaces the
      // samples. A late lift must leave the saved width and selection alone.
      await page.setViewportSize({width:620,height:844});
      await page.waitForFunction(() => document.querySelector("#divider").ariaValueNow === "200");
      await divider.scrollIntoViewIfNeeded();
      const session = await page.context().newCDPSession(page);
      const box = await divider.boundingBox();
      const x = box.x+box.width/2, y = box.y+box.height/2;
      touch = (type, dx) => session.send("Input.dispatchTouchEvent", {type,
        touchPoints:dx == null ? [] : [{x:x+dx, y}]});
      await touch("touchStart", 0);
      await touch("touchMove", -36);
      await page.waitForFunction(() => Number(document.querySelector("#divider").ariaValueNow) > 220);
    }
    await layout.evaluate(node => node.style.width = "300px");
    await el("#layout[data-gl-inspector-only]").waitFor();
    if (touch) await touch("touchEnd");
    assert(await el("#frame").isHidden());
    assert(await el("#done").evaluate(node => node === document.activeElement));
    assert.equal(await el("#pane-size").textContent(), "");
    await tap("#done");
    assert(await el("#panel").isHidden());
    assert(await el("#details").evaluate(node => node === document.activeElement));
    await selected.waitFor();
    assert.equal(await el("#samples").evaluate(node => node.scrollTop), offset);
    await layout.evaluate(node => node.style.removeProperty("width"));
    if (live) {
      await tap("#details");
      await divider.waitFor();
      assert.equal(await divider.getAttribute("aria-valuenow"), "200");
      await tap("#done");
      await page.setViewportSize({width:390,height:844});
    }
    break;
  }
  case "studio":
    await tap("#new");
    await page.getByRole("textbox",{name:"Title"}).fill("Cedar");
    await page.getByRole("button",{name:"Save",exact:true}).tap();
    assert.match(await el("#saved1").innerText(),/Cedar/);
    break;
  case "quill": {
    const initial = await el("#editor").inputValue();
    await tap("#next");
    await tap('[data-style="bold"]');
    assert.equal(await el(".gl-text-runs span").innerText(),"Blue");
    await tap("#new");
    await el("#editor").fill("Café by the lake");
    await el("#draft").selectOption("North pier");
    assert.equal(await el("#editor").inputValue(),initial);
    await tap("#undo");
    assert.equal(await el(".gl-text-runs span").count(),0);
    await el("#draft").selectOption("Draft 1");
    assert.equal(await el("#editor").inputValue(),"Café by the lake");
    break;
  }
  case "search":
    await tap("#query");
    await page.keyboard.insertText("la");
    await page.getByText("Water",{exact:true}).tap();
    await page.getByRole("option",{name:"Lagoon"}).tap();
    assert.equal(await el("#query").inputValue(),"Lagoon");
    await tap("#clear");
    assert.deepEqual(await el("#results strong").allTextContents(),["Lake","Lagoon"]);
    assert(await el("#query").evaluate(input => input === document.activeElement));
    break;
  case "notebook":
    await el("#commands button").first().tap();
    await page.getByRole("menu").waitFor();
    break;
  case "library": {
    const link = page.getByRole("link",{name:"New library tab"});
    assert.equal(await link.evaluate(el => el.href),page.url());
    await tap("[data-next]");
    assert.equal(await el("[data-title]").innerText(),"Lagoon");
    await tap("[data-actions]");
    await tap("[data-remove]");
    await tap("[data-cancel]");
    await tap("[data-open-settings]");
    await page.getByRole("switch").tap();
    await page.getByRole("radio",{name:"Large"}).tap();
    await page.getByRole("button",{name:"Done"}).tap();
    assert.equal(await el("[data-title]").innerText(),"Lagoon");
    assert.equal(await el(".settings-bar [data-summary]").innerText(),"Home · Previews off · Large · 50%");
    break;
  }
  case "folders": {
    const saved = el('#tree [data-key="2"]');
    if (live) {
      const session = await page.context().newCDPSession(page);
      const {x,y,width,height} = await saved.boundingBox();
      const contact = {x:x + width - 16,y:y + height / 2};
      const menu = page.getByRole("menu");
      await session.send("Input.dispatchTouchEvent",{type:"touchStart",touchPoints:[contact]});
      await menu.waitFor();
      await session.send("Input.dispatchTouchEvent",{type:"touchEnd",touchPoints:[]});
      const box = await menu.boundingBox();
      assert(box.x + box.width <= page.viewportSize().width - 12);
    } else {
      await saved.tap();
      await saved.press("Shift+F10");
    }
    await page.getByRole("menuitem",{name:"Move to top"}).tap();
    assert.equal(await page.getByRole("treeitem").first().getAttribute("data-key"),"2");
    assert.equal(await el("#selection").innerText(),live ? "Inbox selected" : "Saved selected");
    break;
  }
  case "table": {
    const position = el("#position"), library = el("#releases");
    const order = async () => (await library.getAttribute("data-order")).split(",");
    const select = id => el('.gl-table-row[data-key="' + id + '"]').tap({position:{x:105, y:15}});
    const move = async n => {
      await position.tap();
      await position.fill(String(n));
      await tap("#move button");
    };
    await tap(".gl-table-disclosure");
    await select(14);
    assert(await position.isDisabled());
    await tap("#manual");
    assert.equal(await position.getAttribute("max"), "2");
    const original = await order();
    await move(3);
    assert.deepEqual(await order(), original);
    await move(2);
    assert.deepEqual((await order()).slice(0,4), ["1", "15", "14", "2"]);
    assert.equal(await el("#moved").innerText(), "Blue Hour moved to 2 of 2");
    await select(1);
    assert.equal(await position.getAttribute("max"), "13");
    await move(13);
    assert.deepEqual(await order(), [...original.slice(3), "1", "15", "14"]);
    assert.equal(await library.getAttribute("data-selection"), "1");
    assert.equal(await position.inputValue(), "13");
    await tap("#reset");
    assert(await position.isDisabled());
    await tap("#genre");
    assert.equal(await el("#genre").innerText(),"Show Genre");
    assert(await el("#genre-width").isDisabled());
    await tap("#genre");
    // With all three columns at their minimum, there is no room to
    // resize. Give the table enough space and use the native field.
    await page.setViewportSize({width:640,height:844});
    await tap("#reset");
    await tap("#genre-width");
    await el("#genre-width").fill("158.5");
    await el("#genre-width").press("Enter");
    assert.equal(await page.getByRole("separator",{name:"Resize Genre"}).getAttribute("aria-valuenow"),"158.5");
    await page.setViewportSize({width:390,height:844});
    break;
  }
  case "palette":
    await tap("#edit");
    await page.getByRole("dialog",{name:"Tint",exact:true}).waitFor();
    break;
  default:
    assert.fail("Missing offline interaction for "+name);
  }
  assert(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth+1),name);
}

async function check(engine,directory,names) {
  const live = engine === chromium;
  const browser = await engine.launch(live ? {args:["--use-angle=swiftshader","--enable-unsafe-swiftshader"]} : {});
  try {
    const page = await browser.newPage({hasTouch:true,offline:true,viewport:{width:390,height:844},
      isMobile:engine !== firefox,deviceScaleFactor:2});
    page.setDefaultTimeout(12000);
    // Replay the two null adapter responses observed on Android. Other engines
    // exercise the same files without a graphics context.
    if (live) await page.addInitScript(() => Object.defineProperty(navigator,"gpu",{
      value:{requestAdapter:async () => null},
    }));
    else await page.addInitScript(disableGlassAPIs);
    const errors = [], requests = [];
    page.on("pageerror",error => errors.push(error.message));
    page.on("request",r => requests.push(r.url()));
    for (const name of names) {
      const file = pathToFileURL(join(directory,name+".html")).href;
      // Keep browser startup and file decoding separate from the tighter
      // interaction deadlines, especially with software graphics.
      await page.goto(file, {timeout: 45000});
      try {
        await exercise(page,name,live);
        assert.deepEqual(errors,[]);
        // Firefox does not emit a request for the local document itself.
        assert.equal(page.url(),file);
        // Locally generated artwork and selected photos use object URLs.
        const local = url => ["daybreak","editor","editor-check"].includes(name) && url.startsWith("blob:");
        assert.deepEqual(requests.splice(0).filter(url => url !== file && !local(url)),[]);
      } catch (error) {
        console.error(engine.name(),name,errors,requests,await page.locator("#mode,#renderer,#render-status").allTextContents());
        throw error;
      }
    }
    console.log(engine.name(),names.includes("editor-check") ? "offline editor and device check passed" :
      names.length+" offline touch demos passed",live ? "WebGL 2" : "opaque");
  } finally { await browser.close(); }
}

const temp = await mkdtemp(join(tmpdir(),"glassloom-offline-"));
try {
  const directory = join(temp,"demos");
  const editorOnly = process.argv.includes("--editor");
  if (editorOnly) await buildOfflineEditor(join(temp,"editor.html"));
  const names = editorOnly ? ["editor"] : await buildOffline(directory);
  if (!editorOnly) {
    const marks = await Promise.all(["glassloom-72.png","glassloom-dark-72.png"]
      .map(file => readFile("public/brand/" + file, "base64")));
    for (const name of names.filter(name => name !== "editor")) {
      const html = await readFile(join(directory, name + ".html"), "utf8");
      for (const mark of marks)
        assert(html.includes("data:image/png;base64," + mark), `Missing offline mark in ${name}`);
    }
  }
  if (editorOnly) {
    await buildOfflineEditor(join(temp,"editor-check.html"),{deviceCheck:true});
    names.push("editor-check");
  }
  for (const engine of [chromium,firefox,webkit]) await check(engine,editorOnly ? temp : directory,names);
} finally { await rm(temp,{recursive:true,force:true}); }
