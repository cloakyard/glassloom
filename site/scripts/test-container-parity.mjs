// Render one shared surface behind two actual controls, including a mid-flight reversal.
import assert from "node:assert/strict";
import {mkdir, readFile, readdir, writeFile} from "node:fs/promises";
import {join} from "node:path";
import {chromium, firefox, webkit} from "playwright";

const pkg = process.env.GLASSLOOM_WEB_PACKAGE;
const modules = (await readdir(pkg)).filter(name => /^glassloom-[a-f0-9]{16}$/.test(name));
assert.equal(modules.length, 1);
const [version] = modules;
const root = join(pkg, version);
const files = new Set(await readdir(root));
const gaps = [32, 20, 16, 12, 8, 4, 0, 4, 8, 12, 8, 16, 20, 32];
const out = process.argv[2];
await mkdir(out, {recursive:true});
for (const [engine, browserType] of Object.entries({chromium, firefox, webkit})) {
  const browser = await browserType.launch({args:engine === "chromium"
    ? ["--use-angle=swiftshader", "--enable-unsafe-swiftshader", "--enable-unsafe-webgpu"] : []});
  try {
    const page = await browser.newPage({viewport:{width:320,height:200}, deviceScaleFactor:2});
    await page.route("http://localhost/**", async route => {
      const name = new URL(route.request().url()).pathname.slice(1);
      if (name) {
        if (!files.has(name)) return route.abort();
        return route.fulfill({contentType:name.endsWith(".mjs") ? "text/javascript" : "text/plain",
          body:await readFile(join(root, name))});
      }
      await route.fulfill({contentType:"text/html", body:`<!doctype html><style>
        body{margin:0}canvas{display:block;width:320px;height:200px;pointer-events:none}
        button{position:absolute;top:78px;width:44px;height:44px;border:0;border-radius:50%;background:transparent}
      </style><canvas aria-hidden="true"></canvas><button aria-label="Decrease"></button>
      <button aria-label="Increase"></button>`});
    });
    await page.goto("http://localhost/");
    const report = await page.evaluate(async () => {
      const {openWebGLRenderer} = await import("/webgl.mjs");
      const {loadShader} = await import("/shader.mjs");
      const canvas = document.querySelector("canvas");
      const {renderer,reason} = await openWebGLRenderer(canvas,await loadShader());
      if (!renderer) throw new Error(reason);
      const source = document.createElement("canvas");
      source.width = 640; source.height = 400;
      const ctx = source.getContext("2d");
      ctx.fillStyle = "#388fa3"; ctx.fillRect(0,0,640,400);
      const sheet = document.createElement("canvas");
      sheet.width = 384; sheet.height = 0;
      window.actions = [0,0];
      const buttons = Array.from(document.querySelectorAll("button"));
      buttons.forEach((button,i) => button.onclick = () => window.actions[i]++);
      window.drawPair = (gap,dark) => {
        const width = 88+gap, x = 160-width/2;
        buttons[0].style.left = x+"px"; buttons[1].style.left = (x+44+gap)+"px";
        const glyphs = document.createElement("canvas");
        glyphs.width = 2*width; glyphs.height = 88;
        const g = glyphs.getContext("2d"); g.fillStyle = "white";
        g.fillRect(36,40,16,8); g.fillRect(2*width-52,40,16,8); g.fillRect(2*width-48,36,8,16);
        renderer.draw(source,[{x,y:78,width,height:44,scale:2,dark,group:{members:2,spacing:32},foreground:glyphs}]);
      };
      window.scan = (gaps,dark) => {
        sheet.height = 128*gaps.length;
        const tiles = sheet.getContext("2d");
        for (const [i,gap] of gaps.entries()) {
          window.drawPair(gap,dark);
          tiles.drawImage(canvas,128,136,384,128,0,i*128,384,128);
        }
        return sheet.toDataURL().split(",")[1];
      };
      const gl = canvas.getContext("webgl2");
      return {renderer:gl.getParameter(gl.getExtension("WEBGL_debug_renderer_info")?.UNMASKED_RENDERER_WEBGL ?? gl.RENDERER)};
    });
    for (const theme of ["light","dark"]) {
      const data = await page.evaluate(([gaps,dark]) => window.scan(gaps,dark),[gaps,theme==="dark"]);
      await writeFile(join(out,engine+"-"+theme+".png"),Buffer.from(data,"base64"));
    }
    await page.evaluate(() => window.drawPair(8,false));
    const clicks = [];
    for (const x of [134,160,186]) {
      await page.mouse.click(x,100);
      clicks.push(await page.evaluate(() => window.actions.slice()));
    }
    const focus = [];
    const traversal = engine === "webkit" ? "focus" : "Tab";
    await page.mouse.click(16,16);
    for (const key of ["Tab","Space","Tab","Enter"]) {
      // WebKit here skips buttons on plain Tab. Focus each explicitly and
      // still require real Space and Return activation through the browser.
      if (key === "Tab" && traversal === "focus")
        await page.getByRole("button").nth(focus.length / 2).focus();
      else await page.keyboard.press(key);
      focus.push(await page.evaluate(() => [document.activeElement.getAttribute("aria-label"),...window.actions]));
    }
    const tree = await page.locator("body").ariaSnapshot();
    await writeFile(join(out,engine+".json"),JSON.stringify({version,browser:browser.version(),...report,gaps,clicks,traversal,focus,tree},null,2)+"\n");
    console.log(engine, clicks, focus, tree);
  } finally { await browser.close(); }
}
