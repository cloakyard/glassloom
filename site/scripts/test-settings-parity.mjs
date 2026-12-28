// Replay against ports/web or the module directory of an extracted ZIP.
import {resolve} from "node:path";
import {fileURLToPath} from "node:url";
import {build} from "esbuild";
import {chromium,firefox,webkit} from "playwright";
import {checkLibraryReturn} from "./test-library-consumer.mjs";

const baseline = process.argv.includes("--baseline");
const dir = process.argv[2] ? resolve(process.argv[2]) : fileURLToPath(new URL("../../ports/web/",import.meta.url));
const {outputFiles} = await build({stdin:{resolveDir:dir,contents:`
  export {mountLibrary} from "./library.mjs";
  export {mountLibrarySettings} from "./library-settings.mjs";
`},bundle:true,write:false,format:"esm"});
const src = "data:text/javascript;base64,"+Buffer.from(outputFiles[0].contents).toString("base64");
const report = {};
for (const engine of [chromium,webkit,firefox]) {
  const browser = await engine.launch();
  const runs = report[engine.name()] = {version:browser.version()};
  try {
    for (const colorScheme of ["light","dark"]) {
      const page = await browser.newPage({viewport:{width:1180,height:960},deviceScaleFactor:2,
        colorScheme,reducedMotion:colorScheme==="light" ? "no-preference" : "reduce"});
      page.setDefaultTimeout(5000);
      await page.setContent('<!doctype html><meta name="color-scheme" content="light dark">');
      runs[colorScheme] = await checkLibraryReturn(page,src,{baseline});
      await page.close();
    }
  } finally { await browser.close(); }
}
console.log(JSON.stringify(report,null,2));
