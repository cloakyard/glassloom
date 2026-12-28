// Exercise the standalone inspector without the source tree or an HTTP server.
import assert from "node:assert/strict";
import {pathToFileURL} from "node:url";
import {chromium, firefox, webkit} from "playwright";

for (const engine of [chromium, firefox, webkit]) {
  const browser = await engine.launch();
  try {
    const page = await browser.newPage({offline: true});
    const errors = [];
    page.on("pageerror", e => errors.push(e.message));
    await page.goto(pathToFileURL(process.argv[2]).href);
    await page.waitForSelector("body[data-ready]");
    const seek = page.locator("#seek");
    const frames = new Set();
    let missing = 0;
    for (const session of [0, 1]) {
      await page.emulateMedia({colorScheme: session ? "dark" : "light"});
      await page.selectOption("#session", {index: session});
      for (const index of [0, 1, 2]) {
        await page.setViewportSize({width: [320, 390, 1024][index], height: 760});
        await page.selectOption("#gesture", {index});
        await page.click("#peak");
        const peak = await seek.inputValue();
        assert.ok(Number(peak) > 0);
        assert.match(await page.textContent("tr.web td:nth-child(4)"), /^-\d+\.\d\d$/);
        await page.click("#lift");
        assert.equal(await page.textContent("#phase"), "Released");
        await page.click("#prev");
        assert.equal(await page.textContent("#phase"), "Pressed");
        await page.click("#next");
        assert.equal(await page.textContent("#phase"), "Released");
        await seek.press("End");
        assert.ok(await page.isDisabled("#next"));
        await seek.press("Home");
        assert.ok(await page.isDisabled("#prev"));
        await seek.press("ArrowRight");
        assert.equal(await seek.inputValue(), "1");
        const result = await page.evaluate(() => {
          const seek = document.querySelector("#seek");
          const ctx = document.querySelector("canvas").getContext("2d");
          const rows = [];
          for (let i = 0; i <= Number(seek.max); ++i) {
            seek.value = i;
            seek.dispatchEvent(new Event("input"));
            const pixels = ctx.getImageData(0, 0, 350, 60).data;
            if (pixels[3] !== 255 || pixels[0] === pixels[4*(350*30+110)])
              throw Error("Missing bar crop at "+i);
            const empty = document.querySelector("tr.native td").textContent === "—";
            if (empty !== document.querySelector(".native .mark").hidden ||
                empty !== (document.querySelector("tr.web td:nth-child(4)").textContent === "—"))
              throw Error("Guessed a hidden contour");
            rows.push([document.querySelector("#frame").textContent, empty]);
          }
          if (document.documentElement.scrollWidth > innerWidth) throw Error("Horizontal overflow");
          return rows;
        });
        for (const [frame, empty] of result) {
          frames.add(session+" "+frame);
          if (empty) ++missing;
        }
      }
    }
    assert.equal(frames.size, 445);
    assert.equal(missing, 66); // Exclude one readable idle frame per gesture.
    assert.deepEqual(errors, []);
    console.log(engine.name(), frames.size, "frames,", missing, "unreadable contours marked");
  } finally {
    await browser.close();
  }
}
