// Exercise the packaged Material layers in the built chart without a Chromium debug session.
import assert from "node:assert/strict";
import {mkdir,readFile,readdir,writeFile} from "node:fs/promises";
import {join} from "node:path";
import {fileURLToPath} from "node:url";
import {stripTypeScriptTypes} from "node:module";
import {firefox,webkit} from "playwright";

const [, , folder, out] = process.argv;
assert(folder && out,"Pass an extracted Web package and a new output directory");
const versions = (await readdir(folder)).filter(name=>/^glassloom-[0-9a-f]{16}$/.test(name));
assert.equal(versions.length,1);
const [version] = versions;
const files = new Set((await readdir(join(folder,version))).filter(name=>/\.(mjs|wgsl)$/.test(name)));
const dist = new URL("../dist/",import.meta.url);
const markup = await readFile(new URL("showcase/materials/index.html",dist),"utf8");
const chart = await readFile(new URL("../src/pages/showcase/materials.astro",import.meta.url),"utf8");
const body = chart.split("<script>")[1].split("</script>")[0].replace(/import .*?;\s*/g,"");
const script = stripTypeScriptTypes(`import {mountTouchSlider,materialLayer,mountSurface,thicknesses,loadShader} from "/index.mjs";
const shader = await loadShader();
${body}`);
// Keep the chart's scoped markup and styles. Exclude site navigation scripts.
const html = markup.replace(/<script\b[^>]*>[\s\S]*?<\/script>/g,"") +
  '<script type="module" src="/chart.mjs"></script>';
const expectedEvents = [
  ["contrast: more",true],["color-scheme: dark",true],["contrast: more",false],["color-scheme: dark",false],
  ["color-scheme: dark",true],["contrast: more",true],["color-scheme: dark",false],["contrast: more",false],
];
await mkdir(out);
for (const [engine,backend] of [[firefox,"WebGL 2"],[webkit,"WebGPU"]]) {
  const browser = await engine.launch();
  try {
    for (const scale of [1,2]) {
      const dir = join(out,engine.name()+"-"+scale);
      await mkdir(dir);
      const page = await browser.newPage({viewport:{width:1230,height:970},deviceScaleFactor:scale,colorScheme:"light"});
      const errors = [], loaded = new Set();
      page.on("pageerror",error=>errors.push(error.message));
      page.setDefaultTimeout(15000);
      await page.route("**/*",route=>{
        const {pathname:path} = new URL(route.request().url());
        if (path==="/") return route.fulfill({contentType:"text/html",body:html});
        if (path==="/chart.mjs") return route.fulfill({contentType:"text/javascript",body:script});
        if (path.startsWith("/_astro/layout.") && path.endsWith(".css")) {
          loaded.add("layout.css");
          return route.fulfill({contentType:"text/css",path:join(folder,version,"layout.css")});
        }
        if (/^\/_astro\/[\w.-]+\.css$/.test(path))
          return route.fulfill({contentType:"text/css",path:fileURLToPath(new URL("."+path,dist))});
        const file = path.slice(1);
        if (!files.has(file)) return route.abort();
        loaded.add(file);
        return route.fulfill({path:join(folder,version,file),contentType:file.endsWith(".mjs")?"text/javascript":"text/plain"});
      });
      await page.goto("http://localhost/");
      await page.addStyleTag({content:".chart {position:fixed!important;left:0;top:0;width:640px;z-index:1;border-radius:0!important}"});
      await page.waitForFunction(name=>document.querySelector("#mode").textContent.startsWith(name),backend);
      assert(loaded.has("layout.css") && loaded.has("material.mjs") && [...loaded].some(name=>name.endsWith(".wgsl")));
      const swap = page.locator("#swap");
      await swap.focus();
      const events = await page.evaluateHandle(()=>{
        const observed = [];
        for (const name of ["color-scheme: dark","contrast: more"]) {
          const match = matchMedia("(prefers-"+name+")");
          match.addEventListener("change",e=>observed.push([name,e.matches]));
        }
        return observed;
      });
      const states = [];
      async function capture(theme,step) {
        const high = step.startsWith("contrast"), shifted = step.endsWith("shift");
        await page.emulateMedia({colorScheme:theme,contrast:high?"more":"no-preference"});
        if (shifted!==await swap.isChecked()) await page.keyboard.press("Space");
        await page.waitForFunction(({theme,high,backend})=>{
          const mode = document.querySelector("#mode").textContent;
          return document.querySelector("#theme").textContent===theme &&
            matchMedia("(prefers-contrast: more)").matches===high &&
            document.querySelector(".chart canvas:last-of-type").hidden===high &&
            (high ? mode.includes("Increased contrast") : mode.startsWith(backend));
        },{theme,high,backend});
        assert.equal(await page.locator("#blurScale").isDisabled(),high);
        assert.equal(await page.locator("#solid").isDisabled(),high);
        assert.equal(await swap.isChecked(),shifted);
        assert(await swap.evaluate(el=>el===document.activeElement));
        const name = theme+"-"+step;
        await page.locator(".chart").screenshot({path:join(dir,name+".png")});
        states.push(name);
      }
      // Change theme in both directions while the chart is solid. Resume
      // once on the swapped artwork and once on the original artwork.
      await capture("light","normal");
      await capture("light","shift");
      await capture("light","contrast-shift");
      await capture("light","contrast");
      await capture("dark","contrast");
      await capture("dark","contrast-shift");
      await capture("dark","shift");
      await capture("dark","normal");
      await capture("light","restored");
      await capture("dark","restored");
      await capture("dark","contrast-return");
      await capture("light","contrast-return");
      await capture("light","reset");
      assert.deepEqual(errors,[]);
      const report = {version,browser:engine.name(),build:browser.version(),backend,scale,states,events:await events.jsonValue()};
      assert.deepEqual(report.events,expectedEvents);
      await writeFile(join(dir,"host.json"),JSON.stringify(report,null,2)+"\n");
      console.log(version,engine.name(),backend,scale,states.length,"captures");
      await page.close();
    }
  } finally { await browser.close(); }
}
