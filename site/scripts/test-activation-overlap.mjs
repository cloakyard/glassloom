import assert from "node:assert/strict";

// Space activates native checkboxes and buttons on release. A stale lift
// must not commit an edit, even when the control is available again.
export async function checkActivationOverlap(page,src) {
  const fixture = await page.evaluateHandle(async src=>{
    const {mountStepper,mountSwitch,mountSwipeActions,mountTable} = await import(src);
    const host = document.body.appendChild(document.createElement("div"));
    host.style.cssText = "position:fixed;inset:0 auto auto 0;width:340px;z-index:2147483647";
    const root = host.attachShadow({mode:"open"});
    root.innerHTML = '<span><input type="checkbox"></span><label><input type="number" value="5"></label>'+
      '<span><button type="button">−</button><button type="button">+</button></span>'+
      '<div><button type="button">Message</button></div>';
    const [wrap,label,group,row] = root.children;
    const field = wrap.firstChild, number = label.firstChild, [minus,plus] = group.children;
    const edits = [];
    const controls = {
      toggle:mountSwitch(field,{spring:{duration:0}}),
      step:mountStepper(number,{decrement:minus,increment:plus,repeatDelay:60000}),
      row:mountSwipeActions(row,{button:row.firstChild,activate:()=>edits.push("row")}),
    };
    field.onchange = ()=>edits.push("toggle");
    number.onchange = ()=>edits.push("step");
    const targets = {toggle:field,step:plus,row:row.firstChild};
    for (const kind of ["header","movable"]) {
      const area = root.appendChild(document.createElement("div"));
      area.style.height = "110px";
      controls[kind] = mountTable(area,{label:"Albums",columns:[{id:"label",label:"Item"}],
        items:[{id:"a",label:"Wind"}],reorderableColumns:kind==="movable",onChange:()=>edits.push(kind)});
      targets[kind] = area.querySelector('[role="columnheader"] button');
    }
    return {host,label,targets,edits,destroy(){
      for (const c of Object.values(controls)) c.destroy();
      host.remove();
    }};
  },src);
  try {
    const events = () => fixture.evaluate(f=>f.edits.splice(0));
    for (const kind of ["toggle","step","row","header","movable"]) {
      const focus = () => fixture.evaluate((f,k)=>f.targets[k].focus(),kind);
      for (const mode of ["blocked","restore","escape","binding"]) {
        if (mode==="binding" && kind!=="step") continue;
        await focus();
        if (mode==="blocked") await fixture.evaluate(f=>f.host.ariaDisabled="true");
        await page.keyboard.down("Space");
        if (mode==="escape") await page.keyboard.press("Escape");
        else await fixture.evaluate((f,m)=>{
          const region = m==="binding" ? f.label : f.host;
          if (m!=="blocked") region.ariaDisabled = "TRUE";
          region.removeAttribute("aria-disabled");
        },mode);
        await page.keyboard.up("Space");
        assert.deepEqual(await events(),[],kind+" stale activation on "+mode);
      }
      await focus();
      await fixture.evaluate((f,k)=>f.targets[k].addEventListener("keydown",e=>e.preventDefault(),{once:true}),kind);
      await page.keyboard.press("Space");
      assert.deepEqual(await events(),[],kind+" left a cancelled key armed");
      await page.keyboard.press("Space");
      await fixture.evaluate((f,k)=>f.targets[k].click(),kind);
      assert.deepEqual(await events(),[kind,kind],kind+" lost a fresh Space or direct activation");
    }
  } finally {
    await fixture.evaluate(f=>f.destroy());
    await fixture.dispose();
  }
}
