// Dispatch against the public controllers so a host can veto a route change
// even when the input came from a nested icon or a keyboard activation.
import assert from "node:assert/strict";
import {fileURLToPath} from "node:url";
import {build} from "esbuild";
import {chromium, firefox, webkit} from "playwright";

const {outputFiles} = await build({
  entryPoints:[fileURLToPath(new URL("../../ports/web/navigation.mjs",import.meta.url))],
  bundle:true,write:false,format:"iife",globalName:"nav",loader:{".wgsl":"text"},
});

for (const engine of [chromium,webkit,firefox]) {
  const browser = await engine.launch();
  try {
    const page = await browser.newPage();
    await page.addScriptTag({content:outputFiles[0].text});
    const check = await page.evaluate(() => {
      const attempts = [], escaped = [];
      for (const action of ["destination","back","home","restore","folder","toggle-sidebar"]) {
        for (const block of ["cancel","aria-disabled","inert","hidden","fieldset","allowed"]) {
          const host = document.body.appendChild(document.createElement("div"));
          const shadow = host.attachShadow({mode:"open"});
          shadow.innerHTML = `<fieldset>
            <div id="stack">
              <div data-route="root"><button data-destination="album">Open album</button></div>
              <div data-route="album"><button data-destination="photo">View photo</button></div>
              <div data-route="photo"><button data-destination disabled>End of album</button></div>
              <button data-back>Back</button><button data-home>Home</button><button data-restore>Restore</button>
            </div>
            <div id="split"><div data-sidebar><button data-folder="library">Library</button>
              <button data-folder="favorites">Favorites</button></div>
              <div data-detail="library"></div><div data-detail="favorites"></div>
              <button data-toggle-sidebar>Sidebar</button>
            </div></fieldset>`;
          const changes = [];
          const stack = nav.mountNavigationStack(shadow.querySelector("#stack"),v=>changes.push(v));
          const split = nav.mountSplitView(shadow.querySelector("#split"),{onChange:v=>changes.push(v)});
          stack.update({path:["home","back"].includes(action) ? ["album"] : [],saved:["album","photo"]});
          const snapshot = () => JSON.stringify([stack.value,split.value]);
          const before = snapshot();
          const button = shadow.querySelector("[data-"+action+"]:enabled");
          if (block==="allowed") button.focus();
          const icon = button.appendChild(document.createElement("span"));
          if (block==="cancel") host.addEventListener("click",event=>event.preventDefault(),{capture:true});
          else if (block==="fieldset") shadow.querySelector("fieldset").disabled=true;
          else if (block!=="allowed") host.setAttribute(block,"true");
          icon.dispatchEvent(new MouseEvent("click",{bubbles:true,composed:true,cancelable:true}));
          const active = block==="allowed";
          if (changes.length!==Number(active) || (before!==snapshot())!==active) escaped.push([action,block]);
          if (active && (action==="destination" || action==="folder")) {
            const target = action==="folder" ? "[data-toggle-sidebar]" : "[data-destination=photo]";
            if (shadow.activeElement!==shadow.querySelector(target)) escaped.push([action,"focus"]);
          }
          attempts.push(action);
          stack.destroy();
          split.destroy();
          host.remove();
        }
      }
      return {attempts:attempts.length, escaped};
    });

    await page.evaluate(() => {
      const root = document.body.appendChild(document.createElement("section"));
      root.innerHTML = `<div data-route="root"><button data-destination="album">Open album</button></div>
        <div data-route="album"><button data-destination="photo">View photo</button></div>
        <div data-route="photo"><button data-destination disabled>End of album</button></div>
        <button data-back>Back</button>`;
      window.paths = [];
      nav.mountNavigationStack(root,value => window.paths.push(value.path));
    });
    await page.getByText("Open album").focus();
    for (let n=0;n<3;n++) await page.keyboard.down("Enter");
    await page.keyboard.up("Enter");
    const held = await page.evaluate(()=>window.paths);
    console.log(engine.name(),browser.version(),JSON.stringify({check,held}));
    assert.deepEqual(check,{attempts:36,escaped:[]});
    assert.deepEqual(held,[["album"]]);
    await page.keyboard.press("Enter");
    assert.deepEqual(await page.evaluate(()=>window.paths),[["album"],["album","photo"]]);
  } finally { await browser.close(); }
}
