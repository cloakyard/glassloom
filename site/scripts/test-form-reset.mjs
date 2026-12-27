import assert from "node:assert/strict";

// Native reset buttons can run a microtask checkpoint before restoring
// field defaults. A direct form.reset() alone misses the stale faces.
export async function checkFormReset(page,src) {
  const fixture = await page.evaluateHandle(async src=>{
    const {mountSwitch,mountMediaSlider,mountStepper} = await import(src);
    const host = document.createElement("div");
    host.style.cssText = "position:fixed;top:0;left:0;z-index:99999;width:320px";
    host.innerHTML = '<form><button type="reset">Reset</button></form>'+
      '<form id="reset-external"><button type="reset">Reset external</button></form>';
    const [local,external] = host.children;
    const panel = document.createElement("div");
    panel.innerHTML = '<span><input type="checkbox" role="switch"></span>'+
      '<div><input type="range" value="0"></div><input type="number" min="0" max="1" value="0">'+
      '<span><button type="button">−</button><button type="button">+</button></span>';
    const [box,range,number] = panel.querySelectorAll("input");
    const [minus,plus] = panel.querySelectorAll("button");
    const spring = {duration:0};
    // These two can mount before insertion into their containing form.
    const toggle = mountSwitch(box,{spring});
    const step = mountStepper(number,{decrement:minus,increment:plus});
    local.append(panel);
    document.body.append(host);
    const slider = mountMediaSlider(range,{spring});
    const changes = [];
    panel.onchange = e=>changes.push(e.target.type);
    return {
      fill(outside,veto) {
        const form = outside ? external : local;
        if (outside) for (const field of [box,number,range]) field.setAttribute("form",form.id);
        if (veto) form.addEventListener("reset",e=>e.preventDefault(),{once:true});
        box.click();
        plus.click();
        slider.setValue(100);
        changes.length = 0;
        const b = form.firstElementChild.getBoundingClientRect();
        return [b.left+b.width/2,b.top+b.height/2];
      },
      async read() {
        await new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(resolve)));
        return [box.checked,toggle.rail.hasAttribute("data-gl-on"),range.value,
          slider.rail.style.getPropertyValue("--gl-end-fill"),number.value,
          minus.ariaDisabled,plus.ariaDisabled,changes.splice(0)];
      },
      handoff() {
        external.reset();
        for (const [button,field] of [[box,box],[plus,number]]) {
          const b = button.getBoundingClientRect();
          const send = type=>button.dispatchEvent(new PointerEvent(type,{bubbles:true,
            pointerId:7,pointerType:"touch",isPrimary:true,cancelable:true,
            clientX:b.left+b.width/2,clientY:b.top+b.height/2}));
          const press = interrupt=>{
            send("pointerdown");
            interrupt();
            send("pointerup");
          };
          press(()=>external.reset());
          press(()=>{ field.removeAttribute("form"); field.setAttribute("form",external.id); });
          press(()=>{ external.id = "reset-moved"; });
          external.id = "reset-external";
          if (changes.length) throw Error("Old press edited the new form");
          // An unrelated reset must not steal a new press.
          press(()=>local.reset());
          if (changes.splice(0).join()!==field.type) throw Error("Lost fresh "+field.type+" press");
        }
      },
      destroy() { slider.destroy(); step.destroy(); toggle.destroy(); host.remove(); },
    };
  },src);
  const empty = [false,false,"0","0%","0","true","false",[]];
  const full = [true,true,"100","100%","1","false","true",[]];
  const read = ()=>fixture.evaluate(f=>f.read());
  try {
    for (const input of ["mouse","key","touch","veto"]) {
      const point = await fixture.evaluate((f,input)=>f.fill(input!=="mouse",input==="veto"),input);
      assert.deepEqual(await read(),full);
      if (input==="key") {
        await page.locator("#reset-external button").focus();
        await page.keyboard.press("Enter");
      } else if (input==="touch") await page.touchscreen.tap(...point);
      else await page.mouse.click(...point);
      assert.deepEqual(await read(),input==="veto" ? full : empty,input+" reset desynchronized the controls");
    }
    await fixture.evaluate(f=>f.handoff());
  } finally {
    await fixture.evaluate(f=>f.destroy());
    await fixture.dispose();
  }
}
