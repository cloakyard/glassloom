import assert from "node:assert/strict";

// Test lifecycle changes through the built package. Removing a host or changing
// its available dates mid-gesture must not commit a preview on late release.
export async function checkTouchConsumer(page,src) {
  const result = await page.evaluate(async src => {
    const {mountTouchSlider,mountDatePicker,mountColorPicker} = await import(src);
    const host = document.body.appendChild(document.createElement("div"));
    host.style.cssText = "position:fixed;inset:0 auto auto 0;z-index:50;width:320px";
    const volume = host.appendChild(document.createElement("input"));
    volume.type = "range";
    volume.style.cssText = "width:240px;touch-action:manipulation";
    const changes = [];
    volume.oninput = () => changes.push(volume.valueAsNumber);
    volume.onchange = () => changes.push("committed");
    const slider = mountTouchSlider(volume);
    function contact(el) {
      const {x,y,height,width} = el.getBoundingClientRect();
      return (type,at) => el.dispatchEvent(new PointerEvent(type,{bubbles:true,cancelable:true,
        pointerType:"touch",pointerId:4,isPrimary:true,clientX:x+width*at,clientY:y+height/2}));
    }
    const press = contact(volume);
    press("pointerdown",.5);
    press("pointermove",1);
    slider.setValue(35);
    press("pointerup",1);
    const replaced = volume.valueAsNumber;
    // Both an unreported final move and a tap can synchronously revoke
    // ownership. A late change here would overwrite the host's commit.
    const release = [];
    for (const x of [.5,1]) {
      volume.addEventListener("input", () => slider.setValue(35), {once:true});
      press("pointerdown",x);
      press("pointerup",1);
      release.push(volume.valueAsNumber);
    }
    press("pointerdown",.5);
    press("pointermove",1);
    slider.destroy();
    press("pointerup",1);
    slider.setValue(90);
    const detached = volume.valueAsNumber;
    const action = volume.style.touchAction;
    volume.remove();

    // The last pointer position can produce the first input. A dialog can
    // close, move focus or reject that input before the slider sends change.
    const interrupted = {};
    for (const action of ["cancel","blur","remove","destroy"]) {
      const input = host.appendChild(document.createElement("input"));
      input.type = "range";
      input.style.width = "240px";
      const control = mountTouchSlider(input);
      const events = interrupted[action] = [];
      input.oninput = () => events.push(input.valueAsNumber);
      input.onchange = () => events.push("committed");
      const pointer = contact(input);
      for (const x of [.5,1]) {
        input.addEventListener("input", () => {
          if (action === "blur" || action === "remove") input[action]();
          else control[action]();
        }, {once:true});
        pointer("pointerdown",x);
        pointer("pointerup",1);
        if (action === "remove") host.append(input);
        if (action === "destroy") break;
      }
      control.destroy();
      input.remove();
    }

    // An external reset may arrive while the user is previewing a color.
    // Closing the dialog blurs the active channel before the close callback.
    const opener = host.appendChild(document.createElement("button"));
    opener.textContent = "Edit tint";
    const colors = [];
    const picker = mountColorPicker({opener,label:"Tint",value:[128,20,40,255],
      onChange:color => colors.push(color),onCommit:() => colors.push("committed")});
    picker.open();
    const panel = document.getElementById(opener.getAttribute("aria-controls"));
    const red = panel.querySelector("input");
    const tint = contact(red);
    tint("pointerdown",.5);
    tint("pointermove",1);
    picker.setValue([25,50,75,100]);
    tint("pointerup",1);
    const returned = !panel.open && document.activeElement === opener;
    picker.open();
    const reopened = Array.from(panel.querySelectorAll("input"),el => el.valueAsNumber);
    picker.cancel();
    picker.destroy();
    opener.remove();

    const calendar = mountDatePicker(host,{label:"Date",value:"2024-01-31",
      onChange:date => changes.push(date)});
    const swipe = contact(host.querySelector(".gl-calendar-days"));
    swipe("pointerdown",.9);
    swipe("pointermove",.2);
    calendar.update({value:"2024-05-22"});
    swipe("pointerup",.2);
    const refreshed = calendar.cursor;
    calendar.update({swipe:false});
    swipe("pointerdown",.8);
    swipe("pointerup",.1);
    const locked = calendar.cursor;
    calendar.update({swipe:true});
    swipe("pointerdown",.8);
    swipe("pointerup",.1);
    const resumed = calendar.cursor;
    calendar.destroy();
    host.remove();
    return {changes,replaced,release,detached,action,interrupted,colors,returned,reopened,refreshed,locked,resumed};
  },src);
  assert.deepEqual(result,{changes:[100,100,100,100,35],replaced:35,release:[35,35],detached:35,action:"manipulation",
    interrupted:{cancel:[100,50,100,50],blur:[100,50,100,50],remove:[100,50,100,50],destroy:[100,50]},
    colors:[[255,20,40,255]],returned:true,reopened:[25,50,75,100],refreshed:"2024-05-22",
    locked:"2024-05-22",resumed:"2024-06-22"});
  return result;
}

// Exercise the packaged range against a moving panel, including an input
// callback that changes layout after the very last pointer sample.
export async function checkSliderTracking(page,src) {
  const result = await page.evaluate(async src => {
    const {mountTouchSlider} = await import(src);
    const host = document.body.appendChild(document.createElement("form"));
    host.style.cssText = "position:fixed;top:0;left:0;width:216px;z-index:50";
    function range(mode = "horizontal-tb",dir = "ltr") {
      const field = host.appendChild(document.createElement("input"));
      field.type = "range";
      field.defaultValue = "50";
      field.dir = dir;
      field.style.cssText = "display:block;margin:0;inline-size:216px;block-size:44px;touch-action:manipulation";
      field.style.writingMode = mode;
      const slider = mountTouchSlider(field);
      const events = [];
      field.oninput = () => events.push(field.valueAsNumber);
      field.onchange = () => events.push("change");
      const {x,y} = field.getBoundingClientRect();
      function send(type,along,across = 22,pointerType = "touch") {
        const [dx,dy] = mode === "horizontal-tb" ? [along,across] : [across,along];
        field.dispatchEvent(new PointerEvent(type,{bubbles:true,cancelable:true,pointerType,
          pointerId:5,isPrimary:true,clientX:x+dx,clientY:y+dy}));
      }
      function finish() {
        slider.destroy();
        const restored = field.style.touchAction;
        field.remove();
        if (restored !== "manipulation") throw new Error("Slider did not restore touch-action");
        return events;
      }
      return {field,slider,send,finish};
    }
    const grip = {};
    for (const [name,at,end] of [["tap",114,114],["jitter",112,115],["upper",114,216],["lower",102,0]]) {
      const {field,send,finish} = range();
      field.step = "any";
      send("pointerdown",at);
      send("pointerup",end);
      grip[name] = finish();
    }
    const interrupted = {};
    for (const [name,change] of Object.entries({
      width:f => f.style.width = "120px", origin:f => f.style.marginLeft = "16px",
      direction:f => f.dir = "rtl", step:f => f.step = "5", limit:f => f.max = "200",
      writing:f => f.style.writingMode = "vertical-rl",
    })) {
      const {field,send,finish} = range();
      send("pointerdown",108);
      send("pointermove",158);
      change(field);
      send("pointerup",208);
      interrupted[name] = finish();
    }
    const last = range();
    last.field.addEventListener("input",() => last.field.style.width = "120px",{once:true});
    last.send("pointerdown",108);
    last.send("pointerup",158);
    interrupted.finalInput = last.finish();

    const reset = range();
    reset.slider.setValue(25);
    reset.send("pointerdown",58);
    reset.send("pointermove",108);
    host.reset(); // The reset value and last preview are identical.
    reset.send("pointerup",208);
    const afterReset = reset.field.valueAsNumber;
    reset.send("pointerdown",108);
    reset.send("pointerup",158);
    const recovery = reset.finish();

    const vertical = {};
    for (const [mode,dir,device] of [["vertical-lr","rtl","touch"],["vertical-rl","ltr","pen"]]) {
      const {field,send,finish} = range(mode,dir);
      const pan = field.style.touchAction;
      send("pointerdown",108,22,device);
      send("pointermove",58,22,device);
      send("pointerup",8,22,device);
      // A perpendicular touch swipe belongs to the surrounding page.
      send("pointerdown",108);
      send("pointermove",112,90);
      send("pointerup",178,100);
      vertical[mode] = {pan,events:finish()};
    }
    host.remove();
    return {grip,interrupted,afterReset,recovery,vertical};
  },src);
  assert.deepEqual(result.grip,{tap:[],jitter:[],upper:[100,"change"],lower:[0,"change"]});
  for (const [name,events] of Object.entries(result.interrupted)) assert.deepEqual(events,[75,50],name);
  assert.equal(result.afterReset,50);
  assert.deepEqual(result.recovery,[50,75,"change"]);
  assert.deepEqual(result.vertical,{
    "vertical-lr":{pan:"pan-x pinch-zoom",events:[75,100,"change"]},
    "vertical-rl":{pan:"pan-x pinch-zoom",events:[25,0,"change"]},
  });
  return result;
}

// Use trusted browser input as well as the synthetic interruption cases.
// Sample a strip of the panel clear of the thumb, readout and focus ring.
export async function checkGlassFader(page,expected,gpu) {
  await page.getByRole("link",{name:"Try the glass fader"}).click();
  await page.getByText(expected,{exact:true}).waitFor();
  const slider = page.getByRole("slider",{name:"Glass strength"});
  assert.equal(await slider.getAttribute("aria-valuetext"),"50% Regular");
  await slider.press("ArrowUp");
  assert.equal(await slider.inputValue(),"51");
  await slider.press("ArrowDown");
  assert.equal(await slider.inputValue(),"50");
  const {x,y,width,height} = await slider.boundingBox();
  assert(height > width && width >= 44);
  if (gpu) {
    const session = await page.context().newCDPSession(page);
    await slider.evaluate(field => {
      window.commits = [];
      field.addEventListener("change",() => window.commits.push(field.valueAsNumber));
    });
    try {
      for (const [type,at] of [["touchStart",height/2],["touchMove",height/4],["touchMove",2],["touchEnd",0]]) {
        const touchPoints = type === "touchEnd" ? [] : [{x:x+width/2,y:y+at}];
        await session.send("Input.dispatchTouchEvent",{type,touchPoints});
      }
    } finally {
      await session.detach();
    }
    assert.deepEqual(await page.evaluate(() => window.commits),[100]);
  } else {
    await slider.click({position:{x:width/2,y:2}});
  }
  assert.equal(await slider.getAttribute("aria-valuetext"),"100% Frosted");
  const panel = await page.locator("label").boundingBox();
  const clip = {x:panel.x+12,y,width:28,height};
  const frosted = gpu && await page.screenshot({clip});
  // Vertical RTL ranges use opposite Home/End conventions on WebKit.
  // Keep native key handling and exercise the same two stops everywhere.
  await slider.click({position:{x:width/2,y:height-2}});
  assert.equal(await slider.getAttribute("aria-valuetext"),"0% Clear");
  assert.equal(await page.locator("output").textContent(),"0%");
  if (gpu) {
    const clear = await page.screenshot({clip});
    assert(!clear.equals(frosted),"Changing the material should redraw the glass under the controls");
  }
  await page.getByRole("link",{name:"Back to Volume"}).click();
  await page.getByRole("slider",{name:"Volume"}).waitFor();
  return {keys:["ArrowUp","ArrowDown"],frosted:gpu ? "touch" : "click",clear:"click",comparedPixels:gpu};
}
