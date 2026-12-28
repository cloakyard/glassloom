import assert from "node:assert/strict";

// Closing and reopening a panel can leave its exact geometry unchanged.
// Use browser capture and release, including a switch that never took focus.
export async function checkPanelClosure(page,src) {
  // Lift can arrive before MutationObserver runs. A range inside the
  // first summary remains visible throughout a disclosure round trip.
  await page.evaluate(async src=>{
    const {mountTouchSlider} = await import(src);
    for (const where of ["body","summary","unchanged"]) {
      const panel = document.body.appendChild(document.createElement("details"));
      const summary = panel.appendChild(document.createElement("summary"));
      const field = (where==="summary" ? summary : panel).appendChild(document.createElement("input"));
      panel.open = true;
      field.type = "range";
      field.style.cssText = "width:216px;height:44px";
      const slider = mountTouchSlider(field);
      const b = field.getBoundingClientRect();
      const rtl = getComputedStyle(field).direction==="rtl";
      let changes = 0;
      field.onchange = ()=>changes++;
      function send(type,x) {
        field.dispatchEvent(new PointerEvent(type,{pointerType:"touch",pointerId:4,isPrimary:true,
          clientX:rtl ? b.right-x : b.left+x,clientY:b.top+22,bubbles:true,cancelable:true}));
      }
      try {
        send("pointerdown",108);
        send("pointermove",158);
        if (field.valueAsNumber!==75) throw Error("Missing drag preview");
        if (where!=="unchanged") panel.open = false;
        panel.setAttribute("open","");
        send("pointerup",208);
        const cancelled = where==="body";
        if (changes!==(cancelled ? 0 : 1) || field.valueAsNumber!==(cancelled ? 50 : 100))
          throw Error("Unexpected disclosure ownership in "+where);
      } finally { slider.destroy(); panel.remove(); }
    }
  },src);
  const touch = page.context().browser().browserType().name()==="chromium" &&
    await page.context().newCDPSession(page);
  try {
    for (const input of touch ? ["mouse","touch"] : ["mouse"]) {
      for (const kind of ["details","dialog","popover","modal"]) {
        const fixture = await page.evaluateHandle(async ({src,kind})=>{
          const {mountTouchSlider,mountSwitch,mountPicker} = await import(src);
          const append = tag => document.body.appendChild(document.createElement(tag));
          const host = append(kind==="modal" ? "dialog" : kind==="popover" ? "div" : kind);
          if (kind==="popover") host.popover = "manual";
          const panel = kind==="modal" ? append("div") : host;
          panel.style.cssText = "position:fixed;top:20px;left:20px;width:300px;height:200px;margin:10px;z-index:99999";
          panel.innerHTML = (kind==="details" ? "<summary>Playback</summary>" : "")+
            '<span><input type="checkbox" role="switch"></span><br>'+
            '<input type="range" value="50" style="width:216px;height:44px">'+
            '<div class="gl-segmented" role="radiogroup"><button type="button" role="radio">Playing</button>'+
            '<button type="button" role="radio">Queue</button></div>';
          const [field,range] = panel.querySelectorAll("input"), group = panel.querySelector("div");
          const edits = [];
          const toggle = mountSwitch(field,{spring:{duration:0}});
          const slider = mountTouchSlider(range,{mouse:true});
          const picker = mountPicker(group,i=>{ edits.push("picker"); picker.update(i); });
          picker.update(0);
          panel.onchange = e=>edits.push(e.target===field ? "switch" : "slider");
          function show(open) {
            if (kind==="details") host.open = open;
            if (kind==="dialog") open ? host.show() : host.close();
            if (kind==="modal") open ? host.showModal() : host.close();
            if (kind==="popover") open ? host.showPopover() : host.hidePopover();
          }
          if (kind!=="modal") show(true);
          return {
            point(name) {
              const b = {switch:field,slider:range,picker:group}[name].getBoundingClientRect();
              const rtl = getComputedStyle(panel).direction==="rtl";
              const at = ratio=>b.x+b.width*(rtl ? 1-ratio : ratio);
              return {start:at(name==="slider" ? .5 : .24),end:at(.8),y:b.y+b.height/2};
            },
            cycle() { show(kind==="modal"); show(kind!=="modal"); },
            focus() { field.focus(); },
            read() {
              return {edits:edits.splice(0),value:range.valueAsNumber,checked:field.checked,
                focused:document.activeElement===field};
            },
            destroy() {
              toggle.destroy(); slider.destroy(); picker.destroy(); panel.remove(); host.remove();
            },
          };
        },{src,kind});
        try {
          for (const name of ["switch","slider","picker"]) {
            const {start,end,y} = await fixture.evaluate((f,name)=>f.point(name),name);
            for (const interrupt of [true,false]) {
              if (input==="touch") {
                for (const [type,x] of [["touchStart",start],["touchMove",end]])
                  await touch.send("Input.dispatchTouchEvent",{type,touchPoints:[{x,y}]});
              } else {
                await page.mouse.move(start,y);
                await page.mouse.down();
                await page.mouse.move(end,y);
              }
              if (interrupt) await fixture.evaluate(f=>f.cycle());
              if (input==="touch") await touch.send("Input.dispatchTouchEvent",{type:"touchEnd",touchPoints:[]});
              else await page.mouse.up();
              const {edits,value} = await fixture.evaluate(f=>f.read());
              const label = [kind,input,name,interrupt ? "interruption" : "re-grip"].join(" ");
              assert.deepEqual(edits,interrupt ? [] : [name],label);
              if (name==="slider") assert(interrupt ? value===50 : value>75,label+" value "+value);
            }
          }
          // In WebKit a switch that already has keyboard focus used to blur
          // on mouse down and suppress the native click that followed it.
          if (input==="mouse") {
            await fixture.evaluate(f=>f.focus());
            const {start,y} = await fixture.evaluate(f=>f.point("switch"));
            await page.mouse.click(start,y);
            for (const checked of [false,true]) {
              if (checked) await page.keyboard.press("Space");
              const state = await fixture.evaluate(f=>f.read());
              assert.deepEqual(state.edits,["switch"]);
              assert.equal(state.checked,checked);
              assert(state.focused);
            }
          }
        } finally {
          await fixture.evaluate(f=>f.destroy());
          await fixture.dispose();
        }
      }
    }
  } finally { if (touch) await touch.detach(); }
}
