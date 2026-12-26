import assert from "node:assert/strict";
import {execFileSync} from "node:child_process";
import {mkdtemp,rm} from "node:fs/promises";
import {tmpdir} from "node:os";
import {join} from "node:path";
import {fileURLToPath} from "node:url";
import {chromium,firefox,webkit} from "playwright";

export const root = process.argv[2];
const engine = [chromium,firefox,webkit].find(e=>e.name()===(process.argv[3] ?? "chromium"));
if (!engine) throw Error("Expected chromium, firefox or webkit");
if (!root) throw Error("Pass an extracted SwiftUI contact study");

export async function replayTouch(cases,styles,replay,compare) {
  assert(cases.length,"No studies");
  for (const device of new Set(cases.map(c=>c.conditions.device))) {
    const modes = cases.filter(c=>c.conditions.device===device).map(c=>c.conditions.backdrop);
    assert.deepEqual(modes.sort(),["dark","light"],"Expected both appearances for "+device);
  }
  const build = await mkdtemp(join(tmpdir(),"glassloom-contact-"));
  let browser;
  try {
    const builder = fileURLToPath(new URL("../../ports/web/build.mjs",import.meta.url));
    const version = execFileSync(process.execPath,[builder,join(build,"web")],{encoding:"utf8"}).trim();
    browser = await engine.launch();
    console.log(version,engine.name(),browser.version());
    for (const study of cases) {
      const {width,height,scale,device,os,backdrop} = study.conditions;
      console.log(device,os,backdrop);
      const page = await browser.newPage({viewport:{width,height},deviceScaleFactor:scale,
        isMobile:engine!==firefox,hasTouch:true,colorScheme:backdrop});
      await page.route("http://localhost/**",route=>{
        const path = new URL(route.request().url()).pathname;
        if (path==="/") return route.fulfill({contentType:"text/html",body:'<!doctype html><meta name="viewport" content="width=device-width,initial-scale=1">'+styles.map(file=>'<link rel="stylesheet" href="'+file+'.css">').join("")+'<nav></nav>'});
        return route.fulfill({path:join(build,"web",version,path)});
      });
      await page.goto("http://localhost/");
      assert.deepEqual(await page.evaluate(()=>[innerWidth,innerHeight,devicePixelRatio]),[width,height,scale]);
      const outcomes = await page.evaluate(replay,study);
      assert.deepEqual(await page.pageErrors(),[]);
      await page.close();
      compare(study,outcomes,{version,engine:engine.name(),browser:browser.version()});
    }
  } finally {
    await browser?.close();
    await rm(build,{recursive:true,force:true});
  }
}
