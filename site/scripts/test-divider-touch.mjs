import assert from "node:assert/strict";

const value = async divider => Number(await divider.getAttribute("aria-valuenow"));

// Dispatch exact interruptions in each engine. The actual hit target, implicit
// scrolling and pointer capture are checked separately through browser input.
async function drag(divider,dx,dy,finish = "release",pointerType = "touch") {
  return divider.evaluate((el,{dx,dy,finish,pointerType}) => {
    const box = el.getBoundingClientRect();
    const point = (type,x,y,extra = {}) => el.dispatchEvent(new PointerEvent(type,{
      bubbles:true,cancelable:true,isPrimary:true,pointerType,pointerId:47,
      clientX:box.left+box.width/2+x,clientY:box.top+box.height/2+y,...extra,
    }));
    const size = () => Number(el.getAttribute("aria-valuenow"));
    point("pointerdown",0,0,{buttons:1});
    point("pointermove",dx,dy,{buttons:1});
    const preview = size();
    if (finish === "second") point("pointerdown",12,12,{isPrimary:false,pointerId:48});
    if (finish === "escape") el.dispatchEvent(new KeyboardEvent("keydown",{key:"Escape",bubbles:true,cancelable:true}));
    if (finish === "key") el.dispatchEvent(new KeyboardEvent("keydown",{key:"ArrowLeft",bubbles:true,cancelable:true}));
    if (finish === "chord") point("pointermove",dx,dy,{button:0,buttons:2});
    if (finish === "lost") point("lostpointercapture",dx,dy);
    if (finish === "cancel") point("pointercancel",dx,dy);
    if (finish === "blur") el.blur();
    if (finish === "resize") window.dispatchEvent(new Event("resize"));
    if (finish === "reverse") point("pointermove",0,0);
    point("pointerup",finish === "reverse" ? 0 : dx,finish === "reverse" ? 0 : dy);
    return [preview,size(),el.hasAttribute("data-dragging")];
  },{dx,dy,finish,pointerType});
}

async function screen(page,columns,rows) {
  const session = await page.context().newCDPSession(page);
  const send = (type,...touchPoints) => session.send("Input.dispatchTouchEvent",{type,touchPoints});
  async function grip(separator,dx,dy) {
    await separator.evaluate(el => el.scrollIntoView({block:"center"}));
    const r = await separator.boundingBox();
    const x = Math.round(r.x+r.width/2)+dx, y = Math.round(r.y+r.height/2)+dy;
    assert(await separator.evaluate((node,p) => document.elementFromPoint(p.x,p.y) === node,{x,y}));
    return (deltaX,deltaY,id=1) => ({x:x+deltaX,y:y+deltaY,id});
  }
  try {
    const start = await value(columns);
    const at = await grip(columns,19,0);
    for (const finish of ["cancel","second","release"]) {
      await send("touchStart",at(0,0));
      await send("touchMove",at(-50,0));
      assert.equal(await value(columns),start-50);
      if (finish === "second") await send("touchStart",at(-50,0),at(35,50,2));
      await send(finish === "cancel" ? "touchCancel" : "touchEnd");
      assert.equal(await value(columns),finish === "release" ? start-50 : start);
    }
    const row = await grip(rows,0,-19);
    await send("touchStart",row(0,0));
    await send("touchMove",row(0,32));
    await send("touchEnd");
    assert.equal(await value(rows),328);
    const scroll = await grip(columns,0,0);
    const top = await page.evaluate(() => scrollY);
    await send("touchStart",scroll(0,0));
    for (const dy of [-20,-53,-110]) await send("touchMove",scroll(2,dy));
    await send("touchEnd");
    await page.waitForFunction(y => scrollY > y+20,top);
    assert.equal(await value(columns),start-50);
    return {gripOffset:19,columns:start-50,rows:328,pageScroll:true};
  } finally { await session.detach(); }
}

export async function checkDividers(page,chromium) {
  const visit = name => page.goto(new URL("/showcase/"+name+"/",process.env.SITE_URL || "http://localhost:4321").href);
  const separator = name => page.getByRole("separator",{name});
  await page.setViewportSize({width:940,height:844});
  await visit("splits");
  const columns = separator("View list width"), rows = separator("Preview height");
  const status = page.locator("#status");
  await page.locator("#note").fill("Keep this draft");
  const original = await status.innerText();
  const cancelled = ["second","escape","lost","cancel","blur","resize","reverse"];
  for (const finish of cancelled) {
    assert.deepEqual(await drag(columns,55,4,finish),[251,196,false],finish);
    assert.equal(await status.innerText(),original);
  }
  // A real mouse holds capture outside the divider. A key takes over
  // from the committed width, and the old pointer cannot overwrite it.
  await columns.scrollIntoViewIfNeeded();
  const box = await columns.boundingBox();
  const x = Math.round(box.x + box.width/2), y = Math.round(box.y + box.height/2);
  await page.mouse.move(x,y);
  await page.mouse.down();
  await page.mouse.move(x+40,y);
  assert.equal(await value(columns),236);
  await page.keyboard.press("ArrowRight");
  await page.mouse.move(x+65,y);
  await page.mouse.up();
  assert.equal(await value(columns),204);
  assert.equal(await status.innerText(),"View list width 204 pixels.");
  assert(await columns.evaluate(el => el === document.activeElement && !el.hasAttribute("data-dragging")));
  await page.mouse.move(x+8,y);
  await page.mouse.down();
  await page.mouse.move(x,y);
  await page.mouse.up();
  assert.equal(await value(columns),196);
  assert.deepEqual(await drag(columns,42,0,"chord","mouse"),[238,196,false]);
  assert.equal(await status.innerText(),"View list width 196 pixels.");
  assert.deepEqual(await drag(columns,4,1),[196,196,false]);
  assert.deepEqual(await drag(columns,20,68),[196,196,false]);
  assert.deepEqual(await drag(rows,1,-34),[262,262,false]);
  await page.locator("#mirror").tap();
  assert.deepEqual(await drag(columns,39,2),[157,157,false]);
  assert.equal(await status.innerText(),"View list width 157 pixels.");
  await columns.press("ArrowLeft");
  assert.equal(await value(columns),165);
  assert.deepEqual(await drag(columns,-30,0,"key"),[195,173,false]);
  assert.equal(await status.innerText(),"View list width 173 pixels.");
  assert.deepEqual(await drag(columns,-30,0,"key","pen"),[203,181,false]);
  assert.equal(await status.innerText(),"View list width 181 pixels.");
  assert.equal(await page.locator("#note").inputValue(),"Keep this draft");

  await visit("scroll-bars");
  assert((await page.locator("#style").boundingBox()).height >= 44, "Edge picker touch target");
  await page.locator("#details").tap();
  const inspector = separator("Resize inspector");
  assert.deepEqual(await drag(inspector,-44,0,"escape"),[244,200,false]);
  assert(await page.locator("#panel").isVisible());
  assert.deepEqual(await drag(inspector,-44,0),[244,244,false]);
  await page.locator("#rtl").tap();
  assert.deepEqual(await drag(inspector,-20,0),[224,224,false]);
  await page.locator("#done").tap();
  await page.locator("#details").tap();
  assert.equal(await value(inspector),224);
  await page.evaluate(() => { document.documentElement.style.fontSize = "32px"; });
  for (const button of ["details","top"]) {
    assert(await page.locator("#"+button).evaluate(el => {
      const bar = el.parentElement.getBoundingClientRect(), box = el.getBoundingClientRect();
      return box.top >= bar.top && box.bottom <= bar.bottom;
    }), button + " clipped at 200% text size");
  }

  await visit("table");
  const widths = () => page.getByRole("columnheader").evaluateAll(nodes => nodes.map(n => n.offsetWidth));
  const grip = separator("Resize Title");
  const initial = await widths();
  assert.deepEqual(await drag(grip,38,0,"second"),[280,242,false]);
  assert.deepEqual(await widths(),initial);
  assert.deepEqual(await drag(grip,-36,0),[206,206,false]);
  assert.deepEqual(await widths(),[206,172,145]);
  assert.equal(await page.locator("#summary").innerText(),"0 selected · By title ↑");
  const result = {cancelled,mirroredColumn:165,handedToKey:173,penToKey:181,inspector:224,table:await widths()};
  if (chromium) {
    await page.setViewportSize({width:390,height:750});
    await visit("splits");
    await columns.waitFor();
    result.screen = await screen(page,columns,rows);
  }
  return result;
}
