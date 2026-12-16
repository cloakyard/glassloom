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
    const row = id => body.locator('[data-key="'+id+'"]');
    const menu = page.getByRole("menu");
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
    await page.locator("#manual").tap();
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
    await move.tap();
    assert.equal(await order(),"1,2,4,3,5,6,7,8,9,10,11,12,13");
    assert(await menu.isHidden());
    const result = {tap:await selection(),cancellations,held:"Fields",moved:await order(),
      rowHeight:sizes[1][1],disclosure:sizes[2],grip:sizes[3]};
    // Real browser input routing for scrolling and release, in addition to
    // deterministic DOM pointer cancellation on all engines.
    if (browser.browserType().name() === "chromium") {
      const cdp = await page.context().newCDPSession(page);
      const send = (type,point) => cdp.send("Input.dispatchTouchEvent",{type,touchPoints:point?[point]:[]});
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
      await menu.getByRole("menuitem",{name:"Move down"}).tap();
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
        assert.equal(await selection(),"8");
        sizes.push(state[2]);
      }
      result.emulated.keyboardRowHeights = sizes;
    }
    assert.deepEqual(errors,[]);
    return result;
  } finally { await page.close(); }
}
