// A control for host stalls in the unpaced touch driver. This page contains no Glassloom code.
import {createRequire} from "node:module";
import {openTouch} from "../../../../site/scripts/inspect/contact.mjs";
const {chromium} = createRequire(new URL("../../../../site/scripts/inspect.mjs",import.meta.url))("playwright");
const browser = await chromium.launch();
try {
  const page = await browser.newPage({viewport:{width:900,height:720},hasTouch:true});
  await page.setContent('<main style="height:2000px"></main>');
  for(const source of ["driver","page"]) for(const delay of [0,150,500,0]) {
    await page.evaluate(({delay,source})=>{
      scrollTo(0,53);
      if (source==="page" && delay) {
        window.addEventListener("pointercancel",()=>requestAnimationFrame(()=>{
          const until = performance.now()+delay;
          while (performance.now()<until) {} // Intentional bounded stall on this blank test page.
        }),{once:true});
      }
      const trace = window.trace = [];
      function track(t) {
        trace.push([t,scrollY]);
        if(trace===window.trace) requestAnimationFrame(track);
      }
      requestAnimationFrame(track);
    },{source,delay});
    const touch = await openTouch(page,page.locator("main"));
    try {
      await touch.start(402,360);
      for(let i=1;i<=6;i++) {
        if(source==="driver" && i===2 && delay) await page.waitForTimeout(delay);
        await touch.move(402,360-20*i);
      }
      await touch.lift();
      await page.waitForTimeout(700);
      const trace = await page.evaluate(()=>window.trace);
      console.log(JSON.stringify({browser:browser.version(),source,delay,pointer:await touch.read(),trace}));
    } finally { await touch.close(); }
  }
} finally { await browser.close(); }
