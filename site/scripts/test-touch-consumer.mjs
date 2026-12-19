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
