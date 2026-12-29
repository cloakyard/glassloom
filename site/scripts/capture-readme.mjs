// Run npm --prefix site run build:aperture before capturing the actual offline app.
import assert from "node:assert/strict";
import {fileURLToPath} from "node:url";
import {chromium} from "playwright";
import sharp from "sharp";

const app = new URL("../../target/Aperture.html?renderer=webgl",import.meta.url);
const output = fileURLToPath(new URL("../../artwork/aperture-web.webp",import.meta.url));
const browser = await chromium.launch({args:["--use-angle=swiftshader","--enable-unsafe-swiftshader"]});
try {
  const page = await browser.newPage({offline:true,viewport:{width:1024,height:576},deviceScaleFactor:2});
  page.setDefaultTimeout(10000);
  await page.goto(app.href);
  await page.locator('#aperture[data-renderer="WebGL 2"]:not([aria-busy])').waitFor();
  await page.locator("#adjust").click();
  await page.locator("#marks").uncheck();
  await page.locator("#close").click();
  await page.locator("#panel").waitFor({state:"hidden"});
  const lens = page.locator("#sample");
  const box = await lens.boundingBox();
  await page.mouse.move(box.x+box.width/2,box.y+box.height/2);
  await page.mouse.down();
  await page.mouse.move(562,278,{steps:12});
  await page.mouse.up();
  await page.mouse.move(0,0);
  await page.waitForFunction(()=>{
    const r=document.querySelector("#sample").getBoundingClientRect();
    return Math.abs(r.x+r.width/2-562)<1 && Math.abs(r.y+r.height/2-278)<1;
  });
  await page.waitForTimeout(900);
  for (const id of ["clear","circle"]) assert.equal(await page.locator("#"+id).getAttribute("aria-checked"),"true");
  assert.equal(await page.locator(":focus-visible, #sample[data-held], #marks:checked, #fallback:visible").count(),0);
  assert.deepEqual(await page.pageErrors(),[]);
  const result = await sharp(await page.screenshot()).webp({quality:94}).toFile(output);
  console.log(browser.version(), result);
} finally { await browser.close(); }
