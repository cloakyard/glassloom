import assert from "node:assert/strict";
import { join, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { build } from "esbuild";
import { chromium, firefox, webkit } from "playwright";

const directory = process.argv[2] ? resolve(process.argv[2]) : fileURLToPath(new URL("../../ports/web/", import.meta.url));
const bundle = await build({
  entryPoints: [join(directory, "calendar.mjs")], bundle: true, format: "iife",
  globalName: "calendarAPI", write: false,
});
const locales = ["en-US", "de-DE", "fr-FR", "ar-EG", "ja-JP", "zh-CN", "hi-IN", "es-ES", "pl-PL", "fa-IR",
  "vi-VN", "th-TH", "bn-BD", "ru-RU", "cy-GB", "pt-BR", "uk-UA", "ko-KR", "is-IS", "fi-FI"];

function measure(locales) {
  function luminance(color) {
    const [r, g, b] = color.match(/\d+/g).map(value => {
      const channel = Number(value) / 255;
      return channel <= .04045 ? channel / 12.92 : ((channel + .055) / 1.055) ** 2.4;
    });
    return .2126 * r + .7152 * g + .0722 * b;
  }
  const date = "2024-09-28";
  const picker = calendarAPI.mountDatePicker(document.querySelector("main"), { label: "Arrival", value: date, today: date });
  const get = name => picker.element.querySelector(".gl-calendar-" + name);
  const coarse = matchMedia("(any-pointer: coarse)").matches;
  const failures = [];
  let layouts = 0;
  for (const size of ["large", "desktop"]) {
    const compact = size === "desktop";
    for (const root of [16, 20, 24, 32]) {
      document.documentElement.style.fontSize = root + "px";
      for (const locale of locales) {
        const dir = ["ar-EG", "fa-IR"].includes(locale) ? "rtl" : "ltr";
        picker.update({ locale, dir, size, firstWeekday: locale === "en-US" ? 0 : 1 });
        const fail = cause => failures.push({ size, root, locale, cause });
        const selected = picker.element.querySelector('[aria-pressed="true"]');
        const marker = selected.firstElementChild;
        const title = get("heading");
        const box = picker.element.getBoundingClientRect();
        const day = selected.getBoundingClientRect();
        const px = el => parseFloat(getComputedStyle(el).fontSize);
        if (px(marker) !== root * (compact ? .625 : .875) || px(title) !== root * (compact ? .8125 : 1.0625)
            || px(get("weekdays")) !== root * (compact ? .625 : .75)) fail("text scale");
        if (box.left < 0 || box.right > innerWidth || picker.element.scrollHeight > box.height + 1) fail("bounds");
        if (selected.getAttribute("aria-label") !== new Intl.DateTimeFormat(locale, {
          calendar: "gregory", timeZone: "UTC", year: "numeric", month: "long", day: "numeric",
        }).format(new Date(date)) || marker.textContent !== new Intl.NumberFormat(locale).format(28)) fail("date label");
        const labels = picker.element.querySelectorAll(".gl-calendar-heading, .gl-calendar-marker, .gl-calendar-weekday");
        for (const el of labels) {
          if (el.scrollWidth > el.clientWidth + 1 || el.scrollHeight > el.clientHeight + 1
              || (el !== title && el.getBoundingClientRect().width > day.width + .5)) {
            fail("overflow in " + el.className + " " + el.innerText);
            break;
          }
        }
        if (coarse && !compact && [...picker.element.querySelectorAll("button:not([hidden])")].some(el => {
          const rect = el.getBoundingClientRect();
          return rect.width < 44 || rect.height < 44;
        })) fail("touch cell");
        if (locale === "en-US" && root === 16) {
          const style = getComputedStyle(marker);
          const ink = luminance(style.color), face = luminance(style.backgroundColor);
          if ((Math.max(ink, face) + .05) / (Math.min(ink, face) + .05) < 4.5) fail("selected contrast");
          const expected = compact ? [138, 148, 18.5, 18, 16] : coarse ? [320, 366, 44, 44, 30] : [308, 328, 40, 38, 30];
          if ([box.width, box.height, day.width, day.height, marker.offsetWidth].some((value, i) =>
            Math.abs(value - expected[i]) > .1)) fail("calibrated geometry");
        }
        layouts++;
      }
    }
  }
  picker.destroy();
  return { layouts, failures, coarse };
}

async function exercise(page, touch) {
  await page.evaluate(() => {
    window.sessions = calendarAPI.mountMultiDatePicker(document.querySelector("main"), {
      label: "Sessions", locale: "ar-EG", dir: "rtl", value: ["2024-09-28"],
      anchor: "2024-09-28", excluded: ["2024-09-29"],
    });
  });
  const selected = page.locator('[data-date="2024-09-28"]');
  await selected.focus();
  await page.keyboard.press("ArrowLeft");
  assert.equal(await page.evaluate(() => document.activeElement.dataset.date), "2024-09-30");
  await page.keyboard.press("PageDown");
  assert.deepEqual(await page.evaluate(() => [sessions.cursor, sessions.value]), ["2024-10-30", ["2024-09-28"]]);
  await page.keyboard.press("Space");
  await page.keyboard.press("PageUp");
  if (touch) await selected.tap({ position: { x: 2, y: 2 } });
  else await selected.click();
  assert.deepEqual(await page.evaluate(() => sessions.value), ["2024-10-30"]);
  // A floating host has no explicit width. Its mirrored controls must still
  // participate in intrinsic sizing instead of ending up beyond the left edge.
  await page.evaluate(() => {
    document.querySelector("main").style.cssText = "position:fixed;top:0;left:0";
    sessions.update({ size: "desktop", today: "2024-09-03" });
  });
  await page.getByRole("button", { name: "Go to today" }).click();
  assert.equal(await page.evaluate(() => sessions.cursor), "2024-09-03");
}

for (const engine of [chromium, webkit, firefox]) {
  const browser = await engine.launch();
  try {
    for (const hasTouch of [false, true]) {
      const page = await browser.newPage({ hasTouch, colorScheme: hasTouch ? "dark" : "light",
        viewport: { width: hasTouch ? 320 : 520, height: 760 } });
      await page.setContent('<!doctype html><style>body{margin:0;color-scheme:light dark}</style><main></main>');
      await page.addStyleTag({ path: join(directory, "layout.css") });
      await page.addScriptTag({ content: bundle.outputFiles[0].text });
      const { layouts, failures, coarse } = await page.evaluate(measure, locales);
      assert.deepEqual(failures, []);
      await exercise(page, hasTouch);
      console.log(engine.name(), browser.version(), hasTouch ? "touch" : "mouse",
        coarse ? "coarse" : "fine", layouts, "calendar layouts and RTL keyboard navigation passed");
      await page.close();
    }
  } finally {
    await browser.close();
  }
}
