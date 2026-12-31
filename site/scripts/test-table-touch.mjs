import assert from "node:assert/strict";
import {disableGlassAPIs} from "./opaque-rendering.mjs";

const url = new URL("/showcase/table/",process.env.SITE_URL || "http://localhost:4321");

export async function checkTableTouch(browser) {
  const page = await browser.newPage({viewport:{width:390,height:844},hasTouch:true,deviceScaleFactor:2});
  const errors = [];
  page.on("pageerror",error => errors.push(error.message));
  page.setDefaultTimeout(6500);
  try {
    await page.addInitScript(disableGlassAPIs);
    await page.goto(url.href);
    const host = page.locator("#releases"), body = host.locator(".gl-table-body");
    // Rotating a phone should reclaim the gutter when the columns fit.
    for (const width of [390, 844, 390]) {
      await page.setViewportSize({width, height: width === 390 ? 844 : 390});
      await page.waitForFunction(narrow => {
        const host = document.querySelector("#releases");
        const style = getComputedStyle(host);
        const inset = parseFloat(style.getPropertyValue("--site-scroll-inset"));
        return inset > 0 && (host.scrollWidth > host.clientWidth) === narrow &&
          parseFloat(style.paddingBlockEnd) === (narrow ? inset : 0);
      }, width === 390);
    }
    const row = id => body.locator('[data-key="'+id+'"]');
    const menu = page.getByRole("menu");
    async function tapCommand(item) {
      // A reveal can expose a hit target before the command is painted.
      // Keep the original node so a replacement cannot inherit the tap.
      const button = await item.elementHandle();
      await page.waitForFunction(el => el.isConnected && Number(getComputedStyle(el).opacity) > 0, button);
      await button.tap();
    }
    async function assertDismissed(id, command) {
      if (await menu.isHidden()) return;
      // Sample only on failure. Waiting for the popover to close here would
      // conceal changes to immediate dismissal after a touch command.
      const state = await host.evaluate(el => {
        const popup = el.querySelector(".gl-row-menu");
        return {row: popup?.getAttribute("aria-label"), open: popup?.matches(":popover-open"),
          focus: document.activeElement?.getAttribute("role"), order: el.dataset.order,
          selected: el.dataset.selection, animations: popup?.getAnimations().map(a => a.playState)};
      });
      assert.fail(`Table menu still visible after ${command} on row ${id} ${JSON.stringify(state)}`);
    }
    const selection = () => host.getAttribute("data-selection");
    const order = () => host.getAttribute("data-order");
    const position = async id => {
      const bounds = await row(id).boundingBox();
      return {x:Math.round(bounds.x+102),y:Math.round(bounds.y+bounds.height/2)};
    };
    const disclosure = row(1).getByRole("button");
    const sizes = await host.evaluate(el => [".gl-table-title",".gl-table-row",".gl-table-disclosure",".gl-table-grip"]
      .map(selector => {
        const node = el.querySelector(selector);
        return [node.offsetWidth,node.offsetHeight];
      }));
    assert.deepEqual(sizes.map(pair => pair[1]),[44,44,44,44]);
    assert.equal(sizes[2][0],44);
    assert(sizes[3][0] >= 24);
    await disclosure.tap({position:{x:41,y:40}});
    assert.match(await row(14).innerText(),/Blue Hour/);
    assert.equal(await selection(),"");
    await disclosure.tap({position:{x:3,y:3}});
    assert.equal(await row(14).count(),0);
    const grip = id => row(id).locator(".gl-table-move");
    assert.equal(await grip(2).count(),0);
    await page.locator("#manual").tap();
    const handle = await grip(2).evaluate(el => [el.offsetWidth,el.offsetHeight,getComputedStyle(el).touchAction]);
    assert.deepEqual(handle,[44,44,"none"]);
    await grip(2).tap();
    assert.equal(await selection(),"2");
    await row(2).tap({position:{x:106,y:12}});
    assert.equal(await selection(),"2");
    const initial = await order();
    const cancellations = ["movement","pointercancel","lostpointercapture","second","scroll","outside"];
    for (const reason of cancellations) {
      const point = await position(4);
      await row(4).evaluate((el,{point,reason}) => {
        const send = (type,extra) => el.dispatchEvent(new PointerEvent(type,{
          pointerType:"touch",pointerId:71,isPrimary:true,bubbles:true,cancelable:true,
          clientX:point.x,clientY:point.y,...extra}));
        send("pointerdown");
        if (reason === "movement") send("pointermove",{clientX:point.x+16});
        else if (reason === "second") send("pointerdown",{pointerId:72,isPrimary:false});
        else if (reason === "scroll") el.closest(".gl-table-body").dispatchEvent(new Event("scroll"));
        else if (reason !== "outside") send(reason);
        send("pointerup",reason === "outside" ? {clientY:point.y+30} : {});
      },{point,reason});
      assert.equal(await selection(),"2",reason);
      assert.equal(await order(),initial,reason);
    }
    const point = await position(4);
    const press = type => row(4).dispatchEvent(type,{pointerType:"touch",pointerId:8,isPrimary:true,
      clientX:point.x,clientY:point.y,bubbles:true});
    await press("pointerdown");
    await menu.waitFor();
    assert.equal(await menu.getAttribute("aria-label"),"Fields");
    const move = menu.getByRole("menuitem",{name:"Move up"});
    assert((await move.boundingBox()).height >= 44);
    const original = await move.elementHandle();
    await press("contextmenu");
    await press("pointerup");
    // A compatibility mousedown must not move focus back into the body.
    assert(await row(4).evaluate(el => !el.dispatchEvent(
      new MouseEvent("mousedown",{bubbles:true,cancelable:true}))));
    assert(await menu.evaluate(el => el === document.activeElement));
    assert(await original.evaluate(el => el.isConnected),"Duplicate context menu rebuilt the commands");
    assert.equal(await selection(),"2");
    await tapCommand(move);
    assert.equal(await order(),"1,2,4,3,5,6,7,8,9,10,11,12,13");
    await assertDismissed(4,"Move up");
    const result = {tap:await selection(),cancellations,held:"Fields",moved:await order(),
      moveGrip:handle,rowHeight:sizes[1][1],disclosure:sizes[2],grip:sizes[3]};
    // Use the reordered projection (2, 4, 3), including its range anchor.
    const selected = () => body.locator('[aria-selected="true"]').evaluateAll(rows => rows.map(r => r.dataset.key));
    async function action(id,name,checkReveal = false) {
      const point = await position(id);
      const contact = {pointerType:"touch",pointerId:19,isPrimary:true,
        clientX:point.x,clientY:point.y,bubbles:true};
      if (checkReveal) await host.locator(".gl-row-menu").evaluate(panel => {
        // Pause on the opening task, even when a busy runner would miss the fade.
        const observer = new MutationObserver(() => {
          observer.disconnect();
          const reveal = panel.getAnimations().find(a => a.effect.target === panel);
          reveal.pause();
          reveal.currentTime = 130;
        });
        observer.observe(panel, {childList:true});
      });
      await row(id).dispatchEvent("pointerdown",contact);
      await menu.waitFor();
      await row(id).dispatchEvent("pointerup",contact);
      const item = menu.getByRole("menuitem",{name,exact:true});
      if (checkReveal) {
        assert.deepEqual(await item.evaluate(el => {
          const b = el.getBoundingClientRect();
          return [Number(getComputedStyle(el).opacity),
            document.elementFromPoint(b.x+b.width/2,b.y+b.height/2) === el];
        }), [0,true]);
        await item.tap();
        assert(await menu.isVisible());
        assert.deepEqual(await selected(), ["2"]);
        await menu.evaluate(panel => panel.getAnimations().find(a => a.effect.target === panel).play());
      }
      await tapCommand(item);
      await assertDismissed(id,name);
      return selected();
    }
    const add = await action(3,"Add to selection",browser.browserType().name() === "chromium");
    const remove = await action(3,"Remove from selection");
    const range = await action(2,"Select range");
    assert.deepEqual([add,remove,range],[["2","3"],["2"],["2","4","3"]]);
    assert.equal(await order(),result.moved);
    const field = page.locator("#position");
    assert.equal(await field.getAttribute("max"), "11");
    await page.getByRole("treegrid").press("Alt+ArrowDown");
    const shifted = await order();
    assert.equal(shifted, "1,5,2,4,3,6,7,8,9,10,11,12,13");
    assert.deepEqual(await action(4, "Move selection up"), range);
    assert.equal(await order(), result.moved);
    assert.equal(await field.inputValue(), "2");
    result.group = {shifted, restored: await order()};
    await row(2).tap({position:{x:106,y:12}});
    assert.deepEqual(await selected(),["2"]);
    result.selection = {add,remove,range};
    // Real browser input routing for scrolling and release, in addition to
    // deterministic DOM pointer cancellation on all engines.
    if (browser.browserType().name() === "chromium") {
      const cdp = await page.context().newCDPSession(page);
      const send = (type,point) => cdp.send("Input.dispatchTouchEvent",{type,touchPoints:point?[point]:[]});
      await host.evaluate(el => {
        window.touchMoves = [];
        el.addEventListener("tablemove", e => window.touchMoves.push(e.detail));
      });
      const requests = () => page.evaluate(() => window.touchMoves);
      const atGrip = async id => {
        const {x,y} = await grip(id).boundingBox();
        return {x:Math.round(x+22),y:Math.round(y+22)};
      };
      const line = host.locator(".gl-table-line");
      await disclosure.tap();
      const expanded = await order();
      const origin = await atGrip(1);
      const down = {...origin,y:origin.y+144}; // Below Cascade, past both children.
      for (const reason of ["touchCancel","second","Escape"]) {
        await send("touchStart",origin);
        await send("touchMove",down);
        await line.waitFor();
        if (reason === "second") {
          await cdp.send("Input.dispatchTouchEvent",{type:"touchStart",touchPoints:[
            {...down,id:0},{x:down.x-100,y:down.y,id:1}]});
        } else if (reason === "Escape") await page.keyboard.press("Escape");
        await send(reason === "touchCancel" ? reason : "touchEnd");
        assert(await line.isHidden());
        assert.equal(await selection(),"2");
        assert.equal(await order(),expanded);
        assert.deepEqual(await requests(),[]);
      }
      // A navigation command retires the preview before it can change
      // the order under the new keyboard cursor, even on a late lift.
      await send("touchStart",origin);
      await send("touchMove",down);
      await line.waitFor();
      await page.keyboard.press("Home");
      assert(await line.isHidden(),"Keyboard navigation left a live insertion marker");
      await send("touchEnd");
      assert.equal(await selection(),"1");
      assert.equal(await order(),expanded);
      assert.deepEqual(await requests(),[]);
      await row(2).tap({position:{x:106,y:12}});
      await body.evaluate(el => el.addEventListener("pointerdown",event => {
        if (event.pointerType === "pen") window.penId = event.pointerId;
      }));
      const pen = (type,point) => cdp.send("Input.dispatchMouseEvent",{type,...point,pointerType:"pen",
        force:type === "mouseReleased" ? 0 : .5,button:type === "mouseMoved" ? "none" : "left",
        buttons:type === "mouseReleased" ? 0 : 1,clickCount:type === "mouseMoved" ? 0 : 1});
      for (const reason of ["Escape","resize","barrel"]) {
        await pen("mousePressed",origin);
        await pen("mouseMoved",down);
        await line.waitFor();
        assert.equal(await selection(),"2","Pen grip changed selection during preview");
        if (reason === "resize") await page.evaluate(() => window.dispatchEvent(new Event("resize")));
        else if (reason === "barrel") {
          await body.evaluate(el => el.dispatchEvent(new PointerEvent("pointermove",
            {pointerId:window.penId,pointerType:"pen",buttons:3,bubbles:true})));
        } else await page.keyboard.press(reason);
        assert(await line.isHidden(),reason);
        await pen("mouseReleased",down);
        assert.equal(await order(),expanded);
        assert.deepEqual(await requests(),[]);
      }
      // A palm can land directly on a disclosure button. Chromium still
      // emits a click when only pointerdown was prevented.
      const toggle = await disclosure.boundingBox();
      const overButton = {x:Math.round(toggle.x+20),y:Math.round(toggle.y+20)};
      for (const late of [false,true]) {
        await pen("mousePressed",origin);
        await pen("mouseMoved",down);
        await line.waitFor();
        await send("touchStart",overButton);
        if (!late) await send("touchEnd");
        assert(await line.isVisible(),"An incidental touch interrupted the pen");
        await page.keyboard.press("Escape");
        await pen("mouseReleased",down);
        if (late) await send("touchEnd");
        assert.equal(await order(),expanded,"An incidental touch collapsed the branch");
        assert.deepEqual(await requests(),[]);
      }
      await disclosure.tap();
      assert.equal(await row(14).count(),0);
      await disclosure.tap();
      assert.equal(await order(),expanded);
      result.penDisclosure = {fingerFirst:true,penFirst:true,freshTap:true};
      // Drop one entire branch with the pen while a second finger rests
      // inside the table, then move the other row back ahead of the branch.
      await pen("mousePressed",origin);
      await pen("mouseMoved",down);
      await line.waitFor();
      await send("touchStart",await position(4));
      assert(await line.isVisible());
      await pen("mouseReleased",down);
      await send("touchEnd");
      const penOrder = await order();
      assert.equal(penOrder,"2,1,14,15,4,3,5,6,7,8,9,10,11,12,13");
      assert.equal(await selection(),"2");
      await pen("mousePressed",await atGrip(2));
      await pen("mouseMoved",{...origin,y:origin.y+57});
      await pen("mouseReleased",{...origin,y:origin.y+57});
      assert.equal(await order(),expanded);
      const penMoves = await page.evaluate(() => window.touchMoves.splice(0));
      assert.deepEqual(penMoves,[{row:"1",parent:null,before:"4"},{row:"2",parent:null,before:"4"}]);
      // A hold scrolls the original grip out of the DOM. The viewport still
      // owns the gesture, and cancellation must restore the scroll position.
      const box = await body.boundingBox();
      await send("touchStart",origin);
      await send("touchMove",{x:origin.x,y:Math.floor(box.y+box.height-3)});
      await row(1).waitFor({state:"detached"});
      await send("touchCancel");
      await row(1).waitFor();
      assert.equal(await body.evaluate(el => el.scrollTop),0);
      assert.deepEqual(await requests(),[]);
      await send("touchStart",origin);
      await send("touchMove",down);
      assert.equal(await order(),expanded);
      await send("touchEnd");
      const branch = await order();
      assert.equal(branch,"2,1,14,15,4,3,5,6,7,8,9,10,11,12,13");
      assert.equal(await selection(),"2");
      await send("touchStart",await atGrip(2));
      // Settle over the gap before lifting. Chromium can suppress the
      // next native button click after a single high-velocity swipe.
      await send("touchMove",{...origin,y:origin.y+56});
      await send("touchMove",{...origin,y:origin.y+57});
      await send("touchEnd");
      assert.equal(await order(),expanded);
      const moves = await requests();
      assert.deepEqual(moves,[{row:"1",parent:null,before:"4"},{row:"2",parent:null,before:"4"}]);
      result.drag = {branch,moves,cancelled:["touchCancel","second","Escape","afterUnmount","Home"],
        penCancelled:["Escape","resize","barrel"],penOrder,penMoves};
      await disclosure.tap();
      assert.equal(await order(),result.moved);
      const start = await position(7);
      await send("touchStart",start);
      for (const dy of [15,35,65,96,128,160,202,247,294,337]) await send("touchMove",{...start,y:start.y-dy});
      await send("touchEnd");
      await page.waitForFunction(() => document.querySelector(".gl-table-body").scrollTop > 20);
      assert.equal(await selection(),"2");
      assert.equal(await order(),result.moved);
      await page.waitForFunction(() => {
        const el = document.querySelector(".gl-table-body");
        return el.scrollTop >= el.scrollHeight-el.clientHeight-1;
      });
      await send("touchStart",await position(9));
      await menu.waitFor();
      await send("touchEnd");
      assert.equal(await menu.getAttribute("aria-label"),"Orbit");
      assert.equal(await selection(),"2");
      await tapCommand(menu.getByRole("menuitem",{name:"Move down"}));
      assert.equal(await order(),"1,2,4,3,5,6,7,8,10,9,11,12,13");
      result.emulated = {scrolled:true,hold:"Orbit",moved:await order()};
      // Simulate attaching and removing a touchscreen while navigating with
      // the keyboard. A new density must not drop the active descendant.
      const grid = page.getByRole("treegrid");
      await grid.press("Home");
      await grid.press("PageDown");
      assert.equal(await selection(),"8");
      const sizes = [];
      for (const enabled of [false,true]) {
        await cdp.send("Emulation.setTouchEmulationEnabled",{enabled,maxTouchPoints:5});
        const height = enabled ? 44 : 24;
        await page.waitForFunction(h => document.querySelector(".gl-table-row").offsetHeight === h,height);
        const state = await grid.evaluate(el => {
          const active = document.getElementById(el.getAttribute("aria-activedescendant"));
          return [document.activeElement === el,active?.dataset.key,active?.offsetHeight];
        });
        assert.deepEqual(state,[true,"8",height]);
        assert.equal(await grip(8).isVisible(),enabled);
        assert.equal(await selection(),"8");
        sizes.push(state[2]);
      }
      result.emulated.keyboardRowHeights = sizes;

      // Select in reverse order, then drag a non-adjacent pair. The one
      // callback must follow source order and preserve the cursor.
      await page.locator("#reset").tap();
      await page.locator("#manual").tap();
      await row(4).tap({position:{x:106,y:12}});
      assert.deepEqual(await action(2, "Add to selection"), ["2", "4"]);
      assert.equal(await field.inputValue(), "");
      await page.evaluate(() => { window.touchMoves.length = 0; });
      await grip(2).scrollIntoViewIfNeeded();
      const point = await atGrip(2), target = await atGrip(5);
      for (const end of ["touchCancel", "touchEnd"]) {
        await send("touchStart", point);
        await send("touchMove", {...target,y:target.y+10});
        await line.waitFor();
        assert.equal(await order(), initial);
        await send(end);
        if (end === "touchCancel") {
          assert.deepEqual(await requests(), []);
          assert.deepEqual(await selected(), ["2","4"]);
        }
      }
      assert.deepEqual(await requests(), [{rows:["2","4"],parent:null,before:"6"}]);
      assert.equal(await order(), "1,3,5,2,4,6,7,8,9,10,11,12,13");
      assert.equal(await selection(), "2");
      assert.equal(await field.inputValue(), "4");
      result.group.drag = {request:(await requests())[0], order:await order()};
    }
    assert.deepEqual(errors,[]);
    return result;
  } finally { await page.close(); }
}
