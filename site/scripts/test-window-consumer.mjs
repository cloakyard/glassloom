import assert from "node:assert/strict";

// Exercise the public ESM entry without any showcase code or trusted popup grants.
export async function checkWindowConsumer(page,src) {
  const result = await page.evaluate(async src => {
    const {createWindowGroup,showAlert,defaultGlassLayer,lensParameters} = await import(src);
    const host = document.body.appendChild(document.createElement("div"));
    const toggle = host.appendChild(document.createElement("button"));
    const events = [];
    const group = createWindowGroup(host,{detached:() => false,returnFocus:toggle});
    const spec = {title:"Brushes",mount({signal}) {
      events.push("mount");
      signal.addEventListener("abort", () => events.push("abort"));
      return {destroy:() => events.push("destroy")};
    }};
    group.bindVisibility(toggle,"tools",spec);
    const first = group.show("tools",spec);
    const reused = group.show("tools",spec) === first;
    toggle.click();
    const restored = document.activeElement === toggle;
    toggle.click();
    first.close();
    const fresh = group.isOpen("tools") && toggle.textContent === "Hide Brushes";
    const values = [];
    // A host can refuse a scene synchronously, then open another with
    // the same key before the old factory returns its cleanup hook.
    let releases = 0;
    group.show("preview",{title:"Old",mount({close}) {
      close();
      group.show("preview",{title:"New",mount:() => ({destroy:() => releases++})});
      return {destroy:() => releases++};
    }});
    if (releases !== 1 || !group.isOpen("preview")) throw new Error("Leaked a cancelled mount or closed its replacement");
    group.hide("preview");
    if (releases !== 2) throw new Error("Replacement did not retire once");
    const prompt = () => showAlert(group,"delete",{title:"Delete",message:"<i>One?</i>",
      accept:"Delete",destructive:true,onResult:answer => values.push(answer)});
    const alert = prompt();
    prompt();
    alert.element.dispatchEvent(new KeyboardEvent("keydown",{key:"Enter"}));
    const blocked = group.isOpen("delete") && !alert.element.querySelector("i");
    const confirm = alert.element.querySelector("[data-destructive]");
    confirm.click();
    confirm.click();
    prompt();
    group.destroy();
    toggle.click();

    toggle.style.borderRadius = "7px";
    const lens = defaultGlassLayer(toggle,() => ({strength:.7,bend:16}));
    lens.present();
    const geometry = [[128,64,1],[64,88,2],[76,72,2]].map(([width,height,scale]) => {
      const box = {x:0,y:0,width,height};
      const values = lensParameters({...box,scale,...lens.material(box,scale)});
      return [values[4],values[6],values[14]];
    });
    lens.destroy();
    const radius = toggle.style.borderRadius;
    host.remove();
    return {events,reused,restored,fresh,blocked,values,geometry,radius};
  },src);
  assert.deepEqual(result,{events:["mount","abort","destroy","mount","abort","destroy"],
    reused:true,restored:true,fresh:true,blocked:true,values:[true],
    geometry:[[32,16,-1],[64,32,-2],[72,32,-2]],radius:"7px"});
  return result;
}
