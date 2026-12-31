import assert from "node:assert/strict";
import {checkFormReset} from "./test-form-reset.mjs";
import {checkSliderReset} from "./test-slider-reset.mjs";
import {checkContactOverlap} from "./test-contact-overlap.mjs";
import {checkPanelClosure} from "./test-panel-consumer.mjs";

// Native ranges can seek through Touch Events despite a rejected
// pointerdown. Use the browsers' tap and mouse paths, including release.
async function checkRangeOwnership(page,src) {
  const panel = await page.evaluateHandle(async src=>{
    const {mountTouchSlider,mountMediaSlider} = await import(src);
    const host = document.body.appendChild(document.createElement("div"));
    host.style.cssText = "position:fixed;z-index:99999;top:8px;left:8px;width:300px";
    host.innerHTML = '<input type="range" value="10" style="width:280px;height:44px">'+
      '<div><input type="range" value="10"></div>';
    const fields = [...host.querySelectorAll("input")], edits = [];
    const plain = mountTouchSlider(fields[0]), media = mountMediaSlider(fields[1]);
    for (const f of fields) for (const name of ["input","change"])
      f.addEventListener(name,()=>edits.push([name,f.valueAsNumber]));
    return {host,fields,plain,media,read:()=>[...fields.map(f=>f.valueAsNumber),edits.splice(0)]};
  },src);
  const point = (i,x)=>panel.evaluate(({fields},[i,x])=>{
    const box = fields[i].getBoundingClientRect();
    return [box.left+box.width*x,box.top+box.height/2];
  },[i,x]);
  const read = ()=>panel.evaluate(p=>p.read());
  try {
    await panel.evaluate(p=>p.host.setAttribute("aria-disabled","TRUE"));
    for (const i of [0,1]) {
      await page.touchscreen.tap(...await point(i,.8));
      await panel.evaluate((p,i)=>p.fields[i].focus(),i);
      await page.keyboard.press("ArrowRight");
      await page.keyboard.press("End");
    }
    assert.deepEqual(await read(),[10,10,[]]);
    await panel.evaluate(p=>p.host.removeAttribute("aria-disabled"));
    await page.keyboard.press("ArrowRight");
    assert.deepEqual(await read(),[10,11,[["input",11],["change",11]]]);
    await page.touchscreen.tap(...await point(1,.6));
    const [,seek,edits] = await read();
    assert(seek>55 && seek<65);
    assert.deepEqual(edits,[["input",seek],["change",seek]]);
    // Catch an in-flight release with a blocked tap after a host edit.
    await panel.evaluate(p=>{ p.media.setValue(34); p.host.setAttribute("aria-disabled","true"); });
    await page.touchscreen.tap(...await point(1,.9));
    assert.deepEqual(await read(),[10,34,[]]);
    await panel.evaluate(p=>p.host.removeAttribute("aria-disabled"));
    // Capture survives a new sheet even when neither range moves.
    // Both the native mouse thumb and the media grip must roll back.
    for (const i of [0,1]) {
      await page.mouse.move(...await point(i,.48));
      await page.mouse.down();
      await page.mouse.move(...await point(i,.82));
      const [a,b] = await read();
      assert((i ? b : a)>70);
      await panel.evaluate(p=>{
        p.host.appendChild(document.createElement("div")).style.cssText = "position:absolute;inset:0;z-index:2";
      });
      await page.mouse.up();
      await panel.evaluate(p=>p.host.lastElementChild.remove());
      const [plain,media,edits] = await read();
      assert.deepEqual([plain,media],[10,34]);
      assert(!edits.some(([type])=>type==="change"));
    }
    for (const replace of [false,true]) {
      await page.mouse.move(...await point(0,.48));
      await page.mouse.down();
      const [preview] = await read();
      assert(preview>40 && preview<55);
      await panel.evaluate((p,replace)=>{
        p.host.setAttribute("aria-disabled","true");
        if (replace) p.plain.setValue(25);
        p.host.removeAttribute("aria-disabled");
      },replace);
      await page.mouse.move(...await point(0,.85));
      await page.mouse.up();
      await page.mouse.move(...await point(0,.66));
      assert.deepEqual(await read(),replace ? [25,34,[]] : [10,34,[["input",10]]]);
    }
    await page.mouse.click(...await point(0,.8));
    const [next,,events] = await read();
    assert(next>75 && next<85);
    assert.deepEqual(events,[["input",next],["change",next]]);
  } finally {
    await panel.evaluate(({plain,media,host})=>{ plain.destroy(); media.destroy(); host.remove(); });
    await panel.dispose();
  }
}

// Keep the binding unchanged through a drag, including a reversal. Read
// actual ink from the optical layers before and after the thumb lands.
export async function checkSwitchAndPicker(page,src) {
  await checkFormReset(page,src);
  await checkContactOverlap(page,src);
  await checkPanelClosure(page,src);
  await checkRangeOwnership(page,src);
  const result = await page.evaluate(async src => {
    const {mountSwitch,mountPicker,mountTouchSlider,lensParameters} = await import(src);
    const form = document.body.appendChild(document.createElement("form"));
    form.style.cssText = "position:fixed;z-index:99999;top:12px;left:12px;width:300px;padding:0;margin:0;display:block";
    form.innerHTML = '<span><input type="checkbox" role="switch" aria-label="Repeat"></span>'+
      '<div class="gl-segmented" role="radiogroup" aria-label="View">'+
      ["Playing","Queue","Favorites"].map(s=>'<button type="button" role="radio">'+s+'</button>').join("")+'</div>';
    const field = form.querySelector("input"), group = form.lastElementChild;
    const changes = [], selections = [];
    field.onchange = () => changes.push(field.checked);
    const toggle = mountSwitch(field,{spring:{duration:0}});
    let draws = 0;
    const picker = mountPicker(group,i=>{ selections.push(i); picker.update(i); },{invalidate:()=>draws++});
    picker.update(0);
    const send = (el,type,x,y=.5,path,stamp) => {
      const b = el.getBoundingClientRect();
      const name = type==="lostpointercapture" ? type : "pointer"+type;
      const point = (x,y) => new PointerEvent(name,{pointerId:12,pointerType:"touch",isPrimary:true,
        clientX:b.left+b.width*x,clientY:b.top+b.height*y,cancelable:true,bubbles:true});
      const event = point(x,y);
      if (stamp!=null) Object.defineProperty(event,"timeStamp",{value:stamp});
      if (path) Object.defineProperty(event,"getCoalescedEvents",{value:()=>path.map(p=>point(...p))});
      el.dispatchEvent(event);
    };
    const frame = () => new Promise(resolve=>requestAnimationFrame(resolve));
    const expect = (ok,label) => { if (!ok) throw Error(label); };
    const width = el=>Math.round(el.getBoundingClientRect().width);
    expect(width(toggle.rail)===63 && width(toggle.thumb)===37 && field.offsetHeight>=44,"Switch bounds");
    const grip = () => toggle.thumb.getBoundingClientRect().left-toggle.rail.getBoundingClientRect().left;
    for (const end of [.3,.7]) {
      send(field,"down",.3);
      send(field,"move",end);
      const sheet = form.appendChild(document.createElement("div"));
      sheet.style.cssText = "position:absolute;inset:0;z-index:2";
      send(field,"up",end);
      sheet.remove();
      expect(!field.checked && !changes.length,"Covered switch committed a captured lift");
    }
    // Same box, opposite logical axis. A late lift must not activate
    // the control beneath the old finger position after mirroring.
    for (const [control,start,end] of [[field,.3,.7],[group,1/6,1/6]]) {
      form.dir = "ltr";
      send(control,"down",start);
      form.dir = "rtl";
      send(control,"up",end);
      expect(!field.checked && !selections.length,"Mirroring committed a stale drag");
    }
    for (const dir of ["ltr","rtl"]) {
      form.dir = dir;
      const start = dir==="ltr" ? .3 : .7, end = 1-start;
      const off = grip();
      // A complete out-and-back motion can arrive in a single pointermove.
      // Its last coordinate alone looks identical to a tap.
      const before = changes.length;
      send(field,"down",start);
      send(field,"move",start,.5,[[end,.5],[start,.5]]);
      send(field,"up",start);
      expect(!field.checked && changes.length===before,"Batched switch reversal became a tap");
      send(field,"down",start);
      send(field,"move",end);
      await frame();
      expect(!field.checked && Math.abs(grip()-off)>20,"Preview must move independently of the binding");
      send(field,"up",start);
      send(field,"down",start);
      send(field,"move",end);
      send(field,"cancel",end);
      send(field,"down",start);
      send(field,"move",start,1.2);
      send(field,"up",end);
      await frame();
      expect(!field.checked && grip()===off,"Switch reversal, cancel or vertical intent");
      send(field,"down",start);
      send(field,"up",end);
      await frame();
      expect(field.checked,"Release-only move");
      // Half the 22px travel is enough to turn off from a thumb grip.
      // Start on a whole pixel so rounding cannot decide the tie.
      const sign = dir==="ltr" ? 1 : -1;
      send(field,"down",.5+sign*10.5/63);
      const middle = .5-sign*.5/63;
      send(field,"move",middle);
      await frame();
      expect(field.checked && !toggle.rail.hasAttribute("data-gl-on"),"Midpoint did not preview off");
      send(field,"up",middle);
      await frame();
      expect(!field.checked && changes.length===before+2,"Midpoint did not commit once");
      const first = dir==="ltr" ? 1/6 : 5/6, last = 1-first;
      send(group,"down",first);
      send(group,"move",last,.5,[[first,.9],[last,.5]]);
      send(group,"up",last);
      expect(group.firstElementChild.ariaChecked==="true","Batched vertical scroll selected a segment");
      send(group,"down",first);
      send(group,"move",last);
      expect(group.lastElementChild.hasAttribute("data-pressed") && group.firstElementChild.ariaChecked==="true",
        "Selection must wait for lift");
      send(group,"up",first);
      send(group,"down",first);
      send(group,"move",last);
      send(group,"cancel",last);
      // Keep the same bounds and final enabled state across a host refresh.
      send(group,"down",first);
      send(group,"move",last);
      const destination = group.lastElementChild;
      destination.setAttribute("aria-disabled","true");
      destination.removeAttribute("aria-disabled");
      send(group,"up",last);
      send(group,"down",first);
      send(group,"move",last);
      destination.remove();
      group.append(destination);
      await Promise.resolve();
      expect(!group.querySelector("[data-pressed]"),"Reinserted segment kept a stale press");
      send(group,"up",last);
      picker.update(0,[1]);
      send(group,"down",first);
      send(group,"up",.5);
      send(group,"down",first);
      send(group,"move",first,.9);
      send(group,"up",last);
      expect(!group.querySelector("[data-pressed]") && group.firstElementChild.ariaChecked==="true",
        "Interrupted picker accepted a value");
      send(group,"down",first);
      send(group,"up",last);
      send(group,"down",last);
      send(group,"up",first);
    }
    // A held, off-centre grip should carry the original label offset.
    // The track texture should survive movement between glyphs.
    form.dir = "ltr";
    const [strip,marker] = picker.layers;
    // The rapid reversals above can still be returning from Favorites.
    // A re-grip catches that moving face, whereas this test compares
    // two positions within Playing that should share the same ink.
    const home = ()=>group.style.getPropertyValue("--gl-index")==="0" &&
      group.style.getPropertyValue("--gl-lift")==="0";
    async function settlePicker() {
      for (let i=0;i<120;i++) {
        await frame();
        if (home()) return;
      }
      throw Error("Picker did not settle");
    }
    await settlePicker();
    // A host can move focus away synchronously while the selected
    // segment is taking its grip. The aborted lift must not survive.
    field.focus();
    group.firstElementChild.addEventListener("focus",()=>field.focus(),{once:true});
    send(group,"down",1/6);
    send(group,"up",1/6);
    await settlePicker();
    expect(document.activeElement===field && !group.querySelector("[data-pressed]"),
      "Redirecting focus left an abandoned picker press");
    send(group,"down",.12);
    for (let i=0;i<30 && Number(group.style.getPropertyValue("--gl-lift"))<.9;i++) await frame();
    const box = group.getBoundingClientRect();
    expect(draws && strip.enabled() && marker.enabled(),"Missing picker magnifier");
    const labels = strip.material(box,2);
    send(group,"move",.20);
    await frame();
    const moved = strip.material(box,2), lensBox = marker.paintBounds(box);
    expect(labels.foregroundOnly && labels.foregroundKey===moved.foregroundKey &&
      lensBox.width>116 && lensBox.height>42 && marker.material().dispersion>0,"Picker ink or pressure lost");
    strip.present({live:true});
    expect(group.hasAttribute("data-gl-picker-ink"),"Picker drew labels twice");
    send(group,"move",.45);
    for (let i=0;i<45 && !group.children[1].hasAttribute("data-gl-emphasis");i++) await frame();
    const weight = i=>Number(getComputedStyle(group.children[i]).fontWeight);
    expect(weight(1)>weight(0) && group.firstElementChild.ariaChecked==="true",
      "Dragging must move emphasis without changing selection");
    send(group,"cancel",.45);
    for (let i=0;i<60 && marker.enabled();i++) await frame();
    expect(weight(1)<weight(0),"Interrupted drag left the wrong label emphasized");
    const cleared = draws;
    picker.update(2);
    await frame();
    await frame();
    picker.update(0);
    await frame();
    expect(draws===cleared && !marker.enabled(),"A resting selection repainted the optical surface");
    form.style.width="252px";
    send(group,"down",1/6);
    for (let i=0;i<45 && Number(group.style.getPropertyValue("--gl-lift"))<.99;i++) await frame();
    const narrow = group.getBoundingClientRect();
    strip.material(narrow,2);
    const edge = marker.paintBounds(narrow);
    expect(Math.abs(edge.width-104)<.5 && Math.abs(edge.height-44)<.5 &&
      Math.abs(parseFloat(getComputedStyle(group,"::after").width)-edge.width-4)<.5,
      "252pt picker should gain the same clearance as a 300pt picker");
    send(group,"cancel",1/6);
    picker.destroy();
    expect(!group.hasAttribute("data-gl-picker-ink") && !group.querySelector("[data-gl-emphasis]"),
      "Detached picker hid or emphasized its text");
    toggle.destroy();
    form.dir = "rtl";
    const live = mountSwitch(field);
    const [track,lens] = live.layers;
    send(field,"down",.7);
    for (let i=0;i<60 && Number(live.thumb.dataset.lift||0)<1;i++) await frame();
    expect(track.enabled() && lens.enabled() && width(live.thumb)>50,"No raised switch lens");
    const paint = layer=>layer.material(layer.target.getBoundingClientRect(),1);
    const ink = paint(track), glass = paint(lens);
    const uniforms = contrast=>lensParameters({x:0,y:0,width:58,height:37,contrast,...glass});
    // A zero-spread, unmagnified lens can silently drop dispersion even
    // when a nonzero amount was requested by the control.
    expect(uniforms(false)[16]>0 && uniforms(true)[16]===0,"Missing or inaccessible bevel dispersion");
    const center = canvas=>canvas.getContext("2d").getImageData(canvas.width/2,canvas.height/2,1,1).data[3];
    expect(ink.foregroundOnly && glass.role==="switch" && center(ink.foreground)>0 && !glass.foreground &&
      glass.magnification===1 && glass.dispersion>0,"Raised thumb must expose the coloured rail");
    // On landing the cap returns, but a partial lift must not repaint the rail.
    live.thumb.dataset.lift=".5";
    const partial = paint(lens);
    expect(Math.abs(center(partial.foreground)-128)<=1 && paint(track).foregroundKey===ink.foregroundKey,
      "Lost the returning cap or repainted the stationary rail");
    live.thumb.dataset.lift="1";
    const ctx=ink.foreground.getContext("2d");
    expect(ctx.getImageData(31,1,1,1).data[3]>0,"Raising the thumb narrowed the entire rail");
    send(field,"move",.14);
    for (let i=0;i<45 && !live.rail.hasAttribute("data-gl-on");i++) await frame();
    expect(live.rail.hasAttribute("data-gl-on") && !field.checked,"Missing mirrored tint preview");
    send(field,"move",.7);
    send(field,"cancel",.7);
    for (let i=0;i<60 && lens.enabled();i++) await frame();
    expect(!track.enabled() && !lens.enabled() && width(live.thumb)===37,"Resting switch still rendering");
    for (let i=0;i<60 && live.rail.hasAttribute("data-gl-mixing");i++) await frame();
    expect(!live.rail.hasAttribute("data-gl-on") && !live.rail.hasAttribute("data-gl-mixing"),
      "Cancelled rail did not settle");
    // The checkbox can be disabled and restored by the same render.
    // A late release cannot activate it, even before observers run.
    send(field,"down",.7);
    field.disabled = true;
    field.disabled = false;
    send(field,"up",.7);
    expect(!field.checked,"Re-enabled switch accepted a stale tap");
    send(field,"down",.7);
    send(field,"up",.7-10/field.offsetWidth);
    expect(field.checked,"A ten-point switch contact should still activate on release");
    live.destroy();

    // Change the motion preference and revoke the grip in one task.
    // No animation frame can clear a stale position before the re-grip.
    const media = window.matchMedia, preference = new EventTarget();
    const reduce = matches=>{
      preference.matches = matches;
      preference.dispatchEvent(new Event("change"));
    };
    form.dir = "ltr";
    const range = form.appendChild(document.createElement("input"));
    Object.assign(range,{type:"range",min:0,max:252,step:"any",value:126});
    range.style.cssText = "width:252px;margin:0";
    const commits = [];
    range.onchange = ()=>commits.push(range.valueAsNumber);
    let rail,stripControl,slider;
    try {
      window.matchMedia = q=>q.includes("prefers-reduced-motion") ? preference : media(q);
      rail = mountSwitch(field);
      stripControl = mountPicker(group,i=>selections.push(i));
      stripControl.update(0);
      slider = mountTouchSlider(range,{inset:0,gripRadius:10,touchThreshold:10,touchMomentum:{sampling:"delivered"}});
      for (const [el,control,start,end] of [[field,rail,.7,-.5],[group,stripControl,1/6,5/6]]) {
        const lens = control.layers[1];
        send(el,"down",start);
        send(el,"move",end);
        for (let n=0;n<60 && !lens.enabled();n++) await frame();
        expect(lens.enabled(),"Missing grip before motion change");
        reduce(true);
        expect(!lens.enabled(),"Raised face survived a motion change");
        if (el===field) expect(rail.rail.style.getPropertyValue("--gl-slide")==="0" &&
          !rail.rail.hasAttribute("data-gl-mixing"),"Solid switch retained stretch or tint motion");
        else expect(+group.style.getPropertyValue("--gl-index")===2,"Solid picker lost its live grip");
        send(el,"lostpointercapture",end);
        reduce(false);
        send(el,"down",start);
        await frame();
        expect(el===field ? +rail.rail.style.getPropertyValue("--gl-slide")===1 :
          +group.style.getPropertyValue("--gl-index")===0,"Re-gripped a cancelled selection");
        send(el,"cancel",start);
      }
      // Direct tracking uses the visible rail, including any parent scale.
      // Cross its midpoint, reverse, then lift on the original side. A
      // layout-pixel comparison would commit the wrong value at 2×.
      reduce(true);
      const count = changes.length;
      for (const dir of ["ltr","rtl"]) {
        form.dir = dir;
        const sign = dir==="ltr" ? -1 : 1;
        for (const scale of [.75,1,1.5,2]) {
          form.style.transform = "scale("+scale+")";
          const left = ()=>rail.thumb.getBoundingClientRect().left;
          const from = left(), start = .5-sign*11/63;
          const at = dx=>start+sign*dx/63;
          send(field,"down",start);
          for (const dx of [17,8]) {
            send(field,"move",at(dx));
            await frame();
            expect(Math.abs(left()-from-dx*sign*scale)<.1 && !rail.layers[1].enabled() &&
              !rail.rail.hasAttribute("data-gl-mixing") && field.checked && changes.length===count,
              "Solid switch lost direct tracking at "+dir+" "+scale+"×");
          }
          send(field,"up",at(8));
          await frame();
          expect(field.checked && changes.length===count && left()===from,
            "Scaled reversal committed or retained a preview");
        }
      }
      form.style.removeProperty("transform");
      // The visible rail follows an explicit checkbox dir or the wrapper's
      // computed direction. Mirror only the rail before lifting the finger.
      const wrapper = field.parentElement;
      const offset = ()=>rail.thumb.getBoundingClientRect().left-rail.rail.getBoundingClientRect().left;
      for (const dir of ["ltr","rtl"]) {
        form.dir = dir==="ltr" ? "rtl" : "ltr";
        field.style.direction = form.dir;
        const sign = dir==="ltr" ? -1 : 1;
        const start = .5-sign*11/63, end = start+sign*15/63;
        for (const explicit of [true,false]) {
          if (explicit) field.dir = dir;
          else wrapper.style.direction = dir;
          const from = offset();
          send(field,"down",start);
          send(field,"move",end);
          await frame();
          expect(from===(dir==="ltr" ? 24 : 2) && Math.abs(offset()-from-sign*15)<.1,
            "Switch thumb moved against the visible rail in "+dir);
          field.removeAttribute("dir");
          wrapper.style.removeProperty("direction");
          send(field,"up",end);
          await frame();
          expect(field.checked && changes.length===count && offset()===(dir==="ltr" ? 2 : 24),
            "Mirrored switch retained or committed a stale grip");
        }
      }
      field.style.removeProperty("direction");
      form.dir = "ltr";
      reduce(false);
      // The same throw during a hold, after release and on a new grip.
      // The held edit stays precise, the launched edit settles once,
      // and only the fresh grip can launch another animation.
      for (const phase of ["hold","coast","fresh"]) {
        slider.setValue(126);
        commits.length = 0;
        const now = performance.now();
        send(range,"down",.5);
        for (const [x,age] of [[142,60],[158,40],[174,20]]) send(range,"move",x/252,.5,null,now-age);
        if (phase==="hold") { reduce(true); reduce(false); }
        expect(!commits.length && range.valueAsNumber===164,"Preference change committed a live scrub");
        send(range,"up",174/252);
        if (phase==="coast") { reduce(true); reduce(false); }
        if (phase==="fresh") expect(!commits.length,"New grip lost its momentum");
        else {
          await frame();
          expect(commits.join()===(phase==="hold" ? "164" : "212"),"Stale throw during "+phase);
        }
      }
    } finally {
      window.matchMedia = media;
      slider?.destroy();
      stripControl?.destroy();
      rail?.destroy();
    }
    form.remove();
    return {changes,selections};
  },src);
  assert.deepEqual(result,{changes:[true,false,true,false,true],selections:[2,0,2,0]});
}

// Read the pixels used by the lens and the displayed fallback at the same
// fractional position. A mirrored label alone would miss a backwards fill.
export async function checkMediaSlider(page,src) {
  await checkSliderReset(page,src);
  const result = await page.evaluate(async src => {
    const {mountMediaSlider} = await import(src);
    const form = document.body.appendChild(document.createElement("form"));
    form.style.cssText = "position:fixed;top:0;left:0;width:224px;color:rgb(255,0,0)";
    form.innerHTML = '<div><input type="range" aria-label="Playhead" min="5" max="25" value="10"></div>';
    const field = form.querySelector("input");
    const next = () => new Promise(resolve=>requestAnimationFrame(resolve));
    const changes = [];
    field.onchange = () => changes.push(field.valueAsNumber);
    // Opt in to an expanding rail and compact resting thumb for this
    // pressure sweep. Orbit exercises the default touch presentation.
    const slider = mountMediaSlider(field,{width:24,height:16,spring:{duration:0},
      touch:{zoom:1.25,trackExpansion:2}});
    slider.rail.style.height = "5px";
    const [rail,lens] = slider.layers;
    slider.rail.style.colorScheme = "dark";
    slider.rail.style.setProperty("--gl-media-track","light-dark(#ff0000,#0000ff)");
    const center = () => {
      const box = slider.thumb.getBoundingClientRect();
      return Math.round(box.left+box.width/2-field.getBoundingClientRect().left);
    };
    const send = (type,x,stamp) => {
      const b = field.getBoundingClientRect();
      const event = new PointerEvent(type,{pointerType:"touch",pointerId:8,
        isPrimary:true,bubbles:true,cancelable:true,clientX:b.x+x,clientY:b.y+b.height/2});
      if (stamp!=null) Object.defineProperty(event,"timeStamp",{value:stamp});
      field.dispatchEvent(event);
    };
    for (const dir of ["rtl","ltr"]) {
      field.dir = dir;
      const reversed = dir==="rtl";
      if (center()!==(reversed ? 162 : 62)) throw Error("Wrong resting thumb for "+dir);
      send("pointerdown",112);
      await next();
      if (field.valueAsNumber!==15 || center()!==112 || !lens.enabled()) throw Error("Missing press preview");
      const held = slider.thumb.getBoundingClientRect();
      if (Math.abs(held.width-57)>.01 || Math.abs(held.height-37)>.01 || lens.material(held,1).magnification!==1.25)
        throw Error("Incorrect media lens");
      const {foreground} = rail.material(slider.rail.getBoundingClientRect(),1);
      const ctx = foreground.getContext("2d");
      const red = x => ctx.getImageData(x,2,1,1).data[0];
      if (red(reversed ? 180 : 40)!==255 || red(reversed ? 40 : 180)!==0)
        throw Error("The refracted track disagrees with the range direction");
      // Scrub the presentation pressure without moving the input. The GPU
      // rail should grow about its center inside a fixed texture.
      const track = slider.rail.getBoundingClientRect();
      const coverage = [0,.5,1].map(pressure=>{
        slider.thumb.dataset.lift = String(pressure);
        const {foreground} = rail.material(track,2);
        const bounds = rail.paintBounds(track);
        const face = lens.material(held,1);
        if (foreground.height!==14 || bounds.height!==7 || bounds.y!==track.y-1 ||
            face.dispersion!==.2*pressure) throw Error("Misaligned optical rail");
        if (Boolean(face.foreground)!==(pressure<1)) throw Error("Redundant or missing slider cap");
        return foreground.getContext("2d").getImageData(64,0,1,14).data
          .reduce((n,v,i)=>n+(i%4===3 ? v/255 : 0),0);
      });
      if (coverage.some((n,i)=>Math.abs(n-10-2*i)>.1)) throw Error("Abrupt rail expansion "+coverage);
      send("pointermove",reversed ? 62 : 162);
      if (field.valueAsNumber!==20) throw Error("Lost the scrubber's grip");
      send("pointercancel",0);
      if (field.valueAsNumber!==10 || lens.enabled()) throw Error("Interrupted slider stayed lifted");
    }
    send("pointerdown",162);
    send("pointerup",162);
    form.reset();
    await next();
    if (center()!==62 || lens.enabled()) throw Error("Form reset lost sync");
    send("pointerdown",112);
    slider.destroy();
    send("pointerup",112);
    await next();
    if (field.valueAsNumber!==10 || field.previousElementSibling || lens.enabled() || field.style.touchAction)
      throw Error("Destroy left a pending media edit");
    // Step the display clock. A busy runner can otherwise deliver its
    // first frame after the transient stretch has already disappeared.
    const frames = new Map();
    let time, id = 0;
    function advance(ms) {
      time += ms;
      const batch = [...frames.values()];
      frames.clear();
      for (const callback of batch) callback(time);
    }
    function withClock(exercise) {
      const request = window.requestAnimationFrame, cancel = window.cancelAnimationFrame;
      time = performance.now();
      try {
        window.requestAnimationFrame = fn=>{ frames.set(++id,fn); return id; };
        window.cancelAnimationFrame = key=>frames.delete(key);
        Object.defineProperty(performance,"now",{configurable:true,value:()=>time});
        exercise();
      } finally {
        delete performance.now;
        window.requestAnimationFrame = request;
        window.cancelAnimationFrame = cancel;
      }
      if (frames.size) throw Error("Slider kept a pending frame");
    }
    // Pull the thumb past each physical stop with an off-centre grip.
    // Compare the optical layer to the fallback, including the far end.
    form.style.width = "252px";
    const elastic = mountMediaSlider(field,{width:37,height:24,spring:{duration:100},touch:{thumbOnly:true}});
    elastic.rail.style.setProperty("--gl-media-track","#0000ff");
    const [track,cap] = elastic.layers;
    withClock(()=>{
      for (const dir of ["ltr","rtl"]) {
        field.dir = dir;
        elastic.setValue(15);
        const area = field.getBoundingClientRect();
        const x = () => {
          const rect = elastic.thumb.getBoundingClientRect();
          return rect.left+rect.width/2-area.left;
        };
        // The iPad fixture taps 84 pt right of centre, then holds 100 pt
        // to the left. Crossing the thumb after a miss cannot start a scrub.
        send("pointerdown",210);
        send("pointerup",210);
        send("pointerdown",26);
        advance(16);
        send("pointermove",136);
        send("pointerup",136);
        if (field.valueAsNumber!==15 || cap.enabled() || x()!==126)
          throw Error("Bare touch claimed a thumb-only slider in "+dir);
        send("pointerdown",136);
        send("pointermove",290);
        // The first overshoot can briefly clamp lift to 1 while the
        // rail is still springing. Compare ink only after it settles.
        advance(500);
        const box = elastic.rail.getBoundingClientRect();
        const paint = () => track.material(box,2);
        const ink = paint(), canvas = ink.foreground;
        const css = getComputedStyle(elastic.rail,"::before");
        const sample = canvas.getContext("2d").getImageData(canvas.width/2,0,1,canvas.height).data;
        const thickness = sample.reduce((n,v,i)=>n+(i%4===3 ? v/510 : 0),0);
        if (field.valueAsNumber!==(dir==="ltr" ? 25 : 5) || Math.abs(x()-238.5)>.5 ||
            Math.abs(parseFloat(css.left)-2)>.3 || Math.abs(parseFloat(css.right)+5)>.5 ||
            Math.abs(parseFloat(css.height)-thickness)>.45 || thickness>=box.height ||
            (dir==="ltr" ? sample[canvas.height*2]!==255 : sample[canvas.height*2]===255))
          throw Error("End pull misaligned the lens, track or fill in "+dir);
        send("pointermove",290);
        advance(16);
        if (paint().foregroundKey!==ink.foregroundKey) throw Error("Held stop repainted identical ink");
        send("pointermove",-28);
        advance(16);
        if (x()>=15 || field.getBoundingClientRect().width!==area.width ||
            field.valueAsNumber!==(dir==="ltr" ? 5 : 25)) throw Error("Reversal lost the opposite stop");
        send("pointercancel",-28);
        if (x()!==126 || field.valueAsNumber!==15 || cap.enabled() ||
            elastic.rail.style.getPropertyValue("--gl-pull-left")) throw Error("Stale tension after cancellation");
      }
    });
    elastic.destroy();
    field.step = "any";
    // This page uses the 820 px tablet viewport. The slower 66 pt iPad
    // strokes advanced 54 pt. A second gesture must start from rest.
    field.dir = "ltr";
    const automatic = mountMediaSlider(field,{width:37,height:24});
    automatic.setValue(10);
    send("pointerdown",68);
    send("pointermove",80);
    if (field.valueAsNumber!==10) throw Error("Tablet scrub moved during pickup");
    send("pointermove",134);
    if (Math.abs(field.valueAsNumber-(10+20*54/252))>.0001) throw Error("Tablet stroke length changed");
    send("pointercancel",134);
    // Compare the 10 → 11 pt pickup from the longer tablet stroke
    // with the same path delivered in one packet. Repeated samples on
    // the boundary and a later reversal must not reset the origin.
    for (const grouped of [false,true]) {
      send("pointerdown",68);
      const box = field.getBoundingClientRect();
      const sample = x=>new PointerEvent("pointermove",{pointerId:8,pointerType:"touch",isPrimary:true,
        bubbles:true,cancelable:true,clientX:box.left+x,clientY:box.top+box.height/2});
      const history = [78,78,79].map(sample);
      const move = sample(184);
      if (grouped) Object.defineProperty(move,"getCoalescedEvents",{value:()=>history});
      else for (const point of history) field.dispatchEvent(point);
      if (field.valueAsNumber!==10) throw Error("Tablet grip leaked a preview");
      field.dispatchEvent(move);
      if (Math.abs(field.valueAsNumber-(10+20*105/252))>.0001) throw Error("Tablet pickup lost a sample");
      send("pointermove",42);
      if (Math.abs(field.valueAsNumber-(10-20*15/252))>.0001) throw Error("Tablet reversal changed pickup");
      send("pointercancel",42);
      // A medium-speed tablet stroke crosses both 10 and 12 px
      // in one move. The value must stay fixed through the next sample
      // even when all three positions arrive in separate frames.
      send("pointerdown",68);
      const pickup = [77.5,80.5,83].map(sample);
      let inputs = 0;
      const count = ()=>inputs++;
      field.addEventListener("input",count);
      if (grouped) Object.defineProperty(pickup[2],"getCoalescedEvents",{value:()=>pickup});
      else for (const point of pickup.slice(0,2)) field.dispatchEvent(point);
      field.dispatchEvent(pickup[2]);
      field.removeEventListener("input",count);
      if (inputs || field.valueAsNumber!==10) throw Error("Tablet crossing previewed a false start");
      send("pointermove",134);
      if (Math.abs(field.valueAsNumber-(10+20*51/252))>.0001) throw Error("Tablet missed the second sample");
      send("pointercancel",134);
      // At three times the requested speed, all four 66 pt SwiftUI
      // drags advanced 51 pt by lift. Keep the release observation
      // independent of the subsequent native deceleration.
      send("pointerdown",68);
      const fast = [79,83,87.5].map(sample);
      const end = sample(134);
      if (grouped) Object.defineProperty(end,"getCoalescedEvents",{value:()=>fast});
      else for (const point of fast) field.dispatchEvent(point);
      field.dispatchEvent(end);
      send("pointerup",134);
      if (Math.abs(field.valueAsNumber-(10+20*51/252))>.0001 || changes.pop()!==field.valueAsNumber)
        throw Error("Fast tablet pickup or commit changed");
      automatic.setValue(10);
      // The faster iPad recording jumped from 9.5 to exactly 15 pt.
      // Sparse delivery after the crossing keeps the 15 pt limit.
      // With another close sample the measured pickup reaches 21 pt.
      for (const [approached,next,travel] of [[false,0,54],[true,0,51],[true,21,45],[true,23,45]]) {
        send("pointerdown",68);
        const cap = sample(83);
        if (approached && grouped) Object.defineProperty(cap,"getCoalescedEvents",{value:()=>[sample(77.5),cap]});
        else if (approached) field.dispatchEvent(sample(77.5));
        field.dispatchEvent(cap);
        if (next) send("pointermove",68+next);
        send("pointermove",134);
        send("pointerup",134);
        const expected = 10+20*travel/252;
        if (Math.abs(field.valueAsNumber-expected)>.0001 || changes.pop()!==field.valueAsNumber)
          throw Error("Tablet lost the pickup boundary");
        automatic.setValue(10);
      }
    }
    automatic.destroy();
    // On the iPad a 15 px crossing followed by 21 and 27 in one
    // delivery started travel at 15. Separate deliveries used 21.
    // Keep ordinary auto pickup independent of packet boundaries.
    for (const dragThreshold of ["auto","delivered"]) {
      const scrub = mountMediaSlider(field,{width:37,touch:{dragThreshold}});
      const box = field.getBoundingClientRect();
      // When the first crossing was coalesced with the next contact,
      // the tablet used one more delivered step as its origin. A single
      // large jump, another packet or a reversal must still count as travel.
      const cases = [
        {packets:[[9.5],[15],[21],[27]],auto:21},
        {packets:[[9.5],[15,21,27]],auto:21},
        {packets:[[9.5],[15],[21,27]],auto:21,delivered:15},
        {packets:[[9],[14.5,20.5],[26.5]],auto:20.5,delivered:26.5},
        {packets:[[7],[12,16],[19]],auto:16,delivered:19},
        {packets:[[9],[14.5,20.5],[39]],auto:20.5},
        {packets:[[9],[14.5,20.5],[26.5,33]],auto:20.5},
        {packets:[[9],[14.5,20.5],[16],[26.5]],auto:20.5},
        // Fast contiguous pickup can pass both automatic limits. Missing
        // the approach or making a larger jump must still advance travel.
        {packets:[[8],[17.5],[27.5]],auto:12,delivered:27.5},
        {packets:[[7],[16],[25]],auto:12,delivered:25},
        {packets:[[8],[17],[31]],auto:12,delivered:17},
        {packets:[[6],[17],[26]],auto:12},
        {packets:[[17],[26]],auto:12},
      ];
      for (const sign of [1,-1]) for (const {packets,auto,delivered=auto} of cases) {
        scrub.setValue(15);
        const sample = d=>new PointerEvent("pointermove",{pointerType:"touch",pointerId:8,
          isPrimary:true,bubbles:true,clientX:box.left+126+sign*d,clientY:box.top+box.height/2});
        const packet = (...travel)=>{
          const points = travel.map(sample), move = points.at(-1);
          Object.defineProperty(move,"getCoalescedEvents",{value:()=>points});
          field.dispatchEvent(move);
        };
        send("pointerdown",126);
        for (const points of packets) packet(...points);
        const threshold = dragThreshold==="delivered" ? delivered : auto;
        const expected = d=>15+sign*20*(d-threshold)/252;
        if (Math.abs(field.valueAsNumber-expected(packets.at(-1).at(-1)))>.0001)
          throw Error("Wrong "+dragThreshold+" pickup for "+JSON.stringify(packets));
        send("pointerup",126+sign*66);
        if (Math.abs(field.valueAsNumber-expected(66))>.0001 || changes.pop()!==field.valueAsNumber)
          throw Error("Delivered pickup moved after engagement");
      }
      scrub.destroy();
    }
    // A numeric override keeps phone travel even on a larger screen.
    const timeline = mountMediaSlider(field,{width:37,height:24,spring:{duration:100},touch:{dragThreshold:10}});
    // SwiftUI controls fixture, starting one quarter along the range.
    // Re-grip 21 px from the new centre without a rail seek on down.
    const commits = [];
    field.onchange = ()=>commits.push(field.valueAsNumber);
    const close = (expected) => {
      if (Math.abs(field.valueAsNumber-expected)>.0001)
        throw Error("Expected playhead "+expected+" got "+field.valueAsNumber);
    };
    for (const dir of ["ltr","rtl"]) {
      field.dir = dir;
      const at = x=>dir==="rtl" ? 252-x : x;
      timeline.setValue(10);
      const before = commits.length;
      send("pointerdown",at(68));
      send("pointermove",at(78));
      close(10);
      send("pointermove",at(184));
      close(5+20*.670634925365448);
      send("pointerup",at(184));
      send("pointerdown",at(184));
      close(5+20*.670634925365448);
      send("pointerup",at(68));
      close(10);
      send("pointerdown",at(68));
      send("pointermove",at(252));
      close(25);
      // Once engaged, cross the original contact without sticking.
      let last = field.valueAsNumber;
      for (const x of [88,84,78,73,68,63,58,52,48]) {
        send("pointermove",at(x));
        if (!(field.valueAsNumber<last)) throw Error("Reversal stalled at "+x+" in "+dir);
        if (x===68) close(10);
        last = field.valueAsNumber;
      }
      send("pointermove",at(0));
      close(5);
      send("pointercancel",at(0));
      close(10);
      // One return stroke on iPad began about 25 px from the settled
      // centre. Picking up the lifted width must not preview a rail seek.
      const held = 5+20*.6547619104385376;
      timeline.setValue(held);
      send("pointerdown",at(184));
      close(held);
      send("pointermove",at(164));
      close(held-20*10/252);
      send("pointercancel",at(164));
      close(held);
      // Grabbing the outside rim leaves only 8 px before the edge.
      // Reach the near limit, then reverse with the ordinary threshold.
      timeline.setValue(24);
      send("pointerdown",at(244));
      close(24);
      send("pointermove",at(252));
      close(25);
      send("pointermove",at(234));
      close(24);
      send("pointermove",at(220));
      close(24-20*14/252);
      send("pointercancel",at(220));
      close(24);
      if (commits.length!==before+2) throw Error("Wrong number of timeline commits");
    }
    const bounds = field.getBoundingClientRect();
    const packet = (x,time) => {
      const event = new PointerEvent("pointermove",{pointerId:8,pointerType:"touch",isPrimary:true,
        bubbles:true,clientX:bounds.left+x,clientY:bounds.top+bounds.height/2});
      Object.defineProperty(event,"timeStamp",{value:time});
      return event;
    };
    timeline.cancel();
    withClock(()=>{
      timeline.setValue(15);
      send("pointerdown",126);
      advance(300);
      const now = performance.now(), move = packet(126,now);
      Object.defineProperty(move,"getCoalescedEvents",{value:()=>[packet(206,now-16),packet(126,now)]});
      let previews = 0;
      field.oninput = ()=>previews++;
      field.dispatchEvent(move);
      advance(16);
      if (previews || field.valueAsNumber!==15 || timeline.thumb.getBoundingClientRect().width<=57.1)
        throw Error("Batched scrub lost momentum or leaked intermediate values");
      send("pointercancel",126);
      // A packet can cross the pickup range and reverse within it before
      // the first paint. Expose only the final preview in either direction.
      for (const grouped of [false,true]) {
        send("pointerdown",126);
        previews = 0;
        send("pointermove",136);
        close(15);
        const turn = packet(134,now+32), far = packet(206,now+16);
        if (grouped) Object.defineProperty(turn,"getCoalescedEvents",{value:()=>[far,turn]});
        else field.dispatchEvent(far);
        field.dispatchEvent(turn);
        close(15-20*1.6/252); // RTL
        if (previews!==(grouped ? 1 : 2)) throw Error("Wrong preview count on scrub reversal");
        send("pointercancel",134);
        close(15);
      }
    });
    timeline.destroy();
    field.oninput = null;
    field.dir = "ltr";
    // Only the up event comes back inside the rail. The landing must
    // not yank the thumb back toward a previously stretched limit.
    const landing = mountMediaSlider(field,{width:37,height:24});
    landing.setValue(15);
    send("pointerdown",126);
    send("pointermove",300);
    for (let i=0;i<20 && !landing.rail.style.getPropertyValue("--gl-pull-left");i++) await next();
    if (!landing.rail.style.getPropertyValue("--gl-pull-left")) throw Error("Missing tension before lift");
    send("pointerup",180);
    await next();
    if (landing.rail.style.getPropertyValue("--gl-pull-left") || field.valueAsNumber>=25)
      throw Error("Release kept tension from an earlier contact");
    landing.destroy();
    // Catch the same visible shape during recoil, including a mirrored
    // elastic stop. Reading only pressure misses jumps in width and centre.
    withClock(()=>{
      let cancellations = 0;
      const slider = mountMediaSlider(field,{width:37,height:24,onCancel:()=>cancellations++});
      const face = () => {
        const rect = slider.thumb.getBoundingClientRect();
        return {width:rect.width,x:rect.x+rect.width/2-field.getBoundingClientRect().left};
      };
      for (const dir of ["ltr","rtl"]) {
        field.dir = dir;
        const at = x=>dir==="rtl" ? 252-x : x;
        commits.length = cancellations = 0;
        slider.setValue(15);
        send("pointerdown",126,time);
        advance(300);
        send("pointermove",at(322),time);
        advance(8);
        send("pointerup",at(322),time);
        advance(30);
        const before = face();
        send("pointerdown",at(233),time);
        advance(0);
        const caught = face();
        if (at(before.x)<238 || before.width<57 || Math.abs(before.width-caught.width)>.03 ||
            Math.abs(before.x-caught.x)>.03) throw Error("Re-grip jumped on a returning thumb");
        advance(800);
        close(25);
        if (Math.abs(at(face().x)-233.5)>.03 || slider.rail.style.getPropertyValue("--gl-pull-left") ||
            frames.size || commits.length!==1) throw Error("Re-grip retained the old end tension");
        send("pointercancel",at(233),time);
        if (slider.thumb.style.transform || cancellations!==1) throw Error("Hard cancel kept the lens");
        // A real lift at the starting value rolls the edit back but
        // follows the same release as lifting a pixel to either side.
        slider.setValue(15);
        send("pointerdown",126,time);
        advance(300);
        send("pointermove",at(226),time);
        advance(8);
        send("pointermove",126,time);
        advance(8);
        send("pointerup",126,time);
        advance(30);
        close(15);
        if (face().width<54 || commits.length!==1 || cancellations!==2)
          throw Error("Returning to the grip skipped the release or changed the value");
        advance(800);
        if (slider.thumb.style.transform || frames.size) throw Error("Returned grip did not settle");
      }
      slider.destroy();
    });
    field.dir = "ltr";
    const direct = mountMediaSlider(field,{width:37,touch:{dragThreshold:0}});
    direct.setValue(10);
    send("pointerdown",68);
    send("pointermove",184);
    close(10+20*116/215);
    send("pointercancel",184);
    direct.destroy();
    let ends = 0, replaceAtRest = false;
    const kinetic = mountMediaSlider(field,{width:37,touch:{dragThreshold:10,momentum:{maxTravel:16}},
      onEnd() {
        ends++;
        if (replaceAtRest) kinetic.setValue(8);
      }});
    withClock(()=>{
      // Low-rate movement must not turn a precise drag into a throw.
      // Keep actual finger speed independent of delivery cadence.
      for (const hz of [15,30,60,120]) for (const speed of [80,140]) {
        kinetic.setValue(10);
        ends = commits.length = 0;
        send("pointerdown",68);
        for (let i=1;i<=hz;i++) {
          advance(1000/hz);
          field.dispatchEvent(packet(68+i*speed/hz,time));
        }
        send("pointerup",68+speed,time);
        const lift = field.valueAsNumber;
        advance(100);
        if (field.valueAsNumber<=lift) throw Error("Missing release at "+hz+" Hz");
        advance(500);
        close(lift+(speed===80 ? 0 : 20*speed*.099/252));
        if (ends!==1 || commits.length!==1 || frames.size) throw Error("Unsettled release at "+hz+" Hz");
      }
      function throwThumb(dir="ltr",delay=0) {
        field.dir = dir;
        kinetic.setValue(15);
        ends = commits.length = 0;
        const at = x=>dir==="rtl" ? 252-x : x;
        send("pointerdown",126);
        advance(100);
        for (const x of [140,154,168,182]) {
          advance(20);
          field.dispatchEvent(packet(at(x),time));
        }
        advance(500);
        advance(delay);
        send("pointerup",at(182),time-delay);
        close(15+20*46/252);
        if (delay) {
          if (ends!==1 || commits.length!==1) throw Error("Stale lift did not commit immediately");
          advance(600);
          close(15+20*46/252);
          if (ends!==1 || commits.length!==1 || frames.size) throw Error("Replayed a stale throw");
          return;
        }
        if (ends || commits.length) throw Error("Momentum committed at lift");
      }
      for (const dir of ["ltr","rtl"]) {
        // A stationary hold still throws. An up delivered 1.387s
        // late, as in the phone recording, must not start a new throw.
        throwThumb(dir,1387);
        throwThumb(dir);
        const lift = field.valueAsNumber;
        advance(100);
        const target = lift+20*16/252;
        if (!(field.valueAsNumber>lift && field.valueAsNumber<target) || ends || commits.length)
          throw Error("Missing live "+dir+" release");
        advance(500);
        close(target);
        if (ends!==1 || commits.length!==1 || commits[0]!==field.valueAsNumber || frames.size)
          throw Error("Unsettled or duplicate "+dir+" commit");
      }
      throwThumb();
      advance(100);
      const caught = field.valueAsNumber;
      send("pointerdown",18.5+(caught-5)*215/20);
      close(caught);
      send("pointercancel",180);
      advance(600);
      close(caught);
      if (commits.length!==1 || commits[0]!==caught) throw Error("Re-grip skipped the visible value");
      // Resuming playback can synchronously load the next track when
      // the spring lands. No seek belongs to that replacement.
      throwThumb();
      replaceAtRest = true;
      advance(600);
      replaceAtRest = false;
      close(8);
      if (commits.length || ends!==1 || frames.size) throw Error("Seek leaked into the next track");
      for (const action of ["escape","replace","reset","disable","inert"]) {
        throwThumb();
        if (action==="escape") field.dispatchEvent(new KeyboardEvent("keydown",{key:"Escape",bubbles:true}));
        if (action==="replace") field.oninput = ()=>kinetic.setValue(8);
        if (action==="reset") form.reset();
        if (action==="disable") { field.disabled = true; field.disabled = false; }
        if (action==="inert") { form.inert = true; form.inert = false; }
        advance(100);
        advance(600);
        field.oninput = null;
        close(action==="replace" ? 8 : action==="reset" ? 10 : 15);
        if (commits.length || ends!==1 || frames.size) throw Error("Stale release after "+action);
      }
    });
    kinetic.destroy();
    // Two delivered intervals of 160 and 60 px/s predict 13.86 px.
    // Raw contacts inside the second packet still affect thumb shape,
    // but must not replace the measured speed of that whole interval.
    const delivered = mountMediaSlider(field,{width:37,
      touch:{dragThreshold:10,momentum:{sampling:"delivered"}},onEnd:()=>ends++});
    withClock(()=>{
      for (const dir of ["ltr","rtl"]) for (const path of ["hold","lift","near","separate","reverse","tied","late"]) {
        field.dir = dir;
        delivered.setValue(15);
        ends = commits.length = 0;
        const at = x=>dir==="rtl" ? 252-x : x;
        send("pointerdown",126,time);
        for (const x of [150,158]) {
          advance(50);
          field.dispatchEvent(packet(at(x),time));
        }
        const end = path==="reverse" ? 152 : 161;
        if (path!=="tied") advance(50);
        const move = packet(at(end),time);
        if (end===161 && path!=="tied") Object.defineProperty(move,"getCoalescedEvents",{
          value:()=>[packet(at(160),time-5),move]});
        field.dispatchEvent(move);
        if (path==="hold" || path==="reverse") advance(500);
        // A fractional gap can still be the same release. Keep a
        // distinct later up separate even within a single display frame.
        if (path==="near") advance(.235);
        if (path==="separate") advance(2);
        const stamp = time;
        if (path==="late") advance(600);
        send("pointerup",at(end),stamp);
        const lift = 15+20*(end-136)/252;
        close(lift);
        // Simultaneous lift accounts for the last 3 px once. Reversing
        // must drop the previous positive speed. A tie has no interval.
        const travel = {hold:13.86,lift:10.86,near:10.86,separate:13.86,reverse:-11.88,tied:0,late:0}[path];
        // The first 50 ms carry about a quarter of the travel.
        // At 250 ms the thumb is close, but the seek is still editable.
        for (const [ms,low,high] of [[50,.24,.31],[200,.91,.97]]) {
          advance(ms);
          const moved = 252*(field.valueAsNumber-lift)/20;
          if (travel ? !(moved/travel>low && moved/travel<high && !commits.length) : Math.abs(moved)>.001)
            throw Error("Invalid release path for "+dir+" "+path+" at "+ms+" ms");
        }
        advance(201);
        close(lift+20*travel/252);
        if (ends!==1 || commits.length!==1 || commits[0]!==field.valueAsNumber)
          throw Error("Missing or duplicate delivered release for "+dir+" "+path);
        // The solid cap finishes its separate compression after commit.
        advance(150);
        if (frames.size || commits.length!==1 || commits[0]!==field.valueAsNumber)
          throw Error("Unsettled delivered release for "+dir+" "+path);
      }
      // A reversal eases through the grip. The last 10 px of finger
      // travel move the binding only 7.5 px. A simultaneous lift should
      // project from the preceding delivered value in either direction.
      for (const dir of ["ltr","rtl"]) {
        field.dir = dir;
        const at = x=>dir==="rtl" ? 252-x : x;
        delivered.setValue(15);
        ends = commits.length = 0;
        send("pointerdown",126,time);
        for (const x of [162,146]) {
          advance(50);
          send("pointermove",at(x),time);
        }
        const previous = field.valueAsNumber;
        advance(50);
        const move = packet(at(136),time);
        Object.defineProperty(move,"getCoalescedEvents",{value:()=>[packet(at(142),time-25),move]});
        field.dispatchEvent(move);
        send("pointerup",at(136),time);
        close(previous-20*7.5/252);
        advance(600);
        close(previous-20*(.8*320+.2*200)*.099/252);
        if (ends!==1 || commits.length!==1 || frames.size) throw Error("Unsettled reversal");
      }
      // A stalled iPad delivered down 1.627 s late and the entire
      // 66 pt return together. Keep the seek, drop the expired lens.
      field.dir = "ltr";
      delivered.setValue(15);
      ends = commits.length = 0;
      advance(1700);
      const down = time-1627;
      send("pointerdown",126,down);
      advance(29);
      const last = packet(60,down+717);
      Object.defineProperty(last,"getCoalescedEvents",{value:()=>[packet(81,down+650),last]});
      field.dispatchEvent(last);
      advance(6);
      send("pointerup",60,down+717);
      close(15-20*56/252);
      if (ends!==1 || commits.length!==1 || commits[0]!==field.valueAsNumber || frames.size ||
          delivered.thumb.hasAttribute("data-lift") || delivered.thumb.style.transform)
        throw Error("Expired grip left a delayed seek or glass animation");
    });
    delivered.destroy();
    const settle = mountMediaSlider(field,{width:37,touch:{dragThreshold:10,
      momentum:{sampling:"delivered",lateInput:"settle"}},onEnd:()=>ends++});
    withClock(()=>{
      for (const dir of ["ltr","rtl"]) for (const result of ["settle","cancel","replace","resume","missed"]) {
        field.dir = dir;
        const at = x=>dir==="rtl" ? 252-x : x;
        settle.setValue(15);
        ends = commits.length = 0;
        let previews = 0;
        field.oninput = ()=>previews++;
        const missed = result==="missed";
        const start = time-(missed ? 1600 : 0);
        send("pointerdown",126,start);
        for (const [ms,x] of [[50,150],[100,158]]) {
          advance(50);
          send("pointermove",at(x),start+ms);
        }
        const live = missed ? 15 : 15+20*22/252;
        close(live);
        advance(900);
        const previous = previews;
        // Last packet spans 6 px. Don't publish that expired position
        // even briefly. The two moving intervals predict 15.048 px.
        const last = packet(at(164),start+150);
        Object.defineProperty(last,"getCoalescedEvents",{value:()=>[packet(at(162),start+140),last]});
        field.dispatchEvent(last);
        close(live);
        if (previews!==previous) throw Error("Stalled packet leaked a preview");
        if (result==="cancel") send("pointercancel",at(164),time);
        if (result==="replace") field.oninput = ()=>settle.setValue(9);
        if (result==="resume") send("pointermove",at(174),time);
        send("pointerup",at(result==="resume" ? 174 : 164),result==="resume" ? time : start+150);
        if (result==="settle" && (previews!==previous+1 || frames.size || settle.thumb.hasAttribute("data-lift")))
          throw Error("Stale lift replayed a spring or exposed intermediate values");
        advance(600);
        close(result==="settle" ? live+20*15.048/252 : result==="resume" ? 15+20*38/252 :
          result==="replace" ? 9 : 15);
        if (commits.length!==Number(result==="settle" || result==="resume") ||
            (missed && (ends || previews)) || frames.size)
          throw Error("Invalid stalled edit lifetime "+dir+" "+result);
        field.oninput = null;
      }
    });
    settle.destroy();
    field.removeAttribute("step");
    // Disabling speed feedback must keep lift and native range editing.
    field.dir = "ltr";
    const quiet = mountMediaSlider(field,{width:37,height:24,spring:{duration:100,velocityWindow:0}});
    quiet.setValue(15);
    send("pointerdown",126);
    for (let i=0;i<60 && Number(quiet.thumb.dataset.lift||0)<1;i++) await next();
    await new Promise(resolve=>setTimeout(resolve,180));
    send("pointermove",202);
    await next();
    if (field.valueAsNumber<=15 || Math.abs(quiet.thumb.getBoundingClientRect().width-57)>.15)
      throw Error("Slider velocity override changed the lift or added stretch");
    send("pointercancel",202);
    quiet.destroy();
    form.remove();
    return changes;
  },src);
  assert.deepEqual(result,[20]);

  // Direct manipulation after a keyboard edit used to leave the old
  // focus rectangle around the lifted glass. Keep native focus throughout.
  await page.evaluate(async src=>{
    const {mountMediaSlider,mountSwitch} = await import(src);
    const form = document.createElement("form");
    form.id = "handoff";
    form.style.cssText = "position:fixed;top:0;left:0;width:252px";
    form.innerHTML = '<div><input type="range"></div><span><input type="checkbox"></span>';
    document.body.append(form);
    const [range,toggle] = form.querySelectorAll("input");
    const controls = [mountMediaSlider(range),mountSwitch(toggle)];
    form.dispose = ()=>{for(const c of controls)c.destroy();form.remove()};
  },src);
  try {
    for (const [type,key] of [["range","ArrowRight"],["checkbox","Space"]]) {
      const field = page.locator("#handoff input[type="+type+"]");
      const ring = ()=>field.evaluate(el=>{
        const shape = el.type==="range" ? el.parentElement : el.previousElementSibling;
        return document.activeElement===el && getComputedStyle(shape).outlineStyle!=="none";
      });
      await field.press(key);
      assert(await ring(),type+" missing keyboard focus");
      for (const pointerType of ["touch","pen"]) {
        const active = await field.evaluate((el,pointerType)=>{
          const b = el.getBoundingClientRect();
          const send = type=>el.dispatchEvent(new PointerEvent(type,{bubbles:true,cancelable:true,
            isPrimary:true,pointerId:9,pointerType,clientX:b.left+b.width/2,clientY:b.top+b.height/2}));
          send("pointerdown");
          const shape = el.type==="range" ? el.parentElement : el.previousElementSibling;
          const hidden = getComputedStyle(shape).outlineStyle==="none";
          send("pointercancel");
          return hidden && document.activeElement===el;
        },pointerType);
        assert(active,type+" retained keyboard decoration or dropped native focus on "+pointerType);
        await field.press(key);
        assert(await ring(),type+" did not restore keyboard focus");
      }
    }
  } finally {
    await page.locator("#handoff").evaluate(form=>form.dispose());
  }
}

// Test lifecycle changes through the built package. Removing a host or changing
// its available dates mid-gesture must not commit a preview on late release.
export async function checkTouchConsumer(page,src) {
  const result = await page.evaluate(async src => {
    const {mountTouchSlider,mountDatePicker,mountColorPicker,mountPicker,mountStepper} = await import(src);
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
      return (type,at) => el.dispatchEvent(new PointerEvent(type,{bubbles:true,cancelable:true,composed:true,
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

    // The browser can dispatch a click after a disabled segment becomes
    // available. The binding and the host's button listener must both stay idle.
    const surface = host.appendChild(document.createElement("div"));
    const root = surface.attachShadow({mode:"open"});
    root.innerHTML = '<input hidden type="number" value="5"><div class="gl-segmented" role="radiogroup">'+
      '<button type="button" role="radio">Slow</button><button type="button" role="radio"><span>Fast</span></button></div>';
    const [number,buttons] = root.children, [minus,plus] = buttons.children;
    const tap = contact(plus.firstChild);
    const edits = [];
    const strip = mountPicker(buttons,i=>edits.push(i));
    strip.update(0,[1]);
    plus.onclick = ()=>edits.push("click");
    tap("pointerdown",.5);
    strip.update(0);
    tap("pointerup",.5);
    plus.dispatchEvent(new MouseEvent("click",{bubbles:true,cancelable:true,detail:1}));
    if (edits.length) throw Error("Re-enabled segment leaked a click");
    tap("pointerdown",.5);
    tap("pointerup",.5);
    if (edits.join()!=="1") throw Error("Fresh picker tap lost");
    strip.destroy();
    const step = mountStepper(number,{decrement:minus,increment:plus});
    tap("pointerdown",.5);
    const cover = host.appendChild(document.createElement("div"));
    cover.style.cssText = "position:absolute;inset:0;z-index:1";
    tap("pointerup",.5);
    if (number.value!=="5") throw Error("A covered stepper committed on release");
    cover.remove();
    tap("pointerdown",.5);
    tap("pointerup",.5);
    if (number.value!=="6") throw Error("Fresh stepper tap lost");
    step.destroy();
    surface.remove();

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
    function range(mode = "horizontal-tb",dir = "ltr",options) {
      const field = host.appendChild(document.createElement("input"));
      field.type = "range";
      field.defaultValue = "50";
      field.dir = dir;
      field.style.cssText = "display:block;margin:0;inline-size:216px;block-size:44px;touch-action:manipulation";
      field.style.writingMode = mode;
      const slider = mountTouchSlider(field,options);
      const events = [];
      field.oninput = () => events.push(field.valueAsNumber);
      field.onchange = () => events.push("change");
      function send(type,along,across = 22,pointerType = "touch") {
        const {x,y} = field.getBoundingClientRect();
        const [dx,dy] = field.style.writingMode === "horizontal-tb" ? [along,across] : [across,along];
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
    // A scrubber can preview on contact without committing a seek. A
    // perpendicular scroll, a lost pointer and a tap all end ownership.
    {
      const presses = [];
      const {field,send,finish} = range("horizontal-tb","ltr",{previewOnPress:true,gripRadius:16,
        onBegin:type=>presses.push(type),onEnd:()=>presses.push("end")});
      send("pointerdown",158);
      if (field.valueAsNumber!==75) throw Error("No press preview");
      send("pointermove",159,47);
      send("pointerup",159,47);
      send("pointerdown",120);
      send("pointerup",120);
      send("pointerdown",58);
      send("pointercancel",58);
      send("pointerdown",158);
      send("pointerup",158);
      const events = finish();
      if (events.join()!=="75,50,25,50,75,change" || presses.join()!==Array(4).fill("touch,end").join())
        throw Error("Scrub preview or end sequence: "+events+" / "+presses);
    }
    // A temporary fieldset lock rolls the preview back. HTML keeps the
    // controls inside the first legend interactive throughout the lock.
    for (const inLegend of [false,true]) {
      const {field,send,finish} = range();
      const fields = host.appendChild(document.createElement("fieldset"));
      const legend = fields.appendChild(document.createElement("legend"));
      (inLegend ? legend : fields).append(field);
      send("pointerdown",108);
      send("pointermove",158);
      fields.disabled = true;
      fields.disabled = false;
      send("pointerup",208);
      const events = finish();
      if (events.join()!==(inLegend ? "75,100,change" : "75,50"))
        throw Error("Unexpected fieldset handoff: "+events);
      fields.remove();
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
    // A tray can shift perpendicular to a held track without changing
    // its length. The old release must not edit the newly placed control.
    for (const mode of ["horizontal-tb","vertical-lr"]) {
      const {field,send,finish} = range(mode);
      send("pointerdown",108);
      send("pointermove",158);
      field.style.marginBlockStart = "60px";
      send("pointerup",208);
      send("pointerdown",108);
      send("pointerup",58);
      const events = finish();
      if (events.join() !== "75,50,25,change") throw Error(mode+" shifted slider: "+events.join());
    }
    // The app may transfer focus synchronously, before capture begins.
    const redirected = range();
    redirected.field.addEventListener("focus", () => redirected.field.blur(), {once:true});
    redirected.send("pointerdown",108);
    redirected.send("pointerup",158);
    redirected.send("pointerdown",108);
    redirected.send("pointerup",58);
    const afterRedirect = redirected.finish();
    if (afterRedirect.join() !== "25,change") throw Error("Lost focus on press: "+afterRedirect.join());
    // Focus can open an inspector, reconfigure the range or load another
    // selection. The press was aimed at the old thumb in all three cases.
    for (const [mode,pointer] of [["horizontal-tb","touch"],["vertical-rl","pen"],["horizontal-tb","mouse"]]) {
      for (const [change,apply] of Object.entries({
        shift:f => f.style[mode === "vertical-rl" ? "marginLeft" : "marginTop"] = "60px",
        direction:f => f.dir = "rtl",
        step:f => f.step = "5", limit:f => f.max = "200", selection:f => f.value = "30",
      })) {
        let starts = 0;
        const {field,send,finish} = range(mode,"ltr",{mouse:true,onBegin:() => starts++});
        field.addEventListener("focus",() => apply(field),{once:true});
        send("pointerdown",108,22,pointer);
        send("pointerup",158,22,pointer);
        if (starts || field.valueAsNumber !== (change === "selection" ? 30 : 50))
          throw Error(pointer+" accepted stale slider press after "+change);
        field.dir = "ltr";
        field.max = "100";
        field.value = "50";
        send("pointerdown",108,22,pointer);
        send("pointerup",58,22,pointer);
        const events = finish();
        if (starts !== 1 || events.join() !== "25,change")
          throw Error(pointer+" slider failed after "+change+": "+events.join());
      }
    }
    // A focus callback can synchronously pause and resume the entire page.
    // The original up must not commit a tap on the restored slider.
    const paused = range();
    paused.field.addEventListener("focus", () => {
      document.dispatchEvent(new Event("freeze"));
      document.dispatchEvent(new Event("resume"));
    }, {once:true});
    paused.send("pointerdown",158);
    paused.send("pointerup",158);
    paused.send("pointerdown",108);
    paused.send("pointerup",58);
    const afterFreeze = paused.finish();
    if (afterFreeze.join() !== "25,change") throw Error("Interrupted slider start: "+afterFreeze.join());
    // A stale move can reach the restored control before the observer
    // callback. Even a rolled-back input would seek the host twice.
    const hidden = range();
    hidden.send("pointerdown",108);
    host.hidden = true;
    host.hidden = false;
    hidden.send("pointermove",158);
    hidden.send("pointerup",158);
    hidden.send("pointerdown",108);
    hidden.send("pointerup",58);
    const afterHide = hidden.finish();
    if (afterHide.join() !== "25,change") throw Error("Stale preview after hide: "+afterHide.join());
    const reused = range();
    reused.send("pointerdown",108);
    reused.send("pointermove",158);
    reused.send("pointerdown",108);
    reused.send("pointerup",58);
    const afterReuse = reused.finish();
    if (afterReuse.join() !== "75,50,25,change") throw Error("Reused slider ID: "+afterReuse.join());
    for (const event of ["pointercancel","lostpointercapture","Escape"]) {
      const {field,send,finish} = range();
      field.addEventListener("focus",() => {
        if (event === "Escape") field.dispatchEvent(new KeyboardEvent("keydown",{key:event,bubbles:true}));
        else send(event,108);
      },{once:true});
      send("pointerdown",108);
      send("pointerup",158);
      send("pointerdown",108);
      send("pointerup",58);
      const events = finish();
      if (events.join() !== "25,change") throw Error("Stale press after "+event+": "+events.join());
    }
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

    // Even a track tap can deliver its only input during pointerup. An
    // interruption inside that callback must win over the pending change.
    for (const [name,stop] of Object.entries({
      suspend:() => dispatchEvent(new Event("pagehide")),
      reparent:() => { host.remove(); document.body.append(host); },
    })) {
      for (const tap of [false,true]) {
        const {field,send,finish} = range();
        field.addEventListener("input",stop,{once:true});
        send("pointerdown",tap ? 158 : 108);
        send("pointerup",158);
        const value = field.valueAsNumber;
        send("pointerdown",108);
        send("pointerup",58);
        const events = finish();
        if (value !== 50 || events.join() !== "75,50,25,change")
          throw new Error("Interrupted final sample "+name+" tap="+tap+": "+events.join());
      }
    }

    // Ending the gesture can switch the owner of a reused range. Even
    // an identical replacement must retire the pending rollback/change.
    for (const ending of ["pointerup","pointercancel","keyboard"]) {
      for (const replacement of [75,35]) {
        let ends = 0, cancels = 0;
        const {field,slider,send,finish} = range("horizontal-tb","ltr",{
          onEnd() { if (++ends === 1) slider.setValue(replacement); },
          onCancel() { cancels++; },
        });
        send("pointerdown",108);
        send("pointermove",158);
        if (ending === "keyboard") {
          const key = new KeyboardEvent("keydown",{key:"End",bubbles:true,cancelable:true});
          field.dispatchEvent(key);
          if (!key.defaultPrevented) throw Error("Key reached the replacement range");
          await new Promise(resolve => setTimeout(resolve,0));
        } else send(ending,158);
        const value = field.valueAsNumber;
        send("pointerdown",58);
        send("pointerup",58);
        const events = finish();
        if (value !== replacement || events.join() !== "75,25,change" || ends !== 2 || cancels)
          throw Error("Stale "+ending+" after onEnd replacement "+replacement+": "+events.join());
      }
    }

    // There may be no further pointer events while the layout changes.
    // Restoring identical bounds must not let the old release commit.
    const settled = () => new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve)));
    for (const change of ["resizeBack","reattach","immediateReattach"]) {
      const {field,send,finish} = range();
      send("pointerdown",108);
      send("pointermove",158);
      if (change === "resizeBack") field.style.inlineSize = "160px";
      else { host.remove(); document.body.append(host); }
      if (change !== "immediateReattach") {
        await settled();
        if (field.valueAsNumber !== 50) throw new Error(change+" left a live preview");
      }
      field.style.inlineSize = "216px";
      send("pointerup",208);
      interrupted[change] = finish();
    }
    const rotating = range();
    rotating.send("pointerdown",108);
    rotating.send("pointermove",158);
    rotating.field.style.writingMode = "vertical-lr";
    await settled();
    const rotated = {pan:rotating.field.style.touchAction,restored:rotating.field.valueAsNumber};
    rotating.send("pointerup",208);
    rotating.send("pointerdown",108);
    rotating.send("pointerup",158);
    rotated.events = rotating.finish();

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
    return {grip,interrupted,rotated,afterReset,recovery,vertical};
  },src);
  assert.deepEqual(result.grip,{tap:[],jitter:[],upper:[100,"change"],lower:[0,"change"]});
  for (const [name,events] of Object.entries(result.interrupted)) assert.deepEqual(events,[75,50],name);
  assert.deepEqual(result.rotated, {pan:"pan-x pinch-zoom",restored:50,events:[75,50,75,"change"]});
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
  // Aim before any module runs. A late renderer or its fallback message
  // must not replace a horizontal slider or move the track under a finger.
  await page.route("**/app.mjs",route => route.fulfill({contentType:"text/javascript",body:""}),{times:1});
  await page.getByRole("link",{name:"Try the glass fader"}).click();
  const slider = page.getByRole("slider",{name:"Glass strength"});
  const initial = await slider.evaluate(el => el.getBoundingClientRect().toJSON());
  await page.reload();
  await page.getByText(expected,{exact:true}).waitFor();
  assert.equal(await slider.getAttribute("aria-valuetext"),"50% Regular");
  await slider.press("ArrowUp");
  assert.equal(await slider.inputValue(),"51");
  await slider.press("ArrowDown");
  assert.equal(await slider.inputValue(),"50");
  // Firefox can round the two ends of a Playwright bounding box
  // independently (43.999992 px for a 44 px range at a fractional x).
  // Measure the rendered CSS box directly, on this top-level page.
  const {x,y,width,height} = await slider.evaluate(el => el.getBoundingClientRect().toJSON());
  assert(height > width && width >= 44);
  assert.deepEqual([x,y,width,height],[initial.x,initial.y,initial.width,initial.height],
    "The fader moved during startup");
  const panel = await page.locator("label").boundingBox();
  const clip = {x:panel.x+12,y,width:28,height};
  let touchCommits;
  if (gpu) {
    const session = await page.context().newCDPSession(page);
    const touch = (type,at) => session.send("Input.dispatchTouchEvent",{type,
      touchPoints:at == null ? [] : [{x:x+width/2,y:y+at}]});
    const pixels = async () => {
      await page.evaluate(() => new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve))));
      return page.screenshot({clip});
    };
    await slider.evaluate(field => {
      window.commits = [];
      field.addEventListener("change",() => window.commits.push(field.valueAsNumber));
    });
    try {
      const regular = await pixels();
      for (const action of ["cancel","reflow","commit"]) {
        await touch("touchStart",height/2);
        await touch("touchMove",height/4);
        await touch("touchMove",2);
        await page.waitForFunction(() => document.querySelector("#volume").value === "100");
        if (action === "commit") {
          await touch("touchEnd");
          break;
        }
        assert(!regular.equals(await pixels()), "No visible preview during the drag");
        if (action === "reflow") {
          await slider.evaluate(el => {el.style.height = "9rem";});
          await page.waitForFunction(() => document.querySelector("#volume").value === "50");
          await slider.evaluate(el => el.style.removeProperty("height"));
          await touch("touchEnd");
        } else {
          // The protocol can acknowledge cancellation before the renderer
          // dispatches pointercancel. Wait for the actual rollback.
          await touch("touchCancel");
          await page.waitForFunction(() => document.querySelector("#volume").value === "50");
        }
        assert.equal(await slider.getAttribute("aria-valuetext"),"50% Regular",action);
        assert.deepEqual(await page.evaluate(() => window.commits),[]);
        assert(regular.equals(await pixels()), action+" left stale glass after cancelling");
      }
    } finally {
      await session.detach();
    }
    touchCommits = await page.evaluate(() => window.commits);
    assert.deepEqual(touchCommits,[100]);
  } else {
    await slider.click({position:{x:width/2,y:2}});
  }
  assert.equal(await slider.getAttribute("aria-valuetext"),"100% Frosted");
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
  return {keys:["ArrowUp","ArrowDown"],frosted:gpu ? "touch" : "click",clear:"click",comparedPixels:gpu,
    ...(gpu ? {restoredPixels:["touchCancel","reflow"],touchCommits} : {})};
}
