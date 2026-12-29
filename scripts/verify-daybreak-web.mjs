// Run public Daybreak controls at 1x and 2x with the native scene dimensions.
import {fileURLToPath} from "node:url";
import {writeFile} from "node:fs/promises";
import {chromium,firefox,webkit} from "../site/node_modules/playwright/index.mjs";
import {checkDaybreak} from "../site/scripts/test-daybreak.mjs";

const file = process.argv[2];
if (!file) throw new Error("Expected a new report path");
process.env.DAYBREAK_SWIFTUI = fileURLToPath(new URL("../evidence/verification/daybreak/mac/swiftui/", import.meta.url));
const report = {};
for (const engine of [chromium,firefox,webkit]) {
  const accelerated = engine===chromium;
  const browser = await engine.launch(accelerated ? {args:[
    "--enable-unsafe-webgpu", "--use-angle=swiftshader", "--enable-features=Vulkan", "--use-vulkan=swiftshader",
  ]} : {});
  try {
    report[engine.name()] = await checkDaybreak(browser,accelerated);
  } finally {
    await browser.close();
  }
}
await writeFile(file,JSON.stringify(report,null,2)+"\n",{flag:"wx"});
