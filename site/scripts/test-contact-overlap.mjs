import assert from "node:assert/strict";

// A binding can close a settings row synchronously. A compatibility click
// must not hit the action it exposed, or commit a range a second time.
async function checkReplacement(page,src) {
  const cases = [["switch"],["picker"],["slider"],["retained-slider"]];
  if (page.context().browser().browserType().name()==="chromium")
    cases.push(["switch",true],["picker",true]);
  for (const [kind,handoff] of cases) {
    const fixture = await page.evaluateHandle(async ({src,kind})=>{
      const {mountSwitch,mountPicker,mountTouchSlider} = await import(src);
      const host = document.body.appendChild(document.createElement("div"));
      host.style.cssText = "position:fixed;top:40px;left:40px;width:260px;height:60px;z-index:99999";
      host.innerHTML = '<button style="position:absolute;inset:0">Next</button><div style="position:relative"></div>';
      const [next,row] = host.children, edits = [];
      next.onclick = ()=>edits.push("next");
      let control;
      const close = value=>{
        edits.push(value);
        if (edits.length!==1) return;
        control.destroy();
        if (kind!=="retained-slider") row.remove();
      };
      if (kind==="picker") {
        row.innerHTML = '<div class="gl-segmented" role="radiogroup">'+
          '<button role="radio">First</button><button role="radio">Second</button></div>';
        control = mountPicker(row.firstChild,close);
        control.update(0);
      } else if (kind==="switch") {
        row.innerHTML = '<span><input type="checkbox" role="switch"></span>';
        const field = row.querySelector("input");
        control = mountSwitch(field);
        field.onchange = ()=>close(field.checked);
      } else {
        row.innerHTML = '<input type="range" value="10" style="width:240px;height:44px">';
        const field = row.firstChild;
        control = mountTouchSlider(field);
        field.onchange = ()=>close(field.valueAsNumber);
      }
      const field = row.querySelector("input") ?? row.firstChild;
      const b = field.getBoundingClientRect();
      return {host,next,field,edits,point:[b.left+b.width*.75,b.top+b.height/2]};
    },{src,kind});
    try {
      const point = await fixture.evaluate(f=>f.point);
      if (handoff) {
        // Cancel the press, then select with the keyboard before lifting.
        const session = await page.context().newCDPSession(page);
        try {
          const [x,y] = point;
          await session.send("Input.dispatchTouchEvent",{type:"touchStart",touchPoints:[{x,y}]});
          await page.keyboard.press("Escape");
          if (kind==="picker") await page.keyboard.press("ArrowRight");
          else await fixture.evaluate(f=>f.field.focus());
          await page.keyboard.press("Space");
          assert.equal(await fixture.evaluate(f=>f.edits.length),1,"Keyboard selection waits for a stale finger");
          await session.send("Input.dispatchTouchEvent",{type:"touchEnd",touchPoints:[]});
        } finally { await session.detach(); }
      } else await page.touchscreen.tap(...point);
      const read = ()=>fixture.evaluate(f=>f.edits.splice(0));
      const edits = await read();
      assert.equal(edits.length,1,kind+(handoff ? " handoff" : " tap")+" must commit once");
      if (kind==="switch") assert.equal(edits[0],true);
      else if (kind==="picker") assert.equal(edits[0],1);
      else assert(edits[0]>70 && edits[0]<85);
      if (kind==="retained-slider") {
        await fixture.evaluate(f=>f.field.focus());
        await page.keyboard.press("ArrowRight");
        assert.deepEqual(await read(),[edits[0]+1],"Native keyboard edit lost after teardown");
      } else {
        await page.touchscreen.tap(...point);
        await fixture.evaluate(f=>f.next.focus());
        await page.keyboard.press("Space");
        assert.deepEqual(await read(),["next","next"],kind+" blocked a fresh tap or key");
      }
    } finally {
      await fixture.evaluate(f=>f.host.remove());
      await fixture.dispose();
    }
  }
}

// A new primary pointer can arrive before the previous one has lifted.
// The switch uses the native mouse click. The stepper advances on down.
export async function checkContactOverlap(page,src) {
  await checkReplacement(page,src);
  const fixture = await page.evaluateHandle(async src=>{
    const {mountSwitch,mountStepper} = await import(src);
    const host = document.body.appendChild(document.createElement("div"));
    host.style.cssText = "position:fixed;top:12px;left:12px;width:380px;z-index:99999";
    host.innerHTML = '<span><input type="checkbox" role="switch"></span><input type="number" value="5">'+
      '<span><button type="button">−</button><button type="button">+</button></span>';
    const [field,number] = host.querySelectorAll("input");
    const [minus,plus] = host.querySelectorAll("button");
    const toggle = mountSwitch(field,{spring:{duration:0}});
    const step = mountStepper(number,{decrement:minus,increment:plus,repeatDelay:10000});
    const edits = [];
    host.onchange = e=>edits.push(e.target===field ? field.checked : number.valueAsNumber);
    return {controls:[field,plus],number,edits,destroy() { toggle.destroy(); step.destroy(); host.remove(); }};
  },src);
  try {
    // Deliver actual mouse and touch events on the same element. Chromium
    // sends a compatibility click even after a cancelled touch pointerdown.
    if (page.context().browser().browserType().name()==="chromium") {
      const session = await page.context().newCDPSession(page);
      try {
        for (const i of [0,1]) {
          const point = await fixture.evaluate(({controls},i)=>{
            const b = controls[i].getBoundingClientRect();
            return {x:b.left+b.width/2,y:b.top+b.height/2};
          },i);
          await page.mouse.move(point.x,point.y);
          await session.send("Input.dispatchTouchEvent",{type:"touchStart",touchPoints:[point]});
          await page.mouse.click(point.x,point.y);
          await session.send("Input.dispatchTouchEvent",{type:"touchEnd",touchPoints:[]});
          assert.deepEqual(await fixture.evaluate(f=>f.edits.splice(0)),[i ? 6 : true]);
        }
      } finally { await session.detach(); }
    }
    await fixture.evaluate(({controls,edits})=>{
      for (const el of controls) for (const source of ["touch","pen"]) for (const order of ["late","lost","queued"]) {
        const b = el.getBoundingClientRect();
        const send = (pointerType,type)=>el.dispatchEvent(new PointerEvent(type,{
          pointerType,pointerId:pointerType==="mouse" ? 1 : 8,isPrimary:true,bubbles:true,cancelable:true,
          clientX:b.left+b.width/2,clientY:b.top+b.height/2,
        }));
        const lift = pointerType=>{
          send(pointerType,"pointerup");
          // Compatibility clicks need not carry a pointer ID.
          el.dispatchEvent(new MouseEvent("click",{bubbles:true,cancelable:true,detail:1}));
        };
        send(source,"pointerdown");
        if (order==="lost") send(source,"lostpointercapture");
        send("mouse","pointerdown");
        if (order==="lost") lift(source);
        if (order==="queued") send(source,"pointerup");
        lift("mouse");
        if (order==="late") lift(source);
        if (edits.splice(0).length!==1) throw Error("Overlapping "+source+" activation on "+order);
        if (order==="queued") {
          // An ordinary activation can precede delivery of the old click.
          el.click();
          if (edits.splice(0).length!==1) throw Error("Lost assistive activation");
          el.dispatchEvent(new PointerEvent("click",{pointerType:source,pointerId:8,
            detail:1,bubbles:true,cancelable:true}));
          if (edits.length) throw Error("Stale "+source+" click outlived the replacement");
        }
        // No old guard may suppress the next reuse or assistive activation.
        send(source,"pointerdown");
        lift(source);
        el.click();
        if (edits.splice(0).length!==2) throw Error("Lost follow-up "+source+" activation");
      }
    });
    // Firefox can dispatch both clicks even when the mouse took over
    // a Space press. Retire just the keyboard action, leaving a fresh
    // physical click and the following keyboard activation intact.
    for (const i of [0,1]) {
      const point = await fixture.evaluate(({controls},i)=>{
        controls[i].focus();
        const b = controls[i].getBoundingClientRect();
        return [b.left+b.width/2,b.top+b.height/2];
      },i);
      await page.keyboard.down("Space");
      await page.mouse.click(...point);
      await page.keyboard.up("Space");
      assert.equal(await fixture.evaluate(f=>f.edits.splice(0).length),1,"Mouse and Space fired twice");
      await fixture.evaluate((f,i)=>f.controls[i].focus(),i);
      await page.keyboard.press("Space");
      assert.equal(await fixture.evaluate(f=>f.edits.splice(0).length),1,"Lost new Space after mouse takeover");
      if (i===1) {
        await fixture.evaluate(f=>f.number.ariaDisabled="true");
        await page.mouse.click(...point);
        await fixture.evaluate(f=>{ f.controls[1].click(); f.number.removeAttribute("aria-disabled"); });
        assert.deepEqual(await fixture.evaluate(f=>f.edits.splice(0)),[],"Edited a disabled number through its stepper");
      }
    }
    // Escape releases capture. Lifting on the wrapping label can itself
    // forward a click, while lifting outside can leave no click to consume.
    // In both cases the next deliberate press of either label must work.
    const points = await fixture.evaluate(({controls:[field]})=>{
      const wrapper = field.parentElement;
      const label = document.createElement("label");
      label.innerHTML = "<span>Repeat</span>";
      wrapper.replaceWith(label);
      label.append(wrapper);
      field.id = "overlap-repeat";
      const external = document.createElement("label");
      external.htmlFor = field.id;
      external.textContent = "Audio";
      label.after(external);
      return [field,label.firstChild,external].map(el=>{
        const b = el.getBoundingClientRect();
        return [b.left+b.width/2,b.top+b.height/2];
      });
    });
    const changes = () => fixture.evaluate(f=>f.edits.splice(0));
    let value = await fixture.evaluate(f=>f.controls[0].checked);
    for (const [release,press] of [[points[1],points[2]], [[6,6],points[1]], [[6,6],points[2]]]) {
      await page.mouse.move(...points[0]);
      await page.mouse.down();
      await page.keyboard.press("Escape");
      await page.mouse.move(...release);
      await page.mouse.up();
      assert.deepEqual(await changes(),[],"Cancelled switch activated on label release");
      await page.mouse.click(...press);
      value = !value;
      assert.deepEqual(await changes(),[value],"Fresh label press was suppressed after Escape");
    }
  } finally {
    await fixture.evaluate(f=>f.destroy());
    await fixture.dispose();
  }
}
