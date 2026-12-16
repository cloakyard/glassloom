import assert from "node:assert/strict";

// Test lifecycle changes through the built package. Removing a host or changing
// its available dates mid-gesture must not commit a preview on late release.
export async function checkTouchConsumer(page,src) {
  const result = await page.evaluate(async src => {
    const {mountTouchSlider,mountDatePicker} = await import(src);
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
    slider.destroy();
    press("pointerup",1);
    const action = volume.style.touchAction;
    volume.remove();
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
    return {changes,action,refreshed,locked,resumed};
  },src);
  assert.deepEqual(result,{changes:[100,50],action:"manipulation",refreshed:"2024-05-22",
    locked:"2024-05-22",resumed:"2024-06-22"});
  return result;
}
