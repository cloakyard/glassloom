import assert from "node:assert/strict";
import { chromium, firefox, webkit } from "playwright";

const origin = process.env.SITE_URL || "http://127.0.0.1:4321";
const pages = ["/", "/showcase/", "/showcase/preview/", "/showcase/studies/", "/guide/", "/components/", "/roadmap/", "/source/", "/privacy/"];

async function checkPreviewFilm(page) {
  await page.goto(new URL("/showcase/preview/", origin).href);
  const film = page.locator("video");
  await page.waitForFunction(() => document.querySelector("video")?.readyState >= 1);
  assert.deepEqual(await film.evaluate(v => [v.videoWidth, v.videoHeight, v.paused]), [1920, 1080, true]);
  await film.evaluate(v => {
    v.textTracks[0].mode = "hidden";
    v.muted = true;
    return v.play();
  });
  await page.waitForFunction(() => document.querySelector("video").currentTime > 0.2);
  assert.equal(await film.evaluate(v => Math.round(v.duration * 10)), 240);
  await film.evaluate(v => { v.pause(); v.currentTime = 8.5; });
  await page.waitForFunction(() => document.querySelector("video").textTracks[0].activeCues?.[0]?.text.includes("180%"));
  await film.evaluate(v => { v.currentTime = 11.5; });
  await page.waitForFunction(() => document.querySelector("video").textTracks[0].activeCues?.[0]?.text.includes("One pick"));
  const href = await page.getByRole("link", { name: "Download the film" }).getAttribute("href");
  assert.equal(href, await film.locator("source").getAttribute("src"));
}

async function checkShell(page, route, width, textSize) {
  await page.setViewportSize({ width, height: 900 });
  await page.goto(new URL(route, origin).href);
  await page.evaluate(size => { document.documentElement.style.fontSize = size + "px"; }, textSize);
  assert.equal(await page.locator("h1").count(), 1);
  assert.match(await page.title(), /Glassloom/);
  assert.equal(await page.locator('link[rel="canonical"]').getAttribute("href"), new URL(route, "https://glassloom.cloakyard.com").href);
  assert.equal(await page.locator(".air-page-brand span").textContent(), "Glassloom");
  assert.equal(await page.locator(".air-page-brand").getAttribute("aria-label"), "Glassloom home");
  const repo = process.env.PUBLIC_REPOSITORY_URL?.replace(/\/$/, "") || "https://github.com/cloakyard/glassloom";
  assert.equal(await page.locator("footer nav a").nth(1).getAttribute("href"), repo);
  assert.equal(await page.locator("footer nav a").nth(2).getAttribute("href"), repo + "/blob/main/LICENSE");
  assert.deepEqual((await page.locator("footer nav a").allTextContents()).map(s => s.trim()),
    ["Privacy", "Source", "MIT license", "Cloakyard", "Buy me a coffee"]);
  assert(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth + 1), route);
  const menu = page.locator(".mobile-nav");
  if (width <= 640) {
    const summary = menu.locator("summary");
    await summary.focus();
    await page.keyboard.press("Enter");
    assert(await menu.evaluate(el => el.open));
    assert.equal(await menu.locator("nav a").count(), 5);
    assert(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth + 1), route);
    await page.keyboard.press("Escape");
    assert(await summary.evaluate(el => !el.parentElement.open && el === document.activeElement));
  }
  if (route === "/guide/") {
    const registry = page.locator('section[aria-labelledby="install-from-cratesio"]');
    assert.equal(await registry.getByRole("link", { name: "published version" }).getAttribute("href"),
      "https://crates.io/crates/glassloom/0.1.0");
    assert.equal((await registry.locator("pre").innerText()).trim(), "cargo add glassloom@0.1.0");
    assert.equal(await registry.locator('a[href="/roadmap/#cratesio-release"]').count(), 1);
    const firstApp = page.locator('section[aria-labelledby="start-a-standalone-app"]');
    assert.match(await firstApp.innerText(), /cargo new my-glassloom-app/);
    assert.match(await firstApp.innerText(), /cargo add glassloom@0\.1\.0/);
    const sampleURL = await firstApp.locator('a[href="/source/registry-slider.rs.txt"]').getAttribute("href");
    const sample = await page.request.get(new URL(sampleURL, origin).href);
    assert.equal(sample.status(), 200);
    assert.match(await sample.text(), /glassloom::gpui_linux::current_platform/);
    assert.doesNotMatch(await page.locator("main").innerText(),
      /cargo add --path|scripts\/(install|prepare)|vendor\/glassloom|glassloom\s*=\s*\{[^}]*path\s*=|git clone/);
    assert.equal(await page.locator('a[href="/source/api-0.1.rs.txt"]').count(), 1);
    assert.equal(await page.locator('section[aria-labelledby="platform-support"] tbody tr').count(), 3);
    assert.equal(await page.locator("#measure-frame-times").count(), 1);
    assert.equal(await page.getByRole("link", { name: "Listen to the comparisons" }).getAttribute("href"),
      "/showcase/studies/#library-speech");
  }
  if (route === "/roadmap/") {
    assert.equal(await page.locator("#cratesio-release").count(), 1);
    assert.equal(await page.locator('a[href="/guide/#install-from-cratesio"]').count(), 1);
    assert.equal(await page.locator('a[href="/guide/#api-compatibility"]').count(), 1);
    assert(await page.locator('a[href="/guide/#platform-support"]').count() > 0);
    assert(await page.locator('a[href="/showcase/studies/#frame-times"]').count() > 0);
    const milestones = page.locator('section[aria-labelledby="release-milestones"] li strong');
    const labels = await milestones.allTextContents();
    assert(labels.length > 0 && labels.every(label => ["Done", "Pending"].includes(label)));
    const done = labels.filter(label => label === "Done").length;
    const phases = await page.locator(".phase-progress a").evaluateAll(links => links.map(link => {
      const heading = document.getElementById(link.hash.slice(1));
      const checks = [...heading.nextElementSibling.querySelectorAll("li > strong")];
      const done = checks.filter(node => node.textContent === "Done").length;
      return {
        count: checks.length, name: heading.textContent.endsWith(link.firstElementChild.textContent),
        total: link.querySelectorAll(".phase-track span").length, done,
        verified: link.querySelectorAll(".verified").length,
        label: link.children[1].textContent === `${done} of ${checks.length} verified`,
      };
    }));
    assert.equal(phases.length, await page.locator('section[aria-labelledby="release-milestones"] h3').count());
    assert(phases.every(p => p.name && p.label && p.total === p.count && p.verified === p.done));
    assert.equal(phases.reduce((n, p) => n + p.count, 0), labels.length);
    const summary = page.locator('article a[href="#release-milestones"]').locator("..");
    const text = await summary.innerText();
    assert(text.includes(`${labels.length-done} of ${labels.length} release checks remain open`));
    assert(!(await page.locator("article").innerText()).includes("% complete"));
    assert(labels.includes("Pending"));
    const latency = milestones.locator("..").filter({hasText: "end-to-end p95 budgets"});
    assert.equal(await latency.locator("strong").innerText(), "Pending");
  }
  if (route === "/") {
    const type = await page.locator("h1").evaluate(el => {
      const style = getComputedStyle(el);
      return { size: parseFloat(style.fontSize), weight: style.fontWeight };
    });
    const expected = Math.min(4.5 * textSize, Math.max(2.5 * textSize, width * 0.055));
    assert(Math.abs(type.size - expected) < 0.05);
    assert.equal(type.weight, "400");
    const wordsFit = await page.locator(".air-segment span").evaluateAll(labels =>
      labels.every(label => label.offsetHeight < parseFloat(getComputedStyle(label).lineHeight) * 1.5));
    assert(wordsFit, "Material or appearance label broke inside a word");
    assert.equal(await page.locator("#measurements, main .measurement-study, main video").count(), 0);
    assert.equal(await page.locator('main a[href="/showcase/"]').count(), 1);
  } else if (route.startsWith("/showcase/")) {
    assert.equal(await page.locator('.desktop-nav a[href="/showcase/"][aria-current]').count(), 1);
    if (route === "/showcase/preview/") {
      assert.equal(await page.locator("main video[controls]").count(), 1);
      assert.equal(await page.locator("main summary").innerText(), "Film transcript");
      return;
    }
    assert.equal(await page.locator("main details, main summary").count(), 0);
    if (route === "/showcase/") {
      assert.equal(await page.locator(".highlight video:visible").count(), 4);
    } else {
      assert(await page.locator(".measurement-study").count() >= 38);
      const stepped = page.locator("#stepped-slider");
      assert(await stepped.evaluate(el => el.scrollWidth <= el.clientWidth + 1));
      assert.equal(await stepped.locator('a[href="/source/slider-presentation.txt"]').count(), 1);
      assert(await page.locator(".study-index a").evaluateAll(items =>
        items.every(a => document.getElementById(a.hash.slice(1))?.getAttribute("tabindex") === "-1")));
    }
  } else {
    const targets = await page.locator(".air-contents a").evaluateAll(links => links.map(a =>
      document.getElementById(a.hash.slice(1))?.getAttribute("tabindex")));
    assert(targets.length && targets.every(value => value === "-1"), route);
  }
}

async function checkLibrarySpeech(page) {
  await page.goto(new URL("/showcase/studies/#library-speech", origin).href);
  const study = page.locator("#library-speech");
  const url = await study.locator(".study-links a").evaluate(a => a.href);
  const { runs } = await (await page.request.get(url)).json();
  for (const [step, left, right] of [
    ["shortcut", "wtype-shortcut", "fixed-shortcut"],
    ["button", "wtype-button", "fixed-button"],
    ["filter", "fixed-shortcut", "fixed-gtk"],
  ]) {
    await study.locator('input[value="' + step + '"]').check();
    assert(await study.locator("audio").evaluateAll(items => items.every(a => a.paused)));
    const figure = study.locator("figure:visible");
    assert.equal(await figure.getAttribute("data-speech"), step);
    const clips = await figure.locator(".recording").all();
    assert.equal(clips.length, 2);
    for (const [i, clip] of clips.entries()) {
      const report = runs[[left, right][i] + "/wayland-1"][step === "filter" ? "filter" : "settings"];
      assert.equal(await clip.locator("span").innerText(), "Focus on " + report.focus.name);
      assert.equal(await clip.locator("p").innerText(), report.phrases.length
        ? "“" + report.phrases.join(" ") + "”" : "No speech requested.");
      const audio = clip.locator("audio");
      const src = await audio.evaluate(a => a.src);
      assert((await page.request.head(src)).ok(), src);
      assert(await audio.evaluate(a => a.paused && a.controls && !a.autoplay && a.preload === "none"));
      await audio.evaluate(a => { a.muted = true; return a.play(); });
      assert.equal(await study.locator("audio").evaluateAll(items => items.filter(a => !a.paused).length), 1);
    }
    assert(await study.evaluate(el => el.scrollWidth <= el.clientWidth + 1));
  }
  await study.locator('input[value="shortcut"]').check();
  assert(await study.locator("audio").evaluateAll(items => items.every(a => a.paused)));
}

async function checkComponents(page) {
  await page.goto(new URL("/roadmap/", origin).href);
  await page.getByRole("link", {name: "SwiftUI component parity"}).click();
  await page.waitForURL("**/components/");
  const query = page.locator("#component-query");
  const rows = page.locator(".component-row:visible");
  const count = page.locator("#matches");
  const status = page.locator("#component-status");
  await query.waitFor();
  const total = await rows.count();
  assert(total > 130);
  assert.equal(await count.innerText(), `${total} entries`);
  assert.equal(await page.locator("#component-clear").isVisible(), false);
  for (const name of ["Gauge", "ProgressView", "ViewThatFits", "GeometryReader", "Color", "Canvas", "Path"]) {
    await query.fill("Glass" + name);
    assert.equal(await rows.locator("dt a").innerText(), name);
    assert.equal(await rows.locator(".component-evidence a").count(), ["Color", "Gauge", "ProgressView"].includes(name) ? 3 : 2);
  }
  for (const style of ["GlassCheckbox", "GlassSwitch", "GlassButton::toggle"]) {
    await query.fill(style);
    assert.equal(await rows.locator("dt a").innerText(), "Toggle");
  }
  await query.fill("glassstepper");
  assert.equal(await rows.locator("dt a").innerText(), "Stepper");
  assert.equal(await rows.locator(".component-evidence a").count(), 2);
  await query.fill("glassslider");
  assert.equal(await rows.locator(".component-evidence a").count(), 3);
  const trace = await rows.locator(".component-evidence a").nth(1).getAttribute("href");
  assert.equal(trace, "/source/slider-presentation.txt");
  const { totals } = await (await page.request.get(new URL(trace, origin).href)).json();
  assert.equal(totals.painted.first_capture.after.miss, 1);
  assert.equal(totals.presented.first_capture.before.hit, totals.presented.drags);
  assert.equal(await rows.locator(".component-evidence a").last().getAttribute("href"), "/source/settings-access.txt");
  assert.equal(await count.innerText(), "1 entry");
  assert.equal(await rows.locator("dt a").innerText(), "Slider");
  await page.locator("#component-clear").click();
  assert.equal(await rows.count(), total);
  assert(await query.evaluate(el => el === document.activeElement));
  await status.selectOption("Partial");
  const partial = await rows.count();
  assert(partial > 0 && (await page.locator("#coverage + p").innerText()).includes(`${partial} partial`));
  const evidence = await rows.locator(".component-evidence a").evaluateAll(items => items.map(a => a.href));
  for (const url of new Set(evidence)) assert((await page.request.head(url)).ok(), url);
  await query.fill("no-such-component");
  assert.equal(await rows.count(), 0);
  assert((await count.innerText()).includes("No matches"));
  await page.locator("#component-reset").click();
  assert.equal(await rows.count(), total);
  assert.equal(await query.inputValue(), "");
  const platform = page.locator("#component-platform");
  const results = await page.locator("#platform-coverage tbody tr").evaluateAll(trs =>
    trs.map(tr => [...tr.querySelectorAll("td")].map(cell => Number(cell.textContent))));
  assert.equal(results.length, 3);
  let open = 0, missing = 0, pairs = 0;
  for (const [i, [passed, started, planned, pending]] of results.entries()) {
    await platform.selectOption(String(i));
    assert(await status.locator('option[value="Reference"]').isDisabled());
    assert.equal(pending, started + planned);
    for (const [key, n] of [["open", pending], ["Verified", passed], ["Partial", started], ["Planned", planned]]) {
      await status.selectOption(key);
      assert.equal(await rows.count(), n);
    }
    open += pending;
    missing += planned;
    pairs += pending + passed;
  }
  const summary = await page.locator("#pair-summary").innerText();
  assert(summary.includes(`${open} of ${pairs} component–platform pairs`));
  assert(summary.includes(`${pairs - missing} have evidence (${((pairs - missing) * 100 / pairs).toFixed(1)}%)`));
  await page.locator("#component-reset").click();
  assert.equal(await platform.inputValue(), "");
  assert(await status.locator('option[value="Reference"]').isEnabled());
  assert.equal(await rows.count(), total);
  const priority = page.getByLabel("Release priority", {exact: true});
  const tierCounts = await page.locator("#priority-coverage tbody tr").evaluateAll(trs =>
    trs.map(tr => [...tr.cells].map(cell => cell.textContent.trim())));
  assert.deepEqual(tierCounts.map(row => row[0]), ["Must have", "Good to have", "Post-1.0"]);
  for (const [name, components, fraction, pending] of tierCounts) {
    const [verified, n] = components.split("/").map(Number);
    await priority.selectOption({label: name});
    assert.equal(await rows.count(), n);
    assert(await rows.evaluateAll((rs, label) => rs.every(r => r.dataset.priority === label), name));
    assert(await status.locator('option[value="Reference"]').isDisabled());
    const states = await rows.evaluateAll(rs => rs.map(r => r.dataset.platforms.split(",")));
    assert.equal(verified, states.filter(ss => ss.every(s => s === "Verified")).length);
    assert.equal(fraction, states.flat().filter(s => s !== "Planned").length + "/" + states.flat().length);
    assert.equal(Number(pending), states.flat().filter(s => s !== "Verified").length);
    await platform.selectOption("2");
    await status.selectOption("open");
    assert.equal(await rows.count(), states.filter(ss => ss[2] !== "Verified").length);
    await page.locator("#component-reset").click();
  }
  await priority.selectOption({label: "Must have"});
  await query.fill("GlassCheckbox");
  assert.equal(await rows.locator("dt a").innerText(), "Toggle");
  await page.locator("#component-reset").click();
  await status.selectOption("Reference");
  assert(await rows.locator("dt a").evaluateAll(items => items.some(a => a.textContent === "PhotosPicker")));
  const noJS = await page.context().browser().newPage({javaScriptEnabled: false});
  await noJS.goto(new URL("/components/", origin).href);
  assert.equal(await noJS.locator(".component-row:visible").count(), total);
  assert.equal(await noJS.locator("#component-tools").isVisible(), false);
  assert.equal(await noJS.locator("#priority-coverage tbody tr").count(), 3);
  assert.equal(await noJS.locator(".component-priority").count(), tierCounts.reduce((sum, row) => sum + Number(row[1].split("/")[1]), 0));
  await noJS.close();
}

async function checkDisplayStep(page) {
  await page.goto(new URL("/showcase/studies/#display-step", origin).href);
  const study = page.locator("#display-step");
  const figure = study.locator("figure:visible");
  const response = await page.request.get(await figure.getByText("All trials").evaluate(a => a.href));
  const report = await response.json();
  assert.equal(report.processes, 12);
  assert.equal(Object.keys(report.runs).length, 48);
  for (const theme of ["dark", "light"]) {
    await page.locator(`input[name=appearance][value=${theme}]`).check();
    for (const rate of [60, 120]) {
      await study.locator(`input[name=display-rate][value="${rate}"]`).check();
      for (const app of ["swiftui", "gpui", "updates-direct"]) {
        await study.locator(`input[name=display-app][value=${app}]`).check();
        assert.equal(await figure.count(), 1);
        const key = `${theme}/${app}/${rate}`;
        const run = report.runs[`${key}/${rate === 60 ? 1 : 0}`];
        const rows = [run.window, run.display];
        assert.deepEqual(await figure.locator(".capture-pair span").allTextContents(),
          rows.map(frame => frame.first_ms.toFixed(1) + " ms"));
        const shift = report.comparisons[key].window_shift_ms;
        assert((await figure.locator("figcaption").innerText()).includes(
          Math.abs(shift).toFixed(1) + " ms " + (shift < 0 ? "earlier" : "later")));
        for (const state of ["Before", "After"]) {
          await study.locator(`input[name=display-frame][value=${state}]`).check();
          const actual = await figure.locator(".tile").evaluateAll(tiles => Promise.all(tiles.map(async tile => {
            const style = getComputedStyle(tile);
            const img = new Image();
            img.src = style.backgroundImage.match(/url\(["']?([^"')]+)/)[1];
            await img.decode();
            const [x, y] = style.backgroundPosition.split(" ").map(parseFloat);
            return Math.round(y / 100 * (img.naturalHeight / 80 - 1)) * 10 + Math.round(x / 100 * 9);
          })));
          assert.deepEqual(actual, rows.map(f => state === "Before" ? f.before_tile : f.changed_tile));
        }
        assert(await study.evaluate(el => el.scrollWidth <= el.clientWidth + 1));
      }
    }
  }
}

async function checkInputPairs(page) {
  await page.goto(new URL("/showcase/studies/#input-pairs", origin).href);
  const study = page.locator("#input-pairs");
  const figure = study.locator("figure:visible");
  for (const [key, label] of [["dual", "Paired recordings"], ["single", "Original trials"]]) {
    const dual = key === "dual";
    await study.locator(`input[name=pair-stream][value=${key}]`).check();
    const report = await (await page.request.get(await figure.getByText(label).evaluate(a => a.href))).json();
    assert.equal(report.processes, 16);
    assert.equal(report.reversed, dual);
    for (const theme of ["dark", "light"]) {
      await page.locator(`input[name=appearance][value=${theme}]`).check();
      for (const rate of [60, 120]) {
        await study.locator(`input[name=pair-rate][value="${rate}"]`).check();
        for (const mode of ["short", "even"]) {
          await study.locator(`input[name=pair-mode][value=${mode}]`).check();
          assert.equal(await figure.count(), 1);
          const rows = await figure.locator(".pair-run").evaluateAll(nodes => nodes.map(n => ({
            gap: n.querySelector("div span").textContent,
            second: n.querySelector("small").textContent,
            match: n.querySelector(".gap-match")?.textContent,
            counts: [...n.querySelectorAll(".pair-count")].map(c => ({
              count: c.lastElementChild.textContent, pct: parseFloat(c.querySelector(".pair-track span").style.width),
            })),
          })));
          assert.equal(rows.length, 4);
          for (const [i, app] of ["swiftui", "gpui", "adaptive", "timeout"].entries()) {
            const { outward: sample, matched } = report.runs[`${theme}/${app}/${rate}`].spacing[mode];
            assert.equal(sample.pairs, 72);
            assert.equal(rows[i].gap, `Median gap ${sample.median_ms.toFixed(2)} ms`);
            const stages = dual ? ["view", "window", "display"] : ["view", "window"];
            assert.equal(rows[i].counts.length, stages.length);
            assert(rows[i].second.includes(`caught ${(sample.display ?? sample.window).second} of 72 `));
            if (dual) assert(rows[i].second.includes(`${sample.agreement.first.both} of 72 first positions appeared in both`));
            assert.equal(Boolean(rows[i].match), dual && app !== "swiftui");
            if (matched) {
              assert.equal(matched.pairs, matched.first_steps.length);
              if (matched.pairs) {
                assert(rows[i].match.includes(`${matched.gpui.first_display} of ${matched.pairs} first positions`));
                assert(rows[i].match.includes(`${matched.swiftui.first_display} of ${matched.pairs} for SwiftUI`));
              } else assert(rows[i].match.includes("No SwiftUI pairs"));
            }
            for (const [j, stage] of stages.entries()) {
              assert.equal(rows[i].counts[j].count, `${sample[stage].first} of 72`);
              assert(Math.abs(rows[i].counts[j].pct * 0.72 - sample[stage].first) < 0.001);
            }
          }
          assert(await study.evaluate(el => el.scrollWidth <= el.clientWidth + 1));
        }
      }
    }
  }
}

async function checkAdaptiveRedraws(page) {
  await page.goto(new URL("/showcase/studies/#adaptive-redraws", origin).href);
  const study = page.locator("#adaptive-redraws");
  const figure = study.locator("figure:visible");
  const load = async label => (await page.request.get(await figure.getByText(label).evaluate(a => a.href))).json();
  const reports = [await load("Original trials"), await load("Reverse trials")];
  const analysis = await load("Input timing");
  const limit = Math.max(...reports.flatMap(report => Object.values(report.runs).flatMap(t =>
    t.rest ? [t.rest.return.submitted, t.rest.isolated.submitted] : [])));
  for (const [index, order] of ["original", "reverse"].entries()) {
    const report = reports[index];
    assert.equal(report.processes, 16);
    assert.equal(report.reversed, index === 1);
    await study.locator(`input[name=adaptive-order][value=${order}]`).check();
    for (const theme of ["dark", "light"]) {
      await page.locator(`input[name=appearance][value=${theme}]`).check();
      for (const rate of [60, 120]) {
        await study.locator(`input[name=adaptive-rate][value="${rate}"]`).check();
        for (const phase of ["return", "isolated"]) {
          await study.locator(`input[name=adaptive-phase][value=${phase}]`).check();
          assert.equal(await figure.count(), 1);
          const bars = await figure.locator(".submission").evaluateAll(rows => rows.map(row => ({
            count: row.querySelector("div span").textContent,
            fraction: parseFloat(row.querySelector(".track span").style.width) / 100,
            time: row.querySelector(".track + span").textContent,
            missed: row.querySelector(".missed")?.textContent,
          })));
          assert.equal(bars.length, 3);
          for (const [i, app] of ["gpui", "adaptive", "timeout"].entries()) {
            const r = report.runs[`${theme}/${app}/${rate}`].rest[phase];
            const timing = analysis[order].trials[`${theme}/${app}/${rate}`];
            const missed = timing.missing.filter(m => m.absent.includes("view"));
            assert.equal(Boolean(bars[i].missed), missed.length > 0);
            for (const m of missed) {
              assert(bars[i].missed.includes(`step ${m.step} (${m.next_ms.toFixed(3)} ms`));
            }
            assert.equal(bars[i].count, r.submitted + " submissions");
            assert(Math.abs(bars[i].fraction * limit - r.submitted) < 0.001);
            assert.equal(bars[i].time, r.first_ms === null ? "No positive Metal timestamp" :
              "First presentation at " + r.first_ms.toFixed(1) + " ms");
          }
          assert(await study.evaluate(el => el.scrollWidth <= el.clientWidth + 1));
        }
      }
    }
  }
}

async function checkPulses(page) {
  await page.goto(new URL("/showcase/studies/#wheel-pulses", origin).href);
  const study = page.locator("#wheel-pulses");
  const figure = study.locator("figure:visible");
  const response = await page.request.get(await figure.getByText("All timings").evaluate(a => a.href));
  const report = await response.json();
  assert.equal(report.independent_processes, 12);
  for (const theme of ["dark", "light"]) {
    await page.locator(`input[name=appearance][value=${theme}]`).check();
    for (const rate of [60, 120]) {
      await study.locator(`input[name=pulse-rate][value="${rate}"]`).check();
      for (const gap of [null, 0, 25, 50, 100]) {
        await study.locator(`input[name=pulse-gap][value="${gap ?? "none"}"]`).check();
        assert.equal(await figure.count(), 1);
        const samples = await figure.locator(".pulse-sample").evaluateAll(items => items.map(el => ({
          labels: [...el.querySelectorAll(".pulse-values span")].map(node => node.textContent),
          bar: el.querySelector(".pulse-axis span")?.style.width ?? null,
          tick: el.querySelector(".pulse-axis i")?.style.left ?? null,
        })));
        const limit = Number((await figure.locator(".pulse-key").innerText()).match(/0–(\d+) ms/)[1]);
        const traces = [["swiftui", "stream"], ["gpui", "stream"], ["gpui", "metal"],
          ["updates-direct", "stream"], ["updates-direct", "metal"]];
        const runs = traces.flatMap(([app, stage]) => report.runs[`${theme}/${app}/${rate}`].pulses
          .filter(p => p.minimum_gap_ms === gap).map(p => [p[stage].first_ms, p.gap_ms]));
        assert.equal(samples.length, gap === null ? 5 : 10);
        assert.equal(samples.length, runs.length);
        for (const [i, [delay, input]] of runs.entries()) {
          const labels = [delay === null ? "Missing" : delay.toFixed(1) + " ms"];
          if (input !== null) labels.push("Input " + input.toFixed(1) + " ms");
          assert.deepEqual(samples[i].labels, labels);
          for (const [position, ms] of [[samples[i].bar, delay], [samples[i].tick, input]]) {
            if (ms === null) assert.equal(position, null);
            else assert(ms <= limit && Math.abs(parseFloat(position) * limit / 100 - ms) < 0.001);
          }
        }
        assert(await study.evaluate(el => el.scrollWidth <= el.clientWidth + 1));
      }
    }
  }
}


async function checkRestart(page) {
  await page.goto(new URL("/showcase/studies/#scroll-restart", origin).href);
  const study = page.locator("#scroll-restart");
  const figure = study.locator("figure:visible");
  const report = await (await page.request.get(await figure.getByText("All schedules").evaluate(a => a.href))).json();
  assert.equal(report.independent_processes, 28);
  assert.equal(report.reversed, true);
  for (const theme of ["dark", "light"]) {
    await page.locator(`input[name=appearance][value=${theme}]`).check();
    for (const rate of [60, 120]) {
      await study.locator(`input[name=restart-rate][value="${rate}"]`).check();
      for (const app of ["gpui", "updates-direct", "updates"]) {
        await study.locator(`input[name=restart-policy][value="${app}"]`).check();
        assert.equal(await figure.count(), 1);
        const rows = await figure.locator(".restart-row").evaluateAll(items => items.map(item => ({
          steps: [...item.querySelectorAll(".observed")].map(n => Number(n.textContent)),
          delay: item.querySelector(".restart-label span:last-child").textContent,
        })));
        const swift = report.runs[`${theme}/swiftui/${rate}`];
        const rust = report.runs[`${theme}/${app}/${rate}`];
        const expected = [[swift, "stream"], [rust, "stream"], [rust, "metal"]].map(([run, stage]) => {
          const ms = run.restart[stage].first_change_ms;
          return {
            steps: [1,2,3,4,5,6,7,8].filter(n => !run[stage + "_missing"].includes(384 + n)),
            delay: ms === null ? "No change" : ms.toFixed(1) + " ms",
          };
        });
        assert.deepEqual(rows, expected);
        const caption = await figure.locator("figcaption").innerText();
        assert(caption.includes(`${rust.final.still} pt`));
        assert.equal(caption.includes("froze"), rust.before_restart.stream !== 384);
        assert(await study.evaluate(el => el.scrollWidth <= el.clientWidth + 1));
      }
    }
  }
}

async function checkPacing(page) {
  await page.goto(new URL("/showcase/studies/#button-pacing", origin).href);
  const study = page.locator("#button-pacing");
  const figure = study.locator("figure:visible");
  await figure.waitFor();
  const isolated = await (await page.request.get(await figure.getByText("Fresh windows").evaluate(a => a.href))).json();
  assert.equal(isolated.independent_processes, 28);
  for (const order of ["first", "reverse"]) {
    await study.locator(`input[name=pacing-order][value="${order}"]`).check();
    const link = figure.locator("a").nth(order === "first" ? 0 : 1);
    const report = await (await page.request.get(new URL(await link.getAttribute("href"), origin).href)).json();
    assert.equal(report.reversed, order === "reverse");
    for (const rate of [60, 120]) {
      await study.locator(`input[name=pacing-rate][value="${rate}"]`).check();
      for (const theme of ["light", "dark"]) {
        await page.locator(`input[name=appearance][value=${theme}]`).check();
        const stops = ["swiftui", "gpui", "layer", "deferred", "updates"].map(app =>
          report.runs[`${theme}/${app}/${rate}`].final.still + " pt");
        assert.deepEqual(await figure.locator("tbody td:last-child").allTextContents(), stops);
        assert((await figure.locator("figcaption").innerText()).includes(report.runs[`${theme}/gpui/${rate}`].delivered_hz.toFixed(1)));
        const direct = isolated.runs[`${theme}/deferred-direct/${rate}`].final.still;
        const layer = isolated.runs[`${theme}/deferred/${rate}`].final.still;
        assert((await figure.innerText()).includes(`${direct} pt without a layer request and ${layer} pt with one`));
        assert.equal(await figure.locator("img").count(), 5);
        await figure.scrollIntoViewIfNeeded();
        await page.waitForFunction(() => {
          const photos = [...document.querySelectorAll("#button-pacing img")].filter(img => img.offsetWidth);
          return photos.length === 5 && photos.every(img => img.naturalWidth === 224 && img.naturalHeight === 80);
        });
        assert(await study.evaluate(el => el.scrollWidth <= el.clientWidth + 1));
      }
    }
  }
  await study.locator("input[name=pacing-rate]:checked").focus();
  await page.keyboard.press("ArrowLeft");
  assert(await study.locator('input[name=pacing-rate][value="60"]').isChecked());
}

async function checkMaterials(page) {
  await page.goto(origin);
  const strength = page.locator("#strength");
  const amount = page.locator("#strength-value");
  const split = page.locator("#split");
  const atlases = new Set();
  for (const appearance of ["light", "dark"]) {
    const frames = new Set();
    await page.locator(`input[name=appearance][value=${appearance}]`).check();
    await strength.focus();
    await page.keyboard.press("Home");
    for (let level = 0; level <= 100; level += 5) {
      if (level) await page.keyboard.press("ArrowRight");
      assert.equal(await amount.inputValue(), String(level));
      frames.add(await page.locator(".filmstrip").evaluate(el => getComputedStyle(el).backgroundPosition));
      const preset = level % 50 === 0;
      assert.equal(await split.isVisible(), preset);
      const image = page.locator(`.pair:visible img.capture-${appearance}`);
      assert.equal(await image.count(), preset ? 1 : 0);
      if (preset) await image.evaluate(img => img.decode());
    }
    assert.equal(frames.size, 21);
    const atlas = await page.locator(".filmstrip").evaluate(el => getComputedStyle(el).backgroundImage);
    assert(atlas.startsWith("url("));
    atlases.add(atlas);
    assert(await page.locator(`.linux-specimens img.capture-${appearance}`).isVisible());
  }
  assert.equal(atlases.size, 2);
  await split.focus();
  await page.keyboard.press("Home");
  await page.keyboard.press("ArrowRight");
  assert.equal(await split.getAttribute("aria-valuetext"), "1% Glassloom");
  await amount.fill("35");
  assert.equal(await strength.inputValue(), "35");
  for (const draft of ["37", "101", ""]) {
    await amount.fill(draft);
    await amount.press("Tab");
    assert(await page.locator("#strength-error").isVisible());
    assert.equal(await strength.inputValue(), "35");
    assert.equal(await amount.inputValue(), draft);
  }
  await page.reload();
  assert.equal(await strength.inputValue(), "35");
  await page.locator('input[name=material][value="50"]').check();
  assert.equal(await amount.inputValue(), "50");
  assert(await split.isVisible());
}

async function checkCaptures(page) {
  await page.goto(new URL("/showcase/studies/", origin).href);
  const queued = page.locator("#button-input [data-queued]");
  const reports = await queued.locator("a").evaluateAll(links => links.map(a => a.href));
  assert.equal(reports.length, 2);
  for (const [column, url] of reports.entries()) {
    const { reversed, summary } = await (await page.request.get(url)).json();
    assert.equal(reversed, column === 1);
    assert.equal(summary.queued.transactions, 0);
    assert.equal(summary.queued.correct_returns, summary.queued.trials);
    const cells = await queued.locator(`tbody td:nth-child(${column + 2})`).allTextContents();
    assert.deepEqual(cells, ["swiftui", "gpui", "layer", "queued"].map(key =>
      summary[key].display.median_ms.toFixed(1) + " ms"));
  }
  const restart = page.locator("#button-input [data-queued-restart]");
  const traces = await restart.locator("a").evaluateAll(links => links.map(a => a.href));
  assert.equal(traces.length, 2);
  for (const [index, url] of traces.entries()) {
    const { reversed, independent_processes, summary } = await (await page.request.get(url)).json();
    assert.equal(reversed, index === 1);
    assert.equal(independent_processes, 16);
    for (const rate of ["60", "120"]) {
      for (const run of Object.values(summary[rate])) {
        assert.equal(run.correct_before_restart, run.trials);
        assert.equal(run.correct_endpoints, run.trials);
      }
      const { queued } = summary[rate];
      assert.equal(queued.transactions, 0);
      for (const stream of [queued.stream, queued.display]) assert.deepEqual(stream.restart.first_step, [1, 1]);
      assert.deepEqual(queued.metal.restart.first_step, rate === "60" ? [3, 3] : [4, 4]);
    }
  }
  const studies = ["#window-focus", "#increase-contrast", "#glass-button", "#button-sizes", "#button-tones", "#button-focus", "#button-recovery", "#button-traversal", "#nested-sheets", "#sheet-recovery", "#glass-sheet", "#glass-menu", "#segmented-picker", "#toolbar-groups", "#toolbar-trio", "#toolbar-layouts", "#toolbar-contours", "#toolbar-rim", "#toolbar-refraction", "#toolbar-content", "#toolbar-field", "#toolbar-overlap"].map(id => page.locator(id));
  const edges = page.locator("#button-edges");
  const interruptions = page.locator("#sheet-interruptions");
  const childTurns = page.locator("#nested-interruptions");
  const nestedMotion = page.locator("#nested-motion");
  const sheetMotion = page.locator("#sheet-motion");
  const switchStudy = page.locator("#glass-switch");
  const turns = page.locator("#switch-motion");
  const phone = turns.locator("figure").last();
  await phone.locator("img").scrollIntoViewIfNeeded();
  await page.waitForFunction(img => img.complete && img.naturalWidth > 0, await phone.locator("img").elementHandle());
  await phone.locator("img").evaluate(img => img.decode());
  const [normalURL, reducedURL, touchURL] = await phone.locator("figcaption a").evaluateAll(links => links.map(a => a.href));
  assert.notEqual(normalURL, reducedURL);
  for (const url of [normalURL, reducedURL]) assert((await page.request.head(url)).ok());
  const touch = await (await page.request.get(touchURL)).json();
  for (const mode of ["standard", "reduced"]) {
    assert.equal(touch[mode]["switch-on"].held.rim_span_pt, 58);
    assert(touch[mode]["switch-off"].released.center_pt < 0);
  }
  const clearRim = page.locator("#clear-rim");
  const clearResults = await (await page.request.get(new URL("/source/clear-rim.txt", origin).href)).json();
  for (const mode of ["dark", "light"]) {
    await page.locator(`input[name=appearance][value=${mode}]`).check();
    for (const scene of ["shifted", "2b8a85", "steps"]) {
      await clearRim.locator(`input[value="${scene}"]`).check();
      const row = clearRim.locator("[data-rim-scene]:visible");
      assert.equal(await row.getAttribute("data-rim-scene"), scene);
      assert.equal(await row.locator("img").count(), 3);
      const score = clearResults[mode][scene];
      assert(score.held_out);
      assert((await row.innerText()).includes(score.after.rim.toFixed(2)));
      for (const whole of [true, false]) {
        await clearRim.locator('[name="rim-whole"]').setChecked(whole);
        const cropped = await row.locator("img").first().evaluate(img => img.clientWidth > img.parentElement.clientWidth);
        assert.equal(cropped, !whole);
      }
    }
  }
  const windows = page.locator("#windows-shader");
  for (const mode of ["dark", "light"]) {
    await page.locator(`input[name=appearance][value=${mode}]`).check();
    for (const style of ["regular", "frosted", "clear"]) {
      await windows.locator(`input[value=${style}]`).check();
      const visible = windows.locator("figure:visible [data-style]:visible");
      assert.equal(await visible.getAttribute("data-style"), style);
      const files = await visible.locator("img").evaluateAll(images => images.map(img => img.src));
      assert.equal(files.length, 2);
      assert(files[0].includes(`${style}-swiftui`) && files[1].includes(`${style}-hlsl`));
      const href = await windows.locator("figure:visible a").first().getAttribute("href");
      assert.equal(href, "/source/windows-warp.txt");
      const measured = (await (await page.request.get(new URL(href, origin).href)).json())[mode][style];
      assert.deepEqual(await visible.locator(".scores strong").allTextContents(),
        [measured.interior.toFixed(2), measured.rim.toFixed(2)]);
    }
  }
  const regions = page.locator("#linux-regions");
  const [raw, repeat] = await Promise.all(["direct-samples", "direct-repeat"].map(async file =>
    (await page.request.get(new URL(`/source/${file}.txt`, origin).href)).json()));
  assert.equal(await regions.locator("[data-region]:visible").getAttribute("data-region"), "1280");
  for (const scene of raw.timings) {
    const [width] = scene.size;
    await regions.locator(`input[value="${width}"]`).check();
    const visible = regions.locator("[data-region]:visible");
    assert.equal(await visible.count(), 1);
    assert.equal(await visible.getAttribute("data-region"), String(width));
    const actual = await visible.locator("svg rect:first-child").evaluateAll(nodes =>
      nodes.map(node => ["x", "y", "width", "height"].map(name => Number(node.getAttribute(name)))));
    assert.deepEqual(actual, scene.trials[0].boxes);
    const times = ["full_us", "bounded_us", "direct_us"].flatMap(key => [raw, repeat].map(report => {
      const draws = report.timings.find(t => t.size[0] === width).trials.map(t => t[key]).sort((a, b) => a-b);
      assert.equal(draws.length, 32);
      return ((draws[15]+draws[16])/2000).toFixed(2)+" ms";
    }));
    assert.deepEqual(await visible.locator("tbody td").allTextContents(), times);
  }
  const buffers = page.locator("#metal-buffering");
  const bufferReport = await (await page.request.get(new URL("/source/buffering-results.txt", origin).href)).json();
  assert.equal(bufferReport.runs.length, 48);
  for (const mode of ["shared", "independent", "opaque"]) {
    await buffers.locator(`input[value="${mode}"]`).check();
    const table = buffers.locator("table:visible");
    assert.equal(await table.count(), 1);
    const samples = bufferReport.runs.filter(r => r.width === 3840 && r.target_hz === 120 && r.mode === mode);
    assert.equal(samples.length, 4);
    assert.deepEqual(await table.locator("tbody td").allTextContents(),
      samples.flatMap(r => [String(r.drawables), r.latency_p95_ms.toFixed(1)+" ms", r.delivered_hz.toFixed(1)+" Hz"]));
  }
  const framesStudy = page.locator("#frame-times");
  const resultLink = await framesStudy.locator("a[href^='/source/']").getAttribute("href");
  const framesReport = await (await page.request.get(new URL(resultLink, origin).href)).json();
  assert.equal(framesReport.runs.length, 32);
  for (const width of [3840, 1920]) {
    await framesStudy.locator(`input[name=metal-width][value="${width}"]`).check();
    for (const hz of [60, 120]) {
      await framesStudy.locator(`input[name=metal-hz][value="${hz}"]`).check();
      const panel = framesStudy.locator("[data-size]:visible");
      assert.equal(await panel.count(), 1);
      assert.equal(await panel.getAttribute("data-size"), String(width));
      assert.equal(await panel.getAttribute("data-hz"), String(hz));
      const rows = panel.locator("tbody tr");
      const expected = framesReport.runs.filter(r => r.width === width && r.target_hz === hz);
      assert.equal(await rows.count(), 8);
      for (const r of expected) {
        const label = {opaque: "Opaque", independent: "Individual", shared: "Shared rows"}[r.mode];
        const row = rows.filter({hasText: `${r.controls} · ${label}`});
        assert.deepEqual(await row.locator("td").allTextContents(),
          [r.gpu_p95_ms.toFixed(2)+" ms", r.latency_p95_ms.toFixed(1)+" ms", r.delivered_hz.toFixed(1)+" Hz"]);
      }
    }
  }
  const slider = page.locator("#glass-slider");
  const sliderImages = slider.locator("img");
  assert.equal(await sliderImages.count(), 3);
  for (const [index, img] of (await sliderImages.all()).entries()) {
    await img.scrollIntoViewIfNeeded();
    await page.waitForFunction(el => el.complete && el.naturalWidth > 0, await img.elementHandle());
    await img.evaluate(el => el.decode());
    assert.equal(await img.evaluate(el => el.naturalWidth), index === 0 ? 808 : 720);
  }
  const sliderLinks = await slider.locator("a[href^='/source/']").evaluateAll(links => links.map(a => a.href));
  assert.equal(sliderLinks.length, 7);
  for (const url of sliderLinks) assert((await page.request.head(url)).ok(), url);
  for (const url of sliderLinks.slice(-2)) {
    const report = await (await page.request.get(url)).json();
    assert.equal(Object.keys(report.runs).length, 4);
    for (const run of Object.values(report.runs)) {
      for (const drag of Object.values(run.motion.drags)) {
        const widths = drag.width_pt;
        assert(Math.max(...widths.slice(0, 2)) > widths[4] && Math.min(...widths.slice(2, 4)) < widths[4]);
      }
      const values = Object.fromEntries(run.pointer.events.map(e => [e.event, e.value]));
      assert.deepEqual([values.escape, values["late-up"], values.release, values["idle-move"]], [35, 35, 60, 60]);
    }
  }
  const measurement = await (await page.request.get(sliderLinks[0])).json();
  assert.equal(Object.keys(measurement.width_error_pt).length, 5);
  assert((await slider.locator("figcaption").first().innerText()).includes(`at most ${Math.max(...Object.values(measurement.width_error_pt))} pt`));
  const interaction = page.locator("#press-and-drag");
  const video = interaction.locator("video");
  assert(await video.isVisible());
  assert(await video.evaluate(el => el.controls && !el.autoplay && el.paused));
  for (const asset of [await video.getAttribute("poster"), await video.locator("source").getAttribute("src"),
      await interaction.getByText("Watch with Reduce Motion").getAttribute("href")]) {
    const response = await page.request.head(new URL(asset, origin).href);
    assert(response.ok(), asset);
  }
  for (const appearance of ["light", "dark"]) {
    await page.locator(`input[name=appearance][value=${appearance}]`).check();
    const nestedScroll = page.locator("#nested-scroll-routing");
    for (const direction of ["vertical", "horizontal"]) {
      await nestedScroll.locator(`input[name=nested-page][value=${direction}]`).check();
      const nestedFigure = nestedScroll.locator("figure:visible");
      assert.equal(await nestedFigure.count(), 1);
      const nestedLinks = await nestedFigure.locator("a").evaluateAll(links => links.map(a => a.href));
      const nestedData = (await (await page.request.get(nestedLinks[0])).json())[direction][appearance].precise;
      const nestedLinux = await (await page.request.get(nestedLinks[1])).json();
      const optics = (await (await page.request.get(nestedLinks[2])).json()).nested[direction][appearance];
      for (const scale of [1, 2]) {
        assert.equal(nestedLinux["wayland-" + scale].compared, 54);
        assert.equal(nestedLinux["x11-" + scale].compared, 17);
      }
      for (const stage of ["inner-first", "inner-edge", "cross-mid-forward", "cross-mid-tie"]) {
        await nestedScroll.locator('input[value="' + stage + '"]').check();
        const error = nestedData.regular_lens_error_srgb[stage];
        assert.deepEqual(optics.metal[stage].after, error);
        const caption = await nestedFigure.locator("figcaption").innerText();
        assert(caption.includes(`from ${optics.metal[stage].before.rim.toFixed(1)} to ${error.rim.toFixed(1)} out of 255`));
        assert(caption.includes(`interior difference is ${error.interior.toFixed(1)}/255`));
        const panels = nestedFigure.locator(".windows > div");
        for (const [i, kind] of ["swiftui", "gpui"].entries()) {
          const panel = panels.nth(i);
          const image = panel.locator("img:visible");
          await image.scrollIntoViewIfNeeded();
          await page.waitForFunction(el => el.complete && el.naturalWidth === 1040, await image.elementHandle());
          const [outer, column, row] = nestedData[kind][stage];
          assert.equal(await panel.locator("small:visible").innerText(), `Page ${outer} pt · Column ${column} pt · Row ${row} pt`);
        }
      }
      const matched = nestedData.compared - nestedData.mismatches.length;
      assert((await nestedFigure.locator("figcaption").innerText()).includes(`matches ${matched} of ${nestedData.compared}`));
      await nestedScroll.locator('input[value="wheel-stop"]').check();
      const win = await (await page.request.get(nestedLinks[3])).json();
      assert.equal(win.page, direction);
      assert((await nestedFigure.locator("figcaption").innerText()).includes(`matched ${win.steps - win.different_positions.length} of ${win.steps}`));
      const panels = nestedFigure.locator(".windows:visible > div");
      for (const [i, data] of [win.swiftui_positions_pt, win.positions_pt].entries()) {
        const img = panels.nth(i).locator("img");
        await img.scrollIntoViewIfNeeded();
        await img.evaluate(el => el.decode());
        const [outer, column, row] = data["inner-edge"];
        assert.equal(await panels.nth(i).locator("small").innerText(), `Page ${outer} pt · Column ${column} pt · Row ${row} pt`);
      }
    }
    const wheel = page.locator("#wheel-through-glass");
    const wheelFigure = wheel.locator("figure:visible");
    const wheelLinks = await wheelFigure.locator("a").evaluateAll(nodes => nodes.map(a => a.href));
    const wheelAxes = (await (await page.request.get(wheelLinks[0])).json())[appearance];
    const wheelMotion = (await (await page.request.get(wheelLinks[1])).json())[appearance];
    const linuxWheel = await (await page.request.get(wheelLinks[2])).json();
    assert((await page.request.head(wheelLinks[4])).ok());
    assert.equal(wheelAxes.compared, 20);
    assert.equal(wheelMotion.forward.gpui.v.fast.missing, 0);
    assert.equal(linuxWheel["wayland-2"].h.perpendicular_pt, 0);
    for (const [state, caption] of [["h-across", "starting position"], ["h-mostly-along", "32 pt to the left"], ["v-mostly-along", "32 pt up"]]) {
      await wheel.locator('input[value="' + state + '"]').check();
      const pair = wheelFigure.locator("img:visible");
      assert.equal(await pair.count(), 2);
      for (const img of await pair.all()) {
        await img.scrollIntoViewIfNeeded();
        await page.waitForFunction(el => el.complete && el.naturalWidth === 1040, await img.elementHandle());
        const top = await img.evaluate(el => {
          const viewport = el.parentElement.getBoundingClientRect();
          return (viewport.top - el.getBoundingClientRect().top) * 520 / viewport.width;
        });
        const titleHeight = (await img.getAttribute("height")) === "770" ? 32 : 0;
        assert(Math.abs(top - titleHeight - (state.startsWith("v-") ? 192 : 16)) < 1);
      }
      assert((await wheelFigure.locator("figcaption").innerText()).includes(caption));
    }
    const shapes = page.locator("#shape-outlines");
    const shapeFigure = shapes.locator("figure:visible");
    const shapeLinks = await shapeFigure.locator(".study-links a").evaluateAll(nodes => nodes.map(a => a.href));
    const shapeMac = (await (await page.request.get(shapeLinks[0])).json())[appearance];
    const shapeLinux = await (await page.request.get(shapeLinks[1])).json();
    assert.equal(new URL(shapeLinks[2]).hash, "#draw-shapes");
    assert.deepEqual(shapeLinux["wayland-2"].hits, shapeMac.hits);
    for (const state of ["tall", "curves", "shift", "clipped", "border", "wide"]) {
      await shapes.locator('input[value="' + state + '"]').check();
      const shots = shapeFigure.locator("img:visible");
      assert.equal(await shots.count(), 4);
      for (const img of await shots.all()) {
        await img.scrollIntoViewIfNeeded();
        await page.waitForFunction(el => el.complete && el.naturalWidth > 0, await img.elementHandle());
        const position = await img.evaluate(el => {
          const frame = el.parentElement.getBoundingClientRect();
          return (frame.top - el.getBoundingClientRect().top) * 520 / frame.width - (el.parentElement.classList.contains("metal") ? 32 : 0);
        });
        assert(Math.abs(position - (state === "wide" ? 228 : 8)) < 1);
      }
      const caption = await shapeFigure.locator("figcaption").innerText();
      if (state === "shift") {
        const positions = shapes.locator('input[name="shape-offset"]');
        assert.equal(await positions.count(), 5);
        for (const i of [0, 1, 2, 3, 4, 0]) {
          await positions.nth(i).check();
          assert.equal(await shots.count(), 4);
          for (const img of await shots.all()) {
            assert.equal(await img.getAttribute("data-frame"), "shift-" + i);
            await img.scrollIntoViewIfNeeded();
            await img.evaluate(el => el.decode());
          }
        }
        for (const mode of ["continuous", "circular"]) {
          assert(caption.includes(shapeMac.shifts[mode].changes.rim.toFixed(2)));
        }
      } else if (state === "clipped") {
        assert(caption.includes("32 of 32 fast moves"));
        const url = await shapeFigure.getByText("Recorded frame checks").evaluate(link => link.href);
        const { gpui } = (await (await page.request.get(url)).json())[appearance];
        assert.equal(gpui.sweeps.fast.observed.length, 8);
        assert.equal(gpui.lens_phase_checks, gpui.frames * 9);
        const buffers = await shapeFigure.getByText("Compare buffer counts").evaluate(link => link.href);
        const trials = (await (await page.request.get(buffers)).json())[appearance];
        assert.equal(trials.reverse["3"].sweeps.fast.missing, appearance === "light" ? 1 : 0);
      } else if (state === "curves") {
        for (const value of Object.values(shapeMac.curves.glass_rim_mean)) {
          assert(caption.includes(value.toFixed(2)));
        }
      } else {
        const fraction = state === "border" ? shapeLinux["x11-1"].states.border.ellipse.grid_max : shapeMac.states[state].default.overlap;
        assert(caption.includes((fraction * 100).toFixed(2) + "%"));
      }
      assert(caption.includes(shapeMac.score.hits + " clicks"));
    }
    const sidebar = page.locator("#sidebar-selection");
    const sidebarFigure = sidebar.locator("figure:visible");
    const sidebarLinks = await sidebarFigure.locator("a").evaluateAll(nodes => nodes.map(a => a.href));
    const sidebarData = (await (await page.request.get(sidebarLinks[0])).json())[appearance];
    const sidebarLinux = await (await page.request.get(sidebarLinks[1])).json();
    assert.equal(sidebarLinux["wayland-2"].score.matched_states, sidebarData.score.matched_states);
    assert.equal(sidebarLinux["x11-1"].access.actions, 2);
    assert((await page.request.head(sidebarLinks[2])).ok());
    if (appearance === "light") {
      const report = await (await page.request.get(sidebarLinks[4])).json();
      assert.deepEqual(report.headings, ["Favorites", "Library"]);
      assert.equal(report.score.matched_states, sidebarData.score.matched_states);
    }
    for (const state of ["folded", "reopened", "inserted", "parent"]) {
      await sidebar.locator('input[value="' + state + '"]').check();
      const shots = sidebarFigure.locator("img:visible");
      assert.equal(await shots.count(), appearance === "light" ? 5 : 4);
      assert.equal(await sidebarFigure.locator("img." + state + ":visible").count(), appearance === "light" ? 5 : 4);
      for (const img of await shots.all()) {
        await img.scrollIntoViewIfNeeded();
        await page.waitForFunction(el => el.complete && el.naturalWidth > 0, await img.elementHandle());
        assert(await img.evaluate(el => Math.abs(el.clientWidth / el.parentElement.clientWidth - 520 / 248) < .02));
      }
      const description = await sidebarFigure.locator("figcaption").innerText();
      assert(description.includes(sidebarData.score.matched_states + " stops"));
      assert(description.includes({folded: "no visible highlight", reopened: "highlighted again", inserted: "103", parent: "Design is selected"}[state]));
    }
    const scrollCase = sidebar.locator(".scroll-test");
    const lastRow = scrollCase.locator("img:visible");
    assert.equal(await lastRow.count(), 3);
    for (const img of await lastRow.all()) {
      await img.scrollIntoViewIfNeeded();
      await img.evaluate(el => el.decode());
    }
    for (const link of await scrollCase.locator("a").all()) {
      const url = new URL(await link.getAttribute("href"), origin);
      const report = await (await page.request.get(url.href)).json();
      assert.equal(report.max_offset_error, 0);
      assert.equal(report.viewport_height - report.states.projects.windows.highlight_bottom, 10);
    }
    const collections = page.locator("#collection-layout");
    const visible = collections.locator("figure:visible");
    const collectionLinks = await visible.locator("a").evaluateAll(nodes => nodes.map(a => a.href));
    const collectionReport = (await (await page.request.get(collectionLinks[0])).json())[appearance];
    const grids = await (await page.request.get(collectionLinks[1])).json();
    assert.equal(grids["wayland-2"].score.max_visible, collectionReport.score.max_visible);
    assert((await page.request.head(collectionLinks[2])).ok());
    for (const state of ["center", "end", "initial"]) {
      await collections.locator('input[value="' + state + '"]').check();
      assert.equal(await visible.locator("img:visible").count(), 4);
      assert.equal(await visible.locator("img." + state + ":visible").count(), 4);
      for (const img of await visible.locator("img:visible").all()) await img.evaluate(el => el.decode());
      const caption = await visible.locator("figcaption").innerText();
      assert(caption.includes(collectionReport.score.max_visible + " distinct cells"));
      assert(caption.includes(collectionReport.wheel.grid_displacement_pt + " pt"));
      assert(caption.includes({center: "item 61", end: "1,243", initial: "sixth item"}[state]));
    }
    const fields = page.locator("#single-line-fields");
    const fieldsFigure = fields.locator("figure:visible");
    const fieldLinks = await fieldsFigure.locator(".study-links a").evaluateAll(links => links.map(a => a.href));
    const fieldMac = (await (await page.request.get(fieldLinks[0])).json())[appearance].score;
    const fieldLinux = await (await page.request.get(fieldLinks[1])).json();
    assert.equal(new URL(fieldLinks[2]).hash, "#edit-single-line-fields");
    for (const state of ["pair", "paste", "three", "select", "previous", "extend-word", "select-word"]) {
      await fields.locator('input[value="' + state + '"]').check();
      const images = fieldsFigure.locator("img:visible");
      assert.equal(await images.count(), 4);
      for (const img of await images.all()) {
        await img.scrollIntoViewIfNeeded();
        await img.evaluate(el => el.decode());
        assert.equal(await img.getAttribute("data-step"), state);
        assert(await img.evaluate(el => el.naturalWidth === Number(el.getAttribute("width"))
          && el.naturalHeight === Number(el.getAttribute("height"))));
      }
      const caption = await fieldsFigure.locator("figcaption").innerText();
      assert(caption.includes(fieldMac.states + " steps"));
      assert.equal(await fieldsFigure.locator('figcaption > span[data-step="' + state + '"]:visible').count(), 1);
      if (state === "previous") {
        for (const {accessibility} of Object.values(fieldLinux)) {
          assert.equal(accessibility.matched_roles_labels_and_focus, fieldMac.states);
          assert.deepEqual(accessibility.text_interface_states, {name: fieldMac.states, password: 0});
          assert.equal(accessibility.matched_plain_text_and_selection, fieldMac.states + 2);
        }
        assert(caption.includes("AT-SPI client"));
      }
      if (state.endsWith("-word")) {
        assert(caption.includes("space"));
        for (const img of await images.all()) {
          assert(await img.evaluate(el => {
            const crop = el.parentElement.getBoundingClientRect();
            const box = el.getBoundingClientRect();
            return box.width > 2.9 * crop.width && box.left < crop.left && box.top < crop.top;
          }));
        }
      }
      if (state === "three") {
        assert(caption.includes(fieldMac.max_mask_edge_error_pt + " pt on Mac"));
        assert(caption.includes(Math.max(...Object.values(fieldLinux).map(r => r.score.max_mask_edge_error_pt)) + " pt on Linux"));
      }
    }
    const history = page.locator("#editing-history");
    const historyFigure = history.locator("figure:visible");
    const historyLinks = await historyFigure.locator(".study-links a").evaluateAll(nodes => nodes.map(a => a.href));
    const historyMac = (await (await page.request.get(historyLinks[0])).json())[appearance].score;
    const historyLinux = await (await page.request.get(historyLinks[1])).json();
    assert.equal(historyMac.max_selection_edge_error_pt, 0);
    for (const step of ["drag-left", "second", "append", "undo-edit", "stale-redo", "undo-delete"]) {
      await history.locator('input[value="' + step + '"]').check();
      const images = historyFigure.locator("img:visible");
      assert.equal(await images.count(), 4);
      for (const img of await images.all()) {
        await img.scrollIntoViewIfNeeded();
        await img.evaluate(node => node.decode());
        assert.equal(await img.getAttribute("data-step"), step);
      }
      const caption = await historyFigure.locator("figcaption").innerText();
      assert(caption.includes(historyMac.states + " steps"));
      assert.equal(await historyFigure.locator('figcaption [data-step="' + step + '"]:visible').count(), 1);
      if (step === "undo-edit") {
        assert(caption.includes(Math.max(...Object.values(historyLinux).map(r => r.score.max_selection_edge_error_pt)) + " pt"));
      }
    }
    {
      const widths = page.locator("#field-typography");
      const widthFigure = widths.locator("figure:visible");
      const widthLinks = await widthFigure.locator(".study-links a").evaluateAll(nodes => nodes.map(a => a.href));
      const [widthMac, originalWidths, currentWidths] = await Promise.all(widthLinks.map(async url => (await page.request.get(url)).json()));
      const original = originalWidths["wayland-2"].score;
      const current = currentWidths["wayland-2"].score;
      assert.equal(widthMac[appearance].score.max_selection_edge_error_pt, 0);
      assert(current.mean_absolute_delta_pt < original.mean_absolute_delta_pt);
      for (const key of ["email", "numbers", "narrow", "wide", "pairing"]) {
        await widths.locator('input[value="' + key + '"]').check();
        const rows = widthFigure.locator("[data-sample]:visible");
        assert.equal(await rows.count(), 4);
        for (const row of await rows.all()) {
          assert.equal(await row.getAttribute("data-sample"), key);
          const img = row.locator("img");
          await img.scrollIntoViewIfNeeded();
          await page.waitForFunction(node => node.complete && node.naturalWidth > 0, await img.elementHandle());
          await img.evaluate(node => node.decode());
        }
        for (const [index, score] of [[2, original], [3, current]]) {
          const delta = score.right_edge_delta_pt[key];
          assert((await rows.nth(index).innerText()).includes(Math.abs(delta) + " pt " + (delta > 0 ? "longer" : "shorter")));
        }
      }
    }
    const searchStudy = page.locator("#search-completion");
    const searchFigure = searchStudy.locator("figure:visible");
    const searchLinks = await searchFigure.locator(".study-links a").evaluateAll(links => links.map(a => a.href));
    const searchMac = (await (await page.request.get(searchLinks[0])).json())[appearance].score;
    const searchWindows = await (await page.request.get(searchLinks[2])).json();
    assert.equal(searchWindows.access.states, 9);
    assert.equal(new URL(searchLinks[3]).hash, "#search-a-collection");
    for (const state of ["prefix", "second", "complete", "filtered", "miss"]) {
      await searchStudy.locator('input[value="' + state + '"]').check();
      const pictures = searchFigure.locator("img:visible");
      assert.equal(await pictures.count(), 5);
      for (const img of await pictures.all()) {
        await img.scrollIntoViewIfNeeded();
        await img.evaluate(el => el.decode());
        assert.equal(await img.getAttribute("class"), state);
      }
      const caption = await searchFigure.locator("figcaption").innerText();
      assert(caption.includes(searchMac.query_scope_results_and_focus + " steps"));
      assert.equal(await searchFigure.locator("figcaption > span." + state + ":visible").count(), 1);
      if (state === "filtered") assert(caption.includes(searchMac.different_scope_highlights.length + " SwiftUI frames"));
      if (state === "complete") assert(caption.includes("twice"));
    }
    const navigation = page.locator("#navigation-path");
    const navFigure = navigation.locator("figure:visible");
    const navLinks = await navFigure.locator(".study-links a").evaluateAll(links => links.map(a => a.href));
    const navMac = (await (await page.request.get(navLinks[0])).json())[appearance].score;
    const navLinux = await (await page.request.get(navLinks[1])).json();
    const navWindows = await (await page.request.get(navLinks[2])).json();
    const navFocus = await (await page.request.get(navLinks[3])).json();
    assert.equal(navFocus.matched_states, 13);
    assert.equal(new URL(navLinks[4]).hash, "#navigate-between-views");
    for (const state of ["album", "restore", "collapsed", "library", "keyboard", "favorites"]) {
      await navigation.locator('input[value="' + state + '"]').check();
      const pictures = navFigure.locator("img:visible");
      assert.equal(await pictures.count(), state === "keyboard" ? 3 : 5);
      for (const img of await pictures.all()) {
        await img.scrollIntoViewIfNeeded();
        await page.waitForFunction(el => el.complete && el.naturalWidth > 0, await img.elementHandle());
        await img.evaluate(el => el.decode());
        assert.equal(await img.getAttribute("class"), state);
      }
      const caption = await navFigure.locator("figcaption").innerText();
      if (state === "keyboard") {
        assert(caption.includes(navFocus.matched_states + " steps"));
        assert(caption.includes(navFocus.shared_rings.length + " visible rings"));
      } else {
        assert(caption.includes(navMac.matched_events + " changes"));
        assert(caption.includes(navMac.states + " settled views"));
      }
      assert.equal(await navFigure.locator("figcaption > span." + state + ":visible").count(), 1);
      if (state === "keyboard") {
        assert(caption.includes("moves the ring to View photo"));
        assert((await pictures.last().getAttribute("alt")).includes("before the fix"));
      }
      if (state === "collapsed") {
        for (const score of [navMac, ...Object.values(navLinux).map(row => row.score)]) {
          assert.equal(score.shift_pt, navWindows.score.shift_pt);
        }
        assert(caption.includes(navWindows.score.shift_pt + " pt to the left in every capture"));
      }
    }
    const forms = page.locator("#settings-form");
    const dragStudy = forms.locator(".drag");
    const dragShots = dragStudy.locator("img:visible");
    assert.equal(await dragShots.count(), 3);
    for (const shot of await dragShots.all()) {
      await shot.scrollIntoViewIfNeeded();
      await shot.evaluate(el => el.decode());
    }
    const dragWidths = await (await page.request.get(new URL(await dragStudy.locator("a").getAttribute("href"), origin).href)).json();
    assert(dragWidths.left.windows.held_rim_pt > dragWidths.left.windows.released_face_pt);
    assert((await dragStudy.innerText()).includes(dragWidths.left.swiftui.held_rim_pt + " pt in SwiftUI"));
    const form = forms.locator("figure:visible");
    const formLinks = await form.locator("a").evaluateAll(links => links.map(a => a.href));
    const formData = (await (await page.request.get(formLinks[0])).json())[appearance];
    const formLinux = await (await page.request.get(formLinks[1])).json();
    assert.equal(new URL(formLinks[2]).hash, "#build-a-settings-form");
    if (appearance === "light") {
      const report = await (await page.request.get(formLinks[3])).json();
      assert.equal(report.score.max_edge_error_pt, 0);
      assert.equal(report.callbacks.length, 21);
      assert(Math.abs(report.travel_pt.drag - 18) <= 0.5);
    }
    for (const state of ["wide", "compact", "mirrored", "silent", "settings"]) {
      await forms.locator('input[value="' + state + '"]').check();
      const pictures = form.locator("img:visible");
      assert.equal(await pictures.count(), appearance === "light" ? 5 : 4);
      for (const img of await pictures.all()) {
        await img.scrollIntoViewIfNeeded();
        await img.evaluate(el => el.decode());
        assert.equal(await img.getAttribute("class"), state);
      }
      const text = await form.locator("figcaption").innerText();
      assert(text.includes(formData.score.matched_events + " events"));
      if (["settings", "silent"].includes(state)) {
        assert(text.includes(formLinux["x11-1"].score.switch_offset_pt + " pt"));
      } else {
        assert(text.includes(formData.swiftui.states[state].tiles.first[state === "mirrored" ? 2 : 0] + " pt"));
      }
    }
    {
      const paths = page.locator("#vector-paths");
      const frame = paths.locator("figure:visible");
      for (const shape of ["15", "65", "95"]) {
        await paths.locator('input[value="' + shape + '"]').check();
        const example = paths.locator(".backdrop img:visible");
        assert.equal(await example.getAttribute("data-path"), shape);
        await example.scrollIntoViewIfNeeded();
        await example.evaluate(el => el.decode());
      }
      const links = await frame.locator(".study-links a").evaluateAll(nodes => nodes.map(a => a.href));
      const scores = (await (await page.request.get(links[0])).json())[appearance];
      const linux = await (await page.request.get(links[1])).json();
      assert.equal(new URL(links[2]).hash, "#draw-a-path-in-a-canvas");
      for (const step of ["standard", "offset", "reversed"]) {
        await paths.locator('input[value="' + step + '"]').check();
        const images = frame.locator("img:visible");
        assert.equal(await images.count(), 4);
        for (const img of await images.all()) {
          assert.equal(await img.getAttribute("data-path"), step);
          await img.scrollIntoViewIfNeeded();
          await img.evaluate(el => el.decode());
        }
        const text = await frame.locator("figcaption").innerText();
        assert(text.includes(scores.score.probes + " pointer checks"));
        assert(text.includes((linux["x11-1"].score.stroke_grid_limit * 100).toFixed(2) + "%"));
        assert.equal(await frame.locator("figcaption [data-path]:visible").getAttribute("data-path"), step);
      }
    }
    {
      const study = page.locator("#library-settings");
      const figure = study.locator("figure:visible");
      const links = await figure.locator(".study-links a").evaluateAll(nodes => nodes.map(a => a.href));
      const reports = (await (await page.request.get(links[0])).json())[appearance];
      assert(reports.gpui.window_size_pt.every((v, i) => Math.abs(v - reports.swiftui.window_size_pt[i]) <= 1));
      assert.equal((await (await page.request.get(links[1])).json())["wayland-2"].states, 13);
      assert.equal(new URL(links[2]).hash, "#share-a-settings-window");
      if (appearance === "light") {
        const report = await (await page.request.get(links[3])).json();
        assert.equal(report.screenshots_with_confirmed_text, 13);
        assert.deepEqual(report.strength_percent, [50, 75, 100]);
      }
      for (const step of ["tracking", "refocused", "second"]) {
        await study.locator('input[value="' + step + '"]').check();
        const images = figure.locator("img:visible");
        assert.equal(await images.count(), appearance === "light" ? 5 : 4);
        for (const img of await images.all()) {
          assert.equal(await img.getAttribute("data-settings"), step);
          await img.scrollIntoViewIfNeeded();
          await img.evaluate(el => el.decode());
        }
        assert.equal(await figure.locator("figcaption [data-settings]:visible").getAttribute("data-settings"), step);
      }
    }
    {
      const study = page.locator("#settings-access");
      const url = await study.locator(".study-links a").first().getAttribute("href");
      const report = await (await page.request.get(new URL(url, origin).href)).json();
      assert.deepEqual(report.slider_percent, [50, 75, 80, 100]);
      for (const state of ["slider-right", "second-return", "first-return"]) {
        await study.locator('input[value="' + state + '"]').check();
        const images = study.locator("img:visible");
        assert.equal(await images.count(), 2);
        for (const img of await images.all()) {
          assert.equal(await img.getAttribute("data-settings-access"), state);
          await img.scrollIntoViewIfNeeded();
          await img.evaluate(el => el.decode());
        }
        assert.equal(await study.locator("figcaption p:visible").getAttribute("data-settings-access"), state);
      }
    }
    {
      const study = page.locator("#field-ranges");
      const report = await (await page.request.get(new URL("/source/windows-field-ranges.txt", origin).href)).json();
      const undo = report.plain["unicode-undo"];
      assert.equal(undo.selected, "🌊e\u0301");
      assert((await study.locator("figcaption").innerText()).includes(`offset ${undo.start_utf16} with length ${undo.length_utf16}`));
      const captures = study.locator("img");
      assert.equal(await captures.count(), 2);
      for (const frame of await captures.all()) {
        await frame.scrollIntoViewIfNeeded();
        await frame.evaluate(img => img.decode());
      }
    }
    {
      const study = page.locator("#library-accessibility");
      const report = await (await page.request.get(new URL("/source/library-accessibility-windows.txt", origin).href)).json();
      for (const state of ["list-focus", "reviewed", "removed"]) {
        await study.locator('input[value="' + state + '"]').check();
        const images = study.locator("img:visible");
        assert.equal(await images.count(), 2);
        for (const img of await images.all()) {
          assert.equal(await img.getAttribute("data-access"), state);
          await img.scrollIntoViewIfNeeded();
          await img.evaluate(el => el.decode());
        }
        assert((await study.locator("figcaption").innerText()).includes(report.assistive_actions[state].focus[1]));
      }
    }
    {
      const actions = page.locator("#library-actions");
      const figure = actions.locator("figure:visible");
      const links = await figure.locator(".study-links a").evaluateAll(nodes => nodes.map(a => a.href));
      const report = (await (await page.request.get(links[0])).json())[appearance];
      const linux = await (await page.request.get(links[1])).json();
      assert.equal(new URL(links[2]).hash, "#act-on-a-library-row");
      assert.equal(report.swiftui.shift_f10_opens, false);
      assert.equal(linux["wayland-2"].states, 16);
      assert.equal(linux["wayland-2"].focus_in_confirmation, "dialog");
      for (const state of ["menu", "other-alert", "confirmation"]) {
        await actions.locator('input[value="' + state + '"]').check();
        const images = figure.locator("img:visible");
        assert.equal(await images.count(), appearance === "light" ? 5 : 4);
        for (const img of await images.all()) {
          assert.equal(await img.locator("..").getAttribute("data-action"), state);
          await img.scrollIntoViewIfNeeded();
          await img.evaluate(el => el.decode());
        }
        assert.equal(await figure.locator("figcaption [data-action]:visible").getAttribute("data-action"), state);
      }
    }
    {
      const study = page.locator("#toolbar-capsule");
      for (const state of ["rest", "pressed"]) {
        await study.locator(`input[value="${state}"]`).check();
        const panel = study.locator("figure:visible [data-contour]:visible");
        assert.equal(await panel.getAttribute("data-contour"), state);
        const image = panel.locator("img");
        await image.scrollIntoViewIfNeeded();
        await image.evaluate(el => el.decode());
      }
    }
    {
      const study = page.locator("#toolbar-press-motion");
      const figure = study.locator("figure:visible");
      const clip = figure.locator("video");
      assert.equal(await clip.getAttribute("preload"), "none");
      for (const asset of await clip.evaluate(v => [v.poster, v.querySelector("source").src])) {
        assert((await page.request.head(asset)).ok());
      }
      for (const phase of ["press", "reverse", "outside", "release", "hover"]) {
        await study.locator('input[value="' + phase + '"]').check();
        assert.equal(await figure.locator('[data-phase="' + phase + '"]:visible').count(), 4);
      }
      for (const image of await figure.locator("img").all()) {
        await image.scrollIntoViewIfNeeded();
        await image.evaluate(el => el.decode());
      }
    }
    {
      const study = page.locator("#toolbar-drag");
      const figure = study.locator("figure:visible");
      for (const state of ["rest", "pressed", "cancelled", "committed"]) {
        await study.locator('input[value="' + state + '"]').check();
        const images = figure.locator("img:visible");
        assert.equal(await images.count(), appearance === "light" ? 3 : 2);
        for (const img of await images.all()) {
          await img.scrollIntoViewIfNeeded();
          await img.evaluate(el => el.decode());
        }
        const expected = state === "committed" ? "Lagoon" : "Lake";
        assert((await figure.locator("small:visible").allTextContents()).every(line => line.includes(expected + " selected")));
      }
    }
    {
      const library = page.locator("#library-windows");
      const figure = library.locator("figure:visible");
      const links = await figure.locator(".study-links a").evaluateAll(nodes => nodes.map(a => a.href));
      const mac = (await (await page.request.get(links[0])).json())[appearance];
      const linux = await (await page.request.get(links[1])).json();
      assert.equal(new URL(links[2]).hash, "#open-a-searchable-library-window");
      for (const state of ["narrow", "second", "restored"]) {
        await library.locator('input[value="' + state + '"]').check();
        const images = figure.locator("img:visible");
        assert.equal(await images.count(), appearance === "light" ? 5 : 4);
        for (const img of await images.all()) {
          assert.equal(await img.locator("..").getAttribute("data-step"), state);
          await img.scrollIntoViewIfNeeded();
          await img.evaluate(el => el.decode());
        }
        assert.equal(await figure.locator("figcaption [data-step]:visible").getAttribute("data-step"), state);
        const caption = await figure.locator("figcaption").innerText();
        assert(caption.includes(mac.gpui.comparison.max_toolbar_center_difference_pt[0] + " pt on Mac"));
        assert(caption.includes(linux["x11-1"].comparison.max_toolbar_center_difference_pt[0] + " pt on Linux"));
      }
    }
    {
      const timing = page.locator("#first-clear-draw figure:visible");
      const evidence = await (await page.request.get(new URL("/source/clear-timing.txt", origin).href)).json();
      const scores = evidence[appearance];
      assert.equal(await timing.locator("tbody tr").count(), 4);
      assert((await timing.locator("figcaption").innerText()).includes(Math.round(scores.swiftui.first.events[0].stable_ms[1])));
      const cells = timing.locator("tbody tr").last().locator("td");
      const runs = scores["wayland-2"];
      assert((await cells.nth(0).innerText()).includes(Math.round(runs.repeat.general.events[0].stable_ms[1])));
      assert((await cells.nth(1).innerText()).includes(Math.round(runs.first.ordinary.events[0].stable_ms[1])));
    }
    {
      const chart = page.locator("#clear-capsules");
      const figure = chart.locator("figure:visible");
      const report = await (await page.request.get(new URL("/source/clear-capsules.txt", origin).href)).json();
      for (const [size, key] of [["small", "72x32"], ["medium", "104x48"], ["large", "140x64"]]) {
        await chart.locator('input[value="' + size + '"]').check();
        const selected = figure.locator("[data-clear-size]:visible");
        assert.equal(await selected.getAttribute("data-clear-size"), size);
        const images = selected.locator("img");
        assert.equal(await images.count(), 3);
        for (const image of await images.all()) {
          await image.scrollIntoViewIfNeeded();
          await page.waitForFunction(el => el.complete && el.naturalWidth === 1120, await image.elementHandle());
          await image.evaluate(el => el.decode());
        }
        const scores = report[appearance].chart.gpui;
        const caption = await selected.locator("p").innerText();
        assert(caption.includes(scores.before[key + "/horizontal"].rim.toFixed(1) + " to " + scores.after[key + "/horizontal"].rim.toFixed(1)));
        assert(caption.includes(size === "large" ? "face it rose" : "face it fell"));
      }
    }
    {
      const bitmaps = page.locator("#bitmap-images");
      const figure = bitmaps.locator("figure:visible");
      const links = await figure.locator(".study-links a").evaluateAll(nodes => nodes.map(a => a.href));
      const mac = (await (await page.request.get(links[0])).json())[appearance];
      const linux = (await (await page.request.get(links[1])).json())["wayland-2"];
      const rim = (await (await page.request.get(links[2])).json())[appearance];
      const sources = {};
      for (const treatment of ["crop", "overflow", "tint", "previous", "glass"]) {
        await bitmaps.locator('input[value="' + treatment + '"]').check();
        const crops = figure.locator(".bitmap-crop:visible");
        assert.equal(await crops.count(), 3);
        for (const crop of await crops.all()) {
          assert.equal(await crop.getAttribute("data-bitmap"), treatment);
          const image = crop.locator("img");
          await crop.scrollIntoViewIfNeeded();
          await page.waitForFunction(el => el.complete && el.naturalWidth === 1120, await image.elementHandle());
          assert(await crop.evaluate(el => el.firstElementChild.getBoundingClientRect().width > el.clientWidth));
        }
        const caption = await figure.locator("figcaption").innerText();
        sources[treatment] = await crops.locator("img").evaluateAll(nodes => nodes.map(n => n.currentSrc));
        const version = treatment === "previous" ? "before" : "after";
        const metric = ["glass", "previous"].includes(treatment)
          ? [rim.gpui.bitmap[version].rim.toFixed(1), rim["wayland-2"].bitmap[version].rim.toFixed(1)]
          : [mac.max_edge_error_pt + " pt", linux.max_edge_error_pt + " pt"];
        assert(caption.includes(metric[0] + " on Mac and " + metric[1] + " on Wayland"));
      }
      for (const index of [1, 2]) assert.notEqual(sources.previous[index], sources.glass[index]);
    }
    {
      const fills = page.locator("#gradient-fills");
      const frame = fills.locator("figure:visible");
      for (const shape of ["angular", "radial", "linear"]) {
        await fills.locator('input[value="' + shape + '"]').check();
        const example = fills.locator(".backdrop img:visible");
        assert.equal(await example.getAttribute("data-fill"), shape);
        await example.scrollIntoViewIfNeeded();
        await page.waitForFunction(el => el.complete && el.naturalWidth > 0, await example.elementHandle());
        await example.evaluate(el => el.decode());
      }
      const links = await frame.locator(".study-links a").evaluateAll(nodes => nodes.map(a => a.href));
      const scores = (await (await page.request.get(links[0])).json())[appearance];
      const linux = await (await page.request.get(links[1])).json();
      assert.equal(new URL(links[2]).hash, "#place-color-behind-glass");
      for (const step of ["standard", "shifted", "translucent"]) {
        await fills.locator('input[value="' + step + '"]').check();
        const images = frame.locator("img:visible");
        assert.equal(await images.count(), 4);
        for (const img of await images.all()) {
          assert.equal(await img.getAttribute("data-fill"), step);
          await img.scrollIntoViewIfNeeded();
          await page.waitForFunction(el => el.complete && el.naturalWidth > 0, await img.elementHandle());
          await img.evaluate(el => el.decode());
        }
        const text = await frame.locator("figcaption").innerText();
        const key = step === "translucent" ? "translucent" : "opaque";
        const worst = Math.max(scores.score[key], ...Object.values(linux).map(r => r.score[key]));
        assert(text.includes(worst.toFixed(2) + " out of 255"));
      }
    }
    for (const [id, study, stages, width] of [
      ["bitmap-images", "images", ["start", "end", "overflow", "edge", "glass"], 560],
      ["gradient-fills", "gradients", ["standard", "shifted", "translucent"], 560],
      ["shape-outlines", "shapes", ["tall", "border", "curves", "shift-2", "clipped"], 520],
    ]) {
      const section = page.locator("#" + id);
      await section.locator('input[value="Windows"]').check();
      const figure = section.locator("figure:visible");
      assert.equal(await figure.count(), 1);
      const url = await figure.getByText("Windows measurements").evaluate(a => a.href);
      const data = await (await page.request.get(url)).json();
      assert.equal(data.windows_dpi, 96);
      for (const stage of stages) {
        await section.locator(`input[name="${study}-windows-frame"][value="win-${stage}"]`).check();
        const pair = figure.locator("img:visible");
        assert.equal(await pair.count(), stage === "edge" ? 3 : 2);
        for (const [index, img] of (await pair.all()).entries()) {
          await img.scrollIntoViewIfNeeded();
          await img.evaluate(el => el.decode());
          assert.equal(await img.evaluate(el => el.naturalWidth), width * (index ? 1 : 2));
          assert.equal(await img.evaluate(el => el.closest("a").href), await img.evaluate(el => el.currentSrc));
        }
        assert.equal(await figure.locator("figcaption > span." + stage + ":visible").count(), 1);
      }
      const caption = await figure.locator("figcaption").innerText();
      if (study === "shapes") assert(caption.includes(data.clipped.positions + " stops"));
      if (study === "gradients") assert(caption.includes(data.score.swatches.toFixed(2) + "/255"));
      if (study === "images") assert(caption.includes(data.glass_rim_mae.toFixed(2) + "/255"));
      await section.locator('input[value="Mac and Linux"]').check();
    }
    {
      const adaptive = page.locator("#adaptive-layout");
      const frame = adaptive.locator("figure:visible");
      const links = await frame.locator(".study-links a").evaluateAll(nodes => nodes.map(a => a.href));
      const scores = (await (await page.request.get(links[0])).json())[appearance];
      const linux = await (await page.request.get(links[1])).json();
      assert.equal(new URL(links[2]).hash, "#adapt-to-available-space");
      for (const run of Object.values(linux)) assert.deepEqual(run.hits, scores.swiftui.hits);
      for (const step of ["exact", "narrow", "short", "compact", "fallback"]) {
        await adaptive.locator('input[value="' + step + '"]').check();
        const images = frame.locator("img:visible");
        assert.equal(await images.count(), 4);
        for (const img of await images.all()) {
          assert.equal(await img.getAttribute("data-adaptive"), step);
          await img.scrollIntoViewIfNeeded();
          await img.evaluate(el => el.decode());
        }
        const caption = await frame.locator("figcaption").innerText();
        const { ancestor, window } = scores.swiftui.states[step].bars;
        assert(caption.includes(ancestor[2] + " pt from its parent") && caption.includes(window[2] + " pt from the window"));
        assert(caption.includes(scores.score.hits + " hits per run"));
      }
    }
    {
      const split = page.locator("#split-views");
      const frame = split.locator("figure:visible");
      const links = await frame.locator(".study-links a").evaluateAll(nodes => nodes.map(a => a.href));
      const scores = (await (await page.request.get(links[0])).json())[appearance];
      const linux = await (await page.request.get(links[1])).json();
      assert.equal(new URL(links[2]).hash, "#resize-two-panes");
      assert.equal(linux["wayland-2"].accessibility.external_changes, 2);
      for (const step of ["initial", "grip", "leading", "trailing", "top", "bottom"]) {
        await split.locator('input[value="' + step + '"]').check();
        const images = frame.locator("img:visible");
        assert.equal(await images.count(), 4);
        for (const img of await images.all()) {
          assert.equal(await img.getAttribute("data-split"), step);
          await img.scrollIntoViewIfNeeded();
          await img.evaluate(el => el.decode());
        }
        const caption = await frame.locator("figcaption").innerText();
        const [width, height] = scores.swiftui.leading_sizes_pt[step];
        assert(caption.includes(width + " pt wide") && caption.includes(height + " pt tall"));
        assert(caption.includes(scores.score.pointer_states + " pointer states"));
      }
    }
    const stacks = page.locator("#stack-layout");
    const figure = stacks.locator("figure:visible");
    const reports = await figure.locator("a").evaluateAll(links => links.map(a => a.href));
    const native = (await (await page.request.get(reports[0])).json())[appearance];
    const linux = await (await page.request.get(reports[1])).json();
    const windowsStacks = await (await page.request.get(reports[3])).json();
    assert.deepEqual(windowsStacks.hits, native.swiftui.hits);
    for (const size of ["compact", "wide"]) {
      await stacks.locator('input[value="' + size + '"]').check();
      assert.equal(await figure.locator("img:visible").count(), 5);
      assert.equal(await figure.locator("img." + size + ":visible").count(), 5);
      for (const image of await figure.locator("img:visible").all()) {
        await image.scrollIntoViewIfNeeded();
        await page.waitForFunction(el => el.complete && el.naturalWidth > 0, await image.elementHandle());
        await image.evaluate(el => el.decode());
      }
      const text = await figure.innerText();
      assert(text.includes(native.swiftui.states[size].spacers_pt[0].toString()));
      assert(text.includes(linux["wayland-1"].score.max_edge_error_pt + " pt"));
    }
    const travel = await checkClip(page, page.locator("#slider-travel"), appearance);
    assert(await travel.locator("video").evaluate(el => el.clientHeight - el.clientWidth * 684 / 848 >= 50));
    const travelURL = await travel.locator("a").first().evaluate(link => link.href);
    const { summary } = await (await page.request.get(travelURL)).json();
    const text = await travel.innerText();
    for (const mode of ["layer", "smooth"]) {
      assert(text.includes(summary[mode].travel_mae_pt.toFixed(2)));
    }
    assert(summary.smooth.intermediate > 0 && summary["smooth-double"].intermediate === 0);
    assert(summary.smooth.travel_mae_pt < summary.layer.travel_mae_pt);
    const stepped = page.locator("#stepped-slider figure:visible");
    assert.equal(await stepped.count(), 1);
    assert(await stepped.evaluate((el, theme) => el.classList.contains("capture-" + theme), appearance));
    assert.equal(await stepped.locator("img").count(), 3);
    for (const img of await stepped.locator("img").all()) {
      await img.scrollIntoViewIfNeeded();
      await page.waitForFunction(el => el.complete && el.naturalWidth > 0, await img.elementHandle());
      await img.evaluate(el => el.decode());
      assert.equal(await img.evaluate(el => el.naturalWidth), 280);
    }
    const steppedURL = await stepped.locator("a").first().evaluate(link => link.href);
    const steppedReport = await (await page.request.get(steppedURL)).json();
    assert((await stepped.innerText()).includes(steppedReport.summary.smooth.center_mae_pt.toFixed(2)));
    const tracking = page.locator("#slider-tracking figure:visible");
    assert.equal(await tracking.count(), 1);
    assert(await tracking.evaluate((el, theme) => el.classList.contains("capture-" + theme), appearance));
    const stills = tracking.locator("img");
    assert.equal(await stills.count(), 3);
    for (const img of await stills.all()) {
      await img.scrollIntoViewIfNeeded();
      await page.waitForFunction(el => el.complete && el.naturalWidth > 0, await img.elementHandle());
      await img.evaluate(el => el.decode());
      assert.equal(await img.evaluate(el => el.naturalWidth), 720);
    }
    assert((await tracking.innerText()).includes("20 pt"));
    const sliderFilm = slider.locator("video:visible");
    assert.equal(await sliderFilm.count(), 1);
    assert((await sliderFilm.getAttribute("aria-label")).includes(appearance + " mode"));
    assert(await sliderFilm.evaluate(el => el.controls && el.paused && !el.autoplay));
    for (const asset of [await sliderFilm.getAttribute("poster"), await sliderFilm.locator("source").getAttribute("src")]) {
      assert((await page.request.head(new URL(asset, origin).href)).ok());
    }
    const sliderScores = await (await page.request.get(new URL("/source/slider-motion.txt", origin).href)).json();
    assert((await slider.locator("figure.capture-" + appearance).innerText()).includes(sliderScores[appearance].after.mean_pt.toFixed(2) + " pt"));
    const tint = page.locator("#system-tint");
    const curves = await (await page.request.get(new URL("/source/preferences.txt", origin).href)).json();
    for (const [index, stop] of [...curves.tint_percent, "reduced"].entries()) {
      await tint.locator(`input[value="${stop}"]`).check();
      const figure = tint.locator("figure:visible");
      assert.equal(await figure.count(), 1);
      assert.equal(await figure.getAttribute("class"), "capture-" + appearance);
      assert.equal(await tint.locator("[data-tint]:visible").getAttribute("data-tint"), String(stop));
      const expected = curves.appearances[appearance].regular_strength_percent[index];
      assert.equal(await figure.locator(".tint-pair span").last().innerText(),
        stop === "reduced" ? "GPUI opaque" : `GPUI at ${expected}%`);
      const pair = figure.locator("img");
      assert.equal(await pair.count(), 2);
      await figure.scrollIntoViewIfNeeded();
      for (const image of await pair.all()) {
        await image.evaluate(img => img.decode());
        assert.deepEqual(await image.evaluate(img => [img.naturalWidth, img.naturalHeight]), [1400, 794]);
      }
    }
    const opaque = page.locator("#opaque-foreground");
    const pairs = await (await page.request.get(new URL("/source/paired-opaque.txt", origin).href)).json();
    for (const stop of [0, 50, 100]) {
      await opaque.locator(`input[value="${stop}"]`).check();
      const figure = opaque.locator("figure:visible");
      assert.equal(await figure.count(), 1);
      assert.equal(await figure.getAttribute("class"), "capture-" + appearance);
      assert.equal(await opaque.locator("[data-opaque]:visible").getAttribute("data-opaque"), String(stop));
      const sample = pairs[appearance].samples[stop / 5];
      const caption = await figure.locator("figcaption").innerText();
      assert(caption.includes(sample.contrast.toFixed(2)+":1"));
      assert(caption.includes(sample.ink ? "white text" : "black text"));
      assert(caption.includes(pairs[appearance].scenes.steps[stop].paired.rim.toFixed(2)));
      await figure.scrollIntoViewIfNeeded();
      assert.equal(await figure.locator("img").count(), 2);
      for (const image of await figure.locator("img").all()) {
        await image.evaluate(img => img.decode());
        assert.deepEqual(await image.evaluate(img => [img.naturalWidth, img.naturalHeight]), [1400, 794]);
      }
    }
    const waiting = page.locator("#waiting-progress figure:visible");
    assert.equal(await waiting.count(), 1);
    const activityClip = waiting.locator("video");
    assert((await activityClip.getAttribute("aria-label")).includes(appearance + " mode"));
    assert(await activityClip.evaluate(el => el.controls && el.paused && !el.autoplay && el.clientHeight >= el.clientWidth / 2 + 50));
    for (const asset of [await activityClip.getAttribute("poster"), await activityClip.locator("source").getAttribute("src")]) {
      assert((await page.request.head(new URL(asset, origin).href)).ok());
    }
    const activity = await (await page.request.get(new URL("/source/activity.txt", origin).href)).json();
    const activityTiming = activity[appearance];
    for (const value of [activityTiming.gpui.barMs + " ms", activityTiming.swiftui.spinnerMs + " ms", activityTiming.rgbMAE.spinner.toFixed(2)]) {
      assert((await waiting.innerText()).includes(value));
    }
    const timerStudy = page.locator("#timed-progress");
    for (const state of ["active", "inactive"]) {
      await timerStudy.locator(`input[value="${state}"]`).check();
      const panel = timerStudy.locator("figure:visible");
      assert.equal(await panel.count(), 1);
      const timerFilm = panel.locator("video");
      assert((await timerFilm.getAttribute("aria-label")).includes(`in ${state} windows in ${appearance} mode`));
      assert(await timerFilm.evaluate(el => el.controls && el.paused && !el.autoplay));
      for (const asset of [await timerFilm.getAttribute("poster"), await timerFilm.locator("source").getAttribute("src")]) {
        assert((await page.request.head(new URL(asset, origin).href)).ok());
      }
      const scores = await (await page.request.get(new URL(`/source/timed-${state}.txt`, origin).href)).json();
      assert.equal(scores[appearance].key, state === "active");
      for (const score of Object.values(scores[appearance].meanErrorPt)) {
        assert((await panel.innerText()).includes(score.toFixed(2) + " pt"));
      }
    }
    await timerStudy.locator('input[value="windows"]').check();
    const wakeDetails = timerStudy.locator("figure:visible");
    for (const img of await wakeDetails.locator("img").all()) {
      await img.scrollIntoViewIfNeeded();
      await img.evaluate(el => el.decode());
      assert.equal(await img.evaluate(el => el.naturalWidth), 360);
    }
    assert.equal(await wakeDetails.locator("img").count(), 2);
    const wakeReport = await (await page.request.get(new URL("/source/timer-wake.txt", origin).href)).json();
    assert((await wakeDetails.innerText()).includes(`${wakeReport.before[appearance].samples} samples`));
    await timerStudy.locator('input[value="active"]').check();
    const indicators = page.locator("#glass-indicators");
    const indicatorReport = await (await page.request.get(new URL("/source/indicators.txt", origin).href)).json();
    for (const i of [0, 3, 6, 9]) {
      await indicators.locator(`input[value="${i}"]`).check();
      const figure = indicators.locator("figure:visible");
      assert.equal(await figure.getAttribute("class"), "capture-" + appearance);
      await figure.scrollIntoViewIfNeeded();
      assert.equal(await figure.locator("img").count(), 2);
      for (const img of await figure.locator("img").all()) {
        await img.evaluate(el => el.decode());
        assert((await img.getAttribute("alt")).includes(indicatorReport.levels[i] + "%"));
        assert.equal(await img.evaluate(el => el.naturalWidth), 720);
      }
      assert(await figure.evaluate(el => {
        const box = el.getBoundingClientRect();
        return [...el.querySelectorAll(".crop")].every(crop => {
          const bounds = crop.getBoundingClientRect();
          return bounds.height > 40 && bounds.top >= box.top && bounds.bottom <= box.bottom;
        });
      }));
      const text = await figure.locator("figcaption").innerText();
      for (const style of Object.values(indicatorReport[appearance].comparisons))
        assert(text.includes(style.rgbMAE[i].toFixed(2)));
    }
    await indicators.locator('input[value="Windows"]').check();
    const winIndicators = await (await page.request.get(new URL(`/source/indicators-windows-${appearance}.txt`, origin).href)).json();
    for (const i of [0, 3, 6, 9]) {
      await indicators.locator(`input[value="${i}"]`).check();
      const figure = indicators.locator("figure:visible");
      const images = figure.locator("img");
      assert.equal(await images.count(), 2);
      const sizes = await images.evaluateAll(async imgs => Promise.all(imgs.map(async img => {
        await img.decode();
        return img.naturalWidth;
      })));
      assert.deepEqual(sizes, [720, 360]);
      const caption = await figure.locator("figcaption").innerText();
      for (const style of Object.values(winIndicators.comparisons)) assert(caption.includes(style.rgbMAE[i].toFixed(2)));
    }
    await indicators.locator('input[value="macOS"]').check();
    const winGroups = page.locator("#windows-toolbar");
    for (const i of [0, 1, 2, 3]) {
      await winGroups.locator(`input[value="${i}"]`).check();
      const figures = winGroups.locator("figure:visible");
      assert.equal(await figures.count(), 1);
      assert.equal(await figures.locator("img").count(), 2);
      for (const img of await figures.locator("img").all()) {
        await img.scrollIntoViewIfNeeded();
        await img.evaluate(el => el.decode());
      }
      assert((await figures.innerText()).includes("Windows measured"));
    }
    for (const [selector, phases] of [
      ["#glass-toggle-button", ["off", "mixed", "on", "on-down", "disabled-on"]],
      ["#links-and-labels", ["rest", "held", "focus", "disabled", "changed-ax"]],
      ["#button-variants", ["Browse", "Details", "Remove", "Save"]],
      ["#prominent-glass-button", ["rest", "held", "drag-out", "reentered", "disabled"]],
    ]) {
      const study = page.locator(selector);
      for (const phase of phases) {
        await study.locator(`input[value="${phase}"]`).check();
        const figure = study.locator("figure:visible");
        assert.equal(await figure.getAttribute("class"), "capture-" + appearance);
        assert.equal(await figure.getAttribute("data-state"), phase);
        const links = selector === "#links-and-labels";
        assert.equal(await figure.locator("img").count(), links ? 4 : 3);
        if (links && phase === "disabled") {
          const url = await figure.getByRole("link", {name: "Windows results"}).getAttribute("href");
          const report = await (await page.request.get(new URL(url, origin).href)).json();
          assert.equal(report.appearance, appearance);
          assert.equal(report.states["disabled-ax"].enabled, false);
          assert.equal(report.states["changed-ax"].opens, 4);
          assert.equal(report.states["changed-ax"].focused, false);
          assert.equal(report.states["default-ax"].focused, true);
          assert.equal(new URL(report.states.reopened.destination).hash, "#top");
        }
        for (const img of await figure.locator("img").all()) {
          // A checked radio can be in view while its lazy capture is still offscreen.
          await img.scrollIntoViewIfNeeded();
          await page.waitForFunction(el => el.complete && el.naturalWidth > 0, await img.elementHandle());
          await img.evaluate(el => el.decode());
          const windowsLink = links && (await img.getAttribute("alt")).startsWith("Glassloom on Windows,");
          assert.equal(await img.evaluate(el => el.naturalWidth), windowsLink ? 360 : 720);
        }
      }
    }
    const checkbox = page.locator("#glass-checkbox figure:visible");
    assert.equal(await checkbox.getAttribute("class"), "capture-" + appearance);
    await checkbox.scrollIntoViewIfNeeded();
    assert.equal(await checkbox.locator("img").count(), 12);
    for (const img of await checkbox.locator("img").all()) {
      await img.evaluate(el => el.decode());
      assert.equal(await img.evaluate(el => el.naturalWidth), 720);
    }
    const stepper = page.locator("#glass-stepper figure:visible");
    const timings = (await (await page.request.get(new URL("/source/stepper.txt", origin).href)).json())[appearance];
    assert.equal(await stepper.getAttribute("class"), "capture-" + appearance);
    await stepper.scrollIntoViewIfNeeded();
    assert.equal(await stepper.locator("img").count(), 8);
    for (const img of await stepper.locator("img").all()) {
      await img.evaluate(el => el.decode());
      assert.equal(await img.evaluate(el => el.naturalWidth), 720);
    }
    const caption = await stepper.locator("figcaption").innerText();
    for (const { timing } of [timings.swiftui, timings.gpui]) {
      assert(caption.includes(timing.firstRepeatMs + " ms"));
      assert(caption.includes(timing.medianIntervalMs + " ms"));
    }
    const interruptedButton = page.locator("#button-interruptions");
    for (const kind of ["reenabled", "reinserted", "window"]) {
      await interruptedButton.locator(`input[value="${kind}"]`).check();
      const figure = interruptedButton.locator("figure:visible");
      assert.equal(await figure.count(), 1);
      assert.equal(await figure.getAttribute("class"), "capture-" + appearance);
      assert.equal(await figure.locator("strong").textContent(),
        kind === "reinserted" ? "Both cancelled the click." : "Both fired once.");
      await figure.scrollIntoViewIfNeeded();
      assert.equal(await figure.locator("img").count(), 6);
      for (const img of await figure.locator("img").all()) {
        await img.evaluate(el => el.decode());
        assert.equal(await img.evaluate(el => el.naturalWidth), 720);
      }
    }
    const solid = page.locator("#opaque-button");
    const solidReport = await (await page.request.get(new URL("/source/opaque-button.txt", origin).href)).json();
    for (const [style, stop] of [["clear", 0], ["regular", 50]]) {
      await solid.locator(`input[value="${style}"]`).check();
      for (const phase of ["rest", "held", "drag-out", "reentered", "released"]) {
        await solid.locator(`input[value="${phase}"]`).check();
        const shown = solid.locator("figure:visible");
        assert.equal(await shown.count(), 1);
        assert.equal(await shown.getAttribute("class"), "capture-" + appearance);
        const sample = solidReport[appearance].gpui[stop][phase];
        assert((await shown.locator("figcaption").innerText()).includes(sample.contrast.toFixed(2)+":1"));
        assert.equal(await shown.locator("img").count(), 2);
        assert(await shown.evaluate(figure => {
          const bounds = figure.getBoundingClientRect();
          return [...figure.querySelectorAll(".crop")].every(crop => {
            const box = crop.getBoundingClientRect();
            return box.height > 50 && box.top >= bounds.top && box.bottom <= bounds.bottom;
          });
        }));
        for (const img of await shown.locator("img").all()) {
          await img.scrollIntoViewIfNeeded();
          await img.evaluate(el => el.decode());
          assert.equal(await img.evaluate(el => el.naturalWidth), 720);
        }
      }
    }
    const surfaceRecovery = page.locator("#surface-recovery");
    for (const key of ["before", "linux", "metal", "swift"]) {
      await surfaceRecovery.locator(`input[value="${key}"]`).check();
      const still = surfaceRecovery.locator("img:visible");
      assert.equal(await still.count(), 1);
      assert.equal(await still.getAttribute("class"), "capture-" + appearance);
      assert.equal(await surfaceRecovery.locator("figure:visible").getAttribute("data-capture"), key);
      await still.scrollIntoViewIfNeeded();
      await still.evaluate(img => img.decode());
      assert.equal(await still.evaluate(img => img.naturalWidth), 1400);
    }
    const sheet = page.locator(`#glass-sheet .mac-panel .capture-${appearance}`);
    const [sheetURL, sheetExample] = await sheet.locator("figcaption a").evaluateAll(links => links.map(a => a.href));
    const sheetData = (await (await page.request.get(sheetURL)).json())[appearance];
    assert.equal(sheetData.stops, 18);
    assert.equal(sheetData.presentations, sheetData.confirmed + sheetData.cancelled);
    for (const key of ["open", "glass"]) {
      assert((await sheet.innerText()).includes(sheetData.panel_mae[key].toFixed(2)));
    }
    assert((await (await page.request.get(sheetExample)).text()).includes("GlassSheet::present"));
    const nested = page.locator(`#nested-sheets .capture-${appearance}`);
    const [nestedURL, rustURL, swiftURL] = await nested.locator("figcaption a").evaluateAll(links => links.map(a => a.href));
    const sequence = (await (await page.request.get(nestedURL)).json())[appearance];
    assert.equal(sequence.checkpoints, 17);
    assert.equal(sequence.focus.back, sequence.focus.review);
    assert.equal(sequence.focus.apply, sequence.focus.review);
    assert.equal(sequence.counts.applied, 1);
    assert.equal(sequence.counts.layers, 1);
    assert.equal(sequence.counts.places, 1);
    assert((await nested.innerText()).includes(sequence.fallback));
    assert((await (await page.request.get(rustURL)).text()).includes("parent.review("));
    assert((await (await page.request.get(swiftURL)).text()).includes(".sheet(isPresented: $model.reviewing)"));
    const recovery = page.locator(`#sheet-recovery .capture-${appearance}`);
    const [recoveryURL, recoveryRust, recoverySwift] = await recovery.locator("figcaption a").evaluateAll(links => links.map(a => a.href));
    const order = (await (await page.request.get(recoveryURL)).json())[appearance];
    assert.equal(order.checkpoints, 12);
    assert.equal(order.previous.focus.fallback, order.focus.places);
    assert.equal(order.focus.fallback, order.focus.route);
    assert.equal(order.focus.next, order.focus.places);
    assert.equal(order.focus.wrap, order.focus.route);
    assert((await recovery.innerText()).includes(order.fallback));
    assert((await (await page.request.get(recoveryRust)).text()).includes("fn successors"));
    assert((await (await page.request.get(recoverySwift)).text()).includes('Button("Route")'));
    await recovery.locator("img").scrollIntoViewIfNeeded();
    await page.waitForFunction(theme => {
      const image = document.querySelector(`#sheet-recovery .capture-${theme} img`);
      return image.complete && image.naturalWidth === 720 && image.naturalHeight === 840;
    }, appearance);
    const sizes = page.locator(`#button-sizes .capture-${appearance}`);
    const [sizesURL, sizesRust, sizesSwift] = await sizes.locator("figcaption a").evaluateAll(links => links.map(a => a.href));
    const measurement = (await (await page.request.get(sizesURL)).json())[appearance];
    assert.equal(Object.keys(measurement.rows).length, 10);
    assert(measurement.ring_iou > measurement.previous.ring_iou);
    assert((await sizes.innerText()).includes(`${(measurement.ring_iou * 100).toFixed(1)}%`));
    assert((await (await page.request.get(sizesRust)).text()).includes("pub enum GlassButtonSize"));
    assert((await (await page.request.get(sizesSwift)).text()).includes(".controlSize(sizes["));
    await sizes.locator("img").scrollIntoViewIfNeeded();
    await page.waitForFunction(theme => {
      const image = document.querySelector(`#button-sizes .capture-${theme} img`);
      return image.complete && image.naturalWidth === 800 && image.naturalHeight === 790;
    }, appearance);
    const tones = page.locator(`#button-tones .capture-${appearance}`);
    const [toneURL, metalURL, wgpuURL] = await tones.locator("figcaption a").evaluateAll(links => links.map(a => a.href));
    const { mean_rgb_error, backdrops } = (await (await page.request.get(toneURL)).json())[appearance];
    assert(backdrops.plum.gpui.mae.ink < backdrops.plum.previous.mae.ink);
    for (const metric of ["ink", "rim"]) {
      const before = mean_rgb_error.previous[metric], after = mean_rgb_error.gpui[metric];
      assert(after < before);
      assert((await tones.innerText()).includes(`from ${before.toFixed(2)} to ${after.toFixed(2)}`));
    }
    assert((await (await page.request.get(metalURL)).text()).includes("MTLBlendOperation::ReverseSubtract"));
    assert((await (await page.request.get(wgpuURL)).text()).includes("wgpu::BlendOperation::ReverseSubtract"));
    await tones.locator("img").scrollIntoViewIfNeeded();
    await page.waitForFunction(theme => {
      const image = document.querySelector(`#button-tones .capture-${theme} img`);
      return image.complete && image.naturalWidth === 800 && image.naturalHeight === 816;
    }, appearance);
    const buttonDetail = page.locator(`#button-detail .capture-${appearance}`);
    const detailClip = buttonDetail.locator("video");
    assert(await detailClip.isVisible());
    assert.equal(await detailClip.getAttribute("height"), "604");
    assert.deepEqual(await detailClip.evaluate(async v => {
      const poster = new Image();
      poster.src = v.poster;
      await poster.decode();
      return [poster.naturalWidth, poster.naturalHeight];
    }), [800, 604]);
    assert(await detailClip.evaluate(v => v.controls && !v.autoplay && v.paused));
    for (const url of await detailClip.evaluate(v => [v.poster, v.querySelector("source").src])) {
      assert((await page.request.head(url)).ok());
    }
    const [detailURL, detailMetal, detailWGSL] = await buttonDetail.locator("figcaption a").evaluateAll(links => links.map(a => a.href));
    const detailData = (await (await page.request.get(detailURL)).json())[appearance];
    assert.deepEqual(detailData.offsets_pt, [0, 17, 43, 17, 0]);
    for (const { previous, gpui } of Object.values(detailData.scenes)) {
      assert(gpui.mae.side < previous.mae.side && gpui.mae.ink < previous.mae.ink);
    }
    assert((await buttonDetail.innerText()).includes(detailData.scenes.rocket.gpui.mae.side.toFixed(2)));
    assert((await (await page.request.get(detailMetal)).text()).includes("0.53 * r"));
    assert((await (await page.request.get(detailWGSL)).text()).includes("0.49 * r"));
    const scrolling = page.locator(`#button-scroll .capture-${appearance}`);
    const scrollClip = scrolling.locator("video");
    assert(await scrollClip.isVisible());
    assert.deepEqual(await scrollClip.evaluate(async video => {
      const poster = new Image();
      poster.src = video.poster;
      await poster.decode();
      return [poster.naturalWidth, poster.naturalHeight, video.controls, video.paused, video.autoplay];
    }), [744, 560, true, true, false]);
    assert((await page.request.head(await scrollClip.locator("source").evaluate(node => node.src))).ok());
    const [scrollURL, scrollRepeatURL, scrollReplayURL] = await scrolling.locator("figcaption a").evaluateAll(links => links.map(a => a.href));
    for (const url of [scrollURL, scrollRepeatURL]) {
      const photos = Object.values((await (await page.request.get(url)).json())[appearance].photos);
      assert.equal(photos.length, 3);
      assert(photos.every(p => p.matched >= 80 && p.errors.gpui.ink < 4));
      if (url === scrollURL) {
        const caption = await scrolling.innerText();
        assert(caption.includes((photos.reduce((n, p) => n + p.errors.gpui.ink, 0) / photos.length).toFixed(2)));
        assert(caption.includes(photos.reduce((n, p) => n + p.runs.gpui.presented, 0) + " of 288"));
      }
    }
    assert((await (await page.request.get(scrollReplayURL)).text()).includes("func replayScroll"));
    const validation = page.locator(`#button-validation .capture-${appearance}`);
    const validationClip = validation.locator("video");
    assert(await validationClip.isVisible());
    assert.deepEqual(await validationClip.evaluate(async v => {
      const image = new Image();
      image.src = v.poster;
      await image.decode();
      return [image.naturalWidth, image.naturalHeight, v.controls, v.autoplay, v.paused];
    }), [520, 324, true, false, true]);
    assert((await page.request.head(await validationClip.locator("source").evaluate(n => n.src))).ok());
    const [firstPhoto, secondPhoto, linuxPhoto] = await validation.locator("figcaption a").evaluateAll(links => links.map(a => a.href));
    for (const url of [firstPhoto, secondPhoto]) {
      const study = (await (await page.request.get(url)).json())[appearance].photos.astronaut;
      assert(study.matched >= 80 && study.outside.includes("ink"));
      assert.equal(study.outside.includes("face"), appearance === "light");
      if (url === firstPhoto) {
        const text = await validation.innerText();
        assert(text.includes(study.errors.gpui.ink.toFixed(2)));
        for (const run of Object.values(study.runs)) {
          assert(text.includes(run.timing_ms.request_to_view.median.toFixed(1) + " ms"));
        }
      }
    }
    const linuxRuns = await (await page.request.get(linuxPhoto)).json();
    assert.equal(linuxRuns.appearance, appearance);
    for (const scale of ["1", "2"]) assert.equal(linuxRuns.scales[scale].matched, 96);
    const contrastStudy = page.locator(`#button-contrast .capture-${appearance}`);
    const contrastClip = contrastStudy.locator("video");
    assert(await contrastClip.isVisible());
    assert.deepEqual(await contrastClip.evaluate(async v => {
      const image = new Image();
      image.src = v.poster;
      await image.decode();
      return [image.naturalWidth, image.naturalHeight, v.controls, v.autoplay, v.paused];
    }), [744, 484, true, false, true]);
    assert((await page.request.head(await contrastClip.locator("source").evaluate(n => n.src))).ok());
    const [normalRun, reversedRun, frameAPI] = await contrastStudy.locator("figcaption a").evaluateAll(links => links.map(a => a.href));
    for (const url of [normalRun, reversedRun]) {
      const study = (await (await page.request.get(url)).json())[appearance];
      const { astronaut, camera } = study.photos;
      assert.deepEqual(study.schedule_order, url === normalRun ? ["default", "layer"] : ["layer", "default"]);
      assert.equal(astronaut.outside.length, 0);
      assert(camera.outside.includes("face"));
      for (const photo of [astronaut, camera]) {
        assert(photo.identical_schedule_steps >= photo.matched);
        assert.deepEqual(photo.errors.gpui, photo.errors.layer);
      }
      if (url === normalRun) {
        const text = await contrastStudy.innerText();
        assert(text.includes(astronaut.errors.gpui.ink.toFixed(2)) && text.includes(camera.errors.gpui.face.toFixed(2)));
      }
    }
    assert((await (await page.request.get(frameAPI)).text()).includes("pub fn request_glass_frame"));
    const inputStudy = page.locator(`#button-input .capture-${appearance}`);
    const inputClip = inputStudy.locator("video");
    assert(await inputClip.isVisible());
    assert.deepEqual(await inputClip.evaluate(async v => {
      const poster = new Image();
      poster.src = v.poster;
      await poster.decode();
      return [poster.naturalWidth, poster.naturalHeight, v.controls, v.autoplay, v.paused];
    }), [520, 560, true, false, true]);
    assert((await page.request.head(await inputClip.locator("source").evaluate(n => n.src))).ok());
    const [firstInput, repeatInput, inputReplay, presentationURL] = await inputStudy.locator("figcaption a").evaluateAll(links => links.map(a => a.href));
    for (const url of [firstInput, repeatInput]) {
      const study = (await (await page.request.get(url)).json())[appearance];
      assert.deepEqual(study.schedule_order, url === firstInput ? ["default", "layer"] : ["layer", "default"]);
      const { drag, wheel, brick } = study.photos;
      for (const sample of [drag, wheel, brick]) {
        assert(sample.identical_schedule_steps >= sample.matched);
        assert(sample.default_vs_swiftui.matched >= sample.matched);
        const misses = appearance === "dark" && sample !== brick ? ["side_change"] : [];
        assert.deepEqual(sample.default_vs_swiftui.outside, misses);
        assert.deepEqual(sample.errors.gpui, sample.errors.layer);
        assert(sample.runs.layer.layer_call_us.median > 0);
        for (const run of Object.values(sample.runs)) assert.equal(run.timing_ms.handled, 96);
      }
      assert.deepEqual(brick.outside, []);
      if (url === firstInput) {
        const copy = await inputStudy.innerText();
        assert(!/\.[A-Z]/.test(copy));
        assert(copy.includes(drag.default_vs_swiftui.errors.face.toFixed(2)) && copy.includes(String(brick.default_vs_swiftui.matched)));
        if (appearance === "dark") assert(copy.includes(drag.default_vs_swiftui.errors.side_change.toFixed(2)));
      }
    }
    assert((await (await page.request.get(inputReplay)).text()).includes("probe_button_input"));
    const presentation = (await (await page.request.get(presentationURL)).json()).summary;
    const inputText = await inputStudy.innerText();
    for (const schedule of [presentation.gpui, presentation.layer]) {
      assert.equal(schedule.correct_returns, schedule.trials);
      assert.equal(schedule.submitted, schedule.presented + schedule.skipped + schedule.pending);
      assert(inputText.includes(String(schedule.metal.positions)));
      assert(inputText.includes(schedule.metal.median_ms.toFixed(1)));
    }
    assert(presentation.layer.metal.positions < presentation.gpui.metal.positions);
    assert(presentation.layer.metal.median_ms < presentation.gpui.metal.median_ms);
    const stripes = page.locator(`#button-stripes .capture-${appearance}`);
    const stripeClip = stripes.locator("video");
    assert(await stripeClip.isVisible());
    assert.deepEqual(await stripeClip.evaluate(async v => {
      const poster = new Image();
      poster.src = v.poster;
      await poster.decode();
      return [poster.naturalWidth, poster.naturalHeight, v.controls, v.autoplay, v.paused];
    }), [744, 356, true, false, true]);
    assert((await page.request.head(await stripeClip.locator("source").evaluate(n => n.src))).ok());
    const [firstStripe, repeatStripe, linuxStripe, restingFrames] = await stripes.locator("figcaption a").evaluateAll(links => links.map(a => a.href));
    const settled = (await (await page.request.get(restingFrames)).json())[`${appearance}/swiftui/stripes`];
    assert.equal(settled.samples.fresh.stream, 384);
    assert.equal(settled.samples.fresh.still, 384);
    if (appearance === "light") {
      const caption = await stripes.innerText();
      for (const sample of [settled.samples.initial, settled.samples.fresh]) {
        assert(sample.face_mae >= 3 && caption.includes(sample.face_mae.toFixed(2)));
      }
    } else {
      assert.equal(settled.samples.fresh.face_mae, 0);
    }
    for (const url of [firstStripe, repeatStripe]) {
      const study = (await (await page.request.get(url)).json())[appearance];
      assert.deepEqual(study.rate_order, url === firstStripe ? [60, 120] : [120, 60]);
      for (const rate of [60, 120]) {
        const sample = study.photos[rate];
        for (const group of [sample, sample.default_vs_swiftui]) {
          assert.deepEqual(group.outside, ["side_change"]);
        }
        assert.deepEqual(sample.capture_outside, appearance === "light" ? ["swiftui"] : []);
        assert(sample.identical_schedule_steps >= sample.matched);
        for (const run of Object.values(sample.runs)) {
          assert.equal(run.timing_ms.handled, 384);
          assert.equal(run.display_link.requested_hz, rate);
        }
        if (url === firstStripe) {
          const { previous, gpui } = sample.errors;
          for (const key of ["ink", "face", "face_change", "side_change"]) assert(gpui[key] < previous[key]);
          const copy = await stripes.innerText();
          if (rate === 60) {
            const rows = stripes.locator("tbody tr");
            const keys = ["ink", "face", "face_change", "side", "side_change"];
            assert.equal(await rows.count(), keys.length);
            for (const [i, key] of keys.entries()) {
              assert.deepEqual(await rows.nth(i).locator("td").allTextContents(),
                [previous[key].toFixed(2), gpui[key].toFixed(2), "< " + sample.limits[key].toFixed(2)]);
            }
          }
          if (rate === 120) assert(copy.includes(sample.runs.gpui.display_link.delivered_hz.toFixed(1)));
        }
      }
    }
    const stripePhotos = (await (await page.request.get(new URL("/source/button-stripes-photos.txt", origin).href)).json())[appearance].photos;
    for (const row of Object.values(stripePhotos)) assert.deepEqual(row.default_vs_swiftui.outside, []);
    assert((await stripes.innerText()).includes(stripePhotos.drag.default_vs_swiftui.errors.side_change.toFixed(2)));
    const desktops = await (await page.request.get(linuxStripe)).json();
    assert.equal(desktops.appearance, appearance);
    for (const data of Object.values(desktops.scales)) {
      assert.equal(data.matched, 96);
      assert.equal(data.runs.wayland.pattern, "stripes");
    }
    const buttons = page.locator(`#button-focus .capture-${appearance}`);
    const [focusReport, focusHandler, focusReplay] = await buttons.locator("figcaption a").evaluateAll(links => links.map(a => a.href));
    const { on, off } = (await (await page.request.get(focusReport)).json())[appearance];
    assert.equal(on.matched + off.matched, 36);
    assert.deepEqual(on.phases["click-soundings"], { focus: ["Route"], ring: ["Route"], action: "Soundings" });
    assert.equal(on.phases["space-down"].action, "Route");
    assert.equal(on.phases["tab-space"].action, "Soundings");
    assert.deepEqual(off.phases["space-down"], { focus: [], ring: [], action: null });
    assert((await buttons.innerText()).includes(`up from ${on.previous_matches + off.previous_matches}`));
    assert((await (await page.request.get(focusHandler)).text()).includes("fn focus_for_navigation"));
    assert((await (await page.request.get(focusReplay)).text()).includes("func replayFocus"));
    const availability = page.locator(`#button-recovery .capture-${appearance}`);
    const [reportUrl, handlerUrl, replayUrl] = await availability.locator("figcaption a").evaluateAll(links => links.map(a => a.href));
    const availabilityData = (await (await page.request.get(reportUrl)).json())[appearance];
    assert.equal(availabilityData.on.matched, 22);
    assert.equal(availabilityData.off.matched, 23);
    const disabled = availabilityData.on.differences["disable-space"];
    assert.equal(disabled.swiftui.action, "Route");
    assert.equal(disabled.gpui.action, null);
    assert.equal(availabilityData.on.gpui["remove-space"].action, "Soundings");
    assert.deepEqual(availabilityData.on.gpui["remove-restore"].ring, ["Soundings"]);
    assert((await availability.innerText()).includes("45 of 46"));
    assert((await (await page.request.get(handlerUrl)).text()).includes("fn prepare_removal"));
    assert((await (await page.request.get(replayUrl)).text()).includes("GLASS_BUTTON_RECOVERY"));
    const grid = page.locator(`#button-traversal .capture-${appearance}`);
    const [keysUrl, gridUrl, nativeGridUrl] = await grid.locator("figcaption a").evaluateAll(links => links.map(a => a.href));
    const gridData = (await (await page.request.get(keysUrl)).json())[appearance];
    assert.equal(gridData.on.matched + gridData.off.matched, 74);
    assert.deepEqual(gridData.on.previous_mismatches, ["empty-next", "empty-next-space"]);
    const phases = gridData.on.phases;
    assert.equal(phases["pair-space"].action, "Large Route");
    assert.equal(phases["wrap-space"].action, "Mini Soundings");
    assert.equal(phases["host-space"].action, "Small Route");
    assert.deepEqual(phases["empty-restore"].ring, []);
    assert.equal(phases["empty-restore-space"].action, null);
    assert.equal(phases["empty-next-space"].action, "Mini Route");
    assert.equal(gridData.off.phases["empty-next-space"].action, null);
    assert((await grid.innerText()).includes("74 checkpoints"));
    assert((await (await page.request.get(gridUrl)).text()).includes("GlassButton::prepare_removals"));
    assert((await (await page.request.get(nativeGridUrl)).text()).includes("model.hiddenStops"));
    const edgeFigure = await checkClip(page, edges, appearance);
    const [edgeReport, hitTest, phoneLink] = await edgeFigure.locator("a").evaluateAll(links => links.map(a => a.href));
    const outcomes = (await (await page.request.get(edgeReport)).json())[appearance];
    assert.equal(outcomes.matched, outcomes.clicks + outcomes.drags);
    assert.equal(outcomes.matched, 85);
    assert((await edgeFigure.innerText()).includes(`up from ${outcomes.previous_matches}`));
    assert(Object.values(outcomes.rows).every(row => row.swiftui.outline_width_range_pt === 0));
    assert((await (await page.request.get(hitTest)).text()).includes("fn admits("));
    assert.equal(new URL(phoneLink).hash, "#press-and-drag");
    await checkNestedMotion(page, nestedMotion, appearance);
    await checkChildTurns(page, childTurns, appearance);
    await checkInterruptions(page, interruptions, appearance);
    const transition = sheetMotion.locator(`.capture-${appearance}`);
    const movie = transition.locator("video");
    assert.equal(await sheetMotion.locator("video:visible").count(), 1);
    assert(await movie.isVisible() && await movie.evaluate(el => el.controls && !el.autoplay && el.paused));
    for (const asset of [await movie.getAttribute("poster"), await movie.locator("source").getAttribute("src")]) {
      assert((await page.request.head(new URL(asset, origin).href)).ok(), asset);
    }
    const [motionData, motionCode] = await transition.locator("a").evaluateAll(links => links.map(a => a.href));
    const timingData = (await (await page.request.get(motionData)).json())[appearance];
    assert(timingData.standard.ring_error_ms < timingData.standard.previous.ring_error_ms);
    assert.equal(timingData.reduced.travel_mae_pt, 0);
    for (const mode of ["standard", "reduced"]) {
      assert((await transition.innerText()).includes(timingData[mode].ring_error_ms.toFixed(1)));
    }
    assert((await (await page.request.get(motionCode)).text()).includes("enum Motion"));
    const menu = page.locator(`#glass-menu .mac-panel .capture-${appearance}`);
    const [reportURL, exampleURL] = await menu.locator("figcaption a").evaluateAll(links => links.map(a => a.href));
    const menuData = (await (await page.request.get(reportURL)).json())[appearance];
    assert.equal(menuData.stops, 30);
    assert.equal(menuData.actions, 4);
    assert.equal(menuData.highlight_centers_pt.drag, 205);
    assert((await menu.innerText()).includes(menuData.panel_mae.toFixed(2)));
    assert((await (await page.request.get(exampleURL)).text()).includes("GlassMenu::new"));
    for (const [kind, stages, matched] of [["menu", ["skip", "drag", "drop-outside"], 30], ["sheet", ["open", "tab", "escape"], 18]]) {
      const study = page.locator("#glass-" + kind);
      await study.locator('input[value="Windows"]').check();
      const figure = study.locator("figure:visible");
      assert.equal(await figure.count(), 1);
      const url = await figure.getByText("Windows measurements").getAttribute("href");
      const data = await (await page.request.get(new URL(url, origin).href)).json();
      assert.equal(data.matched_states, matched);
      for (const stage of stages) {
        await study.locator(`input[name="${kind}-input"][value="${stage}"]`).check();
        const frames = figure.locator("img:visible");
        assert.equal(await frames.count(), 2);
        for (const [index, img] of (await frames.all()).entries()) {
          await img.scrollIntoViewIfNeeded();
          await img.evaluate(el => el.decode());
          assert.equal(await img.evaluate(el => el.naturalWidth), index ? 360 : 720);
        }
        assert.equal(await figure.locator("figcaption > ." + stage + ":visible").count(), 1);
        assert(data.results[stage].focus);
      }
      await study.locator('input[value="Mac"]').check();
    }
    const toggle = switchStudy.locator(`.capture-${appearance}`);
    assert.equal(await switchStudy.locator("video:visible").count(), 1);
    const [releaseURL, scores, holdout, example, rimURL] = await toggle.locator("a").evaluateAll(links => links.map(a => a.href));
    const releaseData = await (await page.request.get(releaseURL)).json();
    assert.equal(releaseData.summary.gpui.count, 20);
    for (const app of ["swiftui", "previous", "gpui"]) {
      assert((await toggle.innerText()).includes(Math.round(releaseData.summary[app].median_ms) + " ms"));
    }
    for (const mode of ["settle", "motion", "holdout"]) {
      await switchStudy.locator('input[value="' + mode + '"]').check();
      const panel = toggle.locator("video:visible");
      assert.equal(await panel.getAttribute("class"), mode);
      assert(await panel.evaluate(el => el.controls && !el.autoplay && el.paused));
      for (const asset of [await panel.getAttribute("poster"), await panel.locator("source").getAttribute("src")]) {
        assert((await page.request.head(new URL(asset, origin).href)).ok(), asset);
      }
      if (mode === "settle") continue;
      const { summary } = await (await page.request.get(mode === "motion" ? scores : holdout)).json();
      const caption = await toggle.innerText();
      for (const app of ["previous", "gpui"]) {
        const row = summary[app];
        assert.equal(row.all.count, 24);
        assert(caption.includes(row.all.center_mae_pt.toFixed(3)));
        assert(caption.includes(row.all.span_mae_pt.toFixed(3)));
        assert(caption.includes(row.delays[mode === "motion" ? "150" : "120"].center_mae_pt.toFixed(3)));
      }
    }
    await switchStudy.locator('input[value="edge"]').check();
    assert.equal(await toggle.locator("video:visible").count(), 0);
    assert.equal(await toggle.locator("img:visible").count(), 3);
    for (const img of await toggle.locator("img").all()) await img.evaluate(el => el.decode());
    const colors = await (await page.request.get(rimURL)).json();
    assert((await toggle.innerText()).includes(colors[appearance].plum.gpui.reflection.toFixed(2)));
    await switchStudy.locator('input[value="settle"]').check();
    assert(await toggle.locator("video.settle").isVisible());
    assert((await (await page.request.get(example)).text()).includes("GlassSwitch::new"));
    const releases = page.locator("#switch-release");
    for (const gesture of ["late-left", "restored", "lift", "startup"]) {
      await releases.locator(`input[value="${gesture}"]`).check();
      const panel = releases.locator("figure:visible");
      assert.equal(await panel.count(), 1);
      assert.equal(await panel.getAttribute("class"), "capture-" + appearance);
      const movie = panel.locator("video");
      assert(await movie.evaluate(el => el.controls && el.paused && !el.autoplay));
      for (const asset of [await movie.getAttribute("poster"), await movie.locator("source").getAttribute("src")]) {
        assert((await page.request.head(new URL(asset, origin).href)).ok(), asset);
      }
      const [mac, linux] = await panel.locator("a").evaluateAll(links => links.map(a => a.href));
      const data = (await (await page.request.get(mac)).json())[appearance];
      if (gesture === "startup") {
        const { first, previous_exact_held_ms: previous, previous_core_gone_ms: fade } = data.immediate["x11-2"];
        assert(first.exact_held_ms[1] < previous[0]);
        const caption = await panel.innerText();
        for (const ms of [first.core_gone_ms[1], first.exact_held_ms[1], previous[1], fade[1]]) {
          assert(caption.includes(Math.round(ms) + " ms"));
        }
        for (const row of Object.values(data.startup)) {
          assert(row.reused && row.first.intermediate_deciles >= 2);
        }
        continue;
      }
      if (gesture === "lift") {
        const before = data.cold["x11-2"].first.core_gone_ms[1];
        const after = data.prepared["x11-2"].first.core_gone_ms[1];
        assert(before > after);
        assert.equal(Object.keys(data.early).length, 4);
        const caption = await panel.innerText();
        for (const ms of [before, after]) assert(caption.includes(Math.round(ms) + " ms"));
        continue;
      }
      assert.equal(data.gpui.matched, data.cases);
      assert.notEqual(data.before.releases[gesture], data.swiftui.releases[gesture]);
      assert((await panel.innerText()).includes(`${data.before.matched} of ${data.cases}`));
      const travel = await (await page.request.get(linux)).json();
      assert.equal(travel.appearance, appearance);
      assert.equal(Object.keys(travel.windows).length, 4);
    }
    const reversal = turns.locator(`.capture-${appearance}`);
    assert.equal(await turns.locator("video:visible").count(), 1);
    const replay = reversal.locator("video");
    assert(await replay.isVisible() && await replay.evaluate(el => el.controls && !el.autoplay && el.paused));
    for (const asset of [await replay.getAttribute("poster"), await replay.locator("source").getAttribute("src")]) {
      assert((await page.request.head(new URL(asset, origin).href)).ok(), asset);
    }
    const [turnURL, repeatURL] = await reversal.locator("a").evaluateAll(links => links.map(a => a.href));
    const turnsData = (await (await page.request.get(turnURL)).json())[appearance];
    const repeat = (await (await page.request.get(repeatURL)).json())[appearance];
    assert.equal(repeat.standard.gpui.changes, 2);
    for (const entry of [turnsData.standard, turnsData.reduced]) {
      assert((await reversal.innerText()).includes(entry.gpui.center_mae_pt.toFixed(2)));
      assert.equal(entry.gpui.changes, entry.swiftui.changes);
    }
    assert(turnsData.reduced.gpui.min_white_width_pt >= 31);
    assert(turnsData.reduced.gpui.center_mae_pt < turnsData.reduced.previous.center_mae_pt);
    const layout = page.locator(`#toolbar-layouts .capture-${appearance}`);
    const links = await layout.locator("figcaption a").evaluateAll(items => items.map(a => a.href));
    assert.equal(links.length, 3);
    const row = await page.request.get(links[0]);
    assert(row.ok() && row.headers()["content-type"].startsWith("image/png"));
    for (const [index, axis] of ["vertical", "horizontal"].entries()) {
      const report = await (await page.request.get(links[index + 1])).json();
      assert.equal(report.axis, axis);
      assert(Math.max(...report[appearance].max_error_pt_by_row) <= 2);
    }
    const contour = page.locator(`#toolbar-contours .capture-${appearance}`);
    const report = await (await page.request.get(new URL(await contour.locator("figcaption a").getAttribute("href"), origin).href)).json();
    const { before, after } = report.mixed[appearance];
    assert(after.profile_mae_pt < before.profile_mae_pt);
    assert((await contour.innerText()).includes(after.profile_mae_pt.toFixed(2)));
    const rim = page.locator(`#toolbar-rim .capture-${appearance}`);
    const detail = rim.locator("picture img");
    await detail.scrollIntoViewIfNeeded();
    await page.waitForFunction(el => el.complete && el.naturalWidth > 0, await detail.elementHandle());
    await detail.evaluate(img => img.decode());
    assert.equal(await detail.evaluate(img => img.naturalWidth), 336);
    assert.notEqual(await detail.evaluate(img => img.currentSrc), await rim.locator("a").first().evaluate(a => a.href));
    const measurements = await (await page.request.get(await rim.locator("figcaption a").evaluate(el => el.href))).json();
    for (const mode of ["mixed", "vertical"]) {
      const result = measurements[mode][appearance];
      for (const score of Object.values(result.apart)) assert(score.after < score.before);
      assert.equal(result.apart.rim.pixels, 21456);
      assert.equal(Object.keys(result.linux_side_drop_rgb).length, 4);
      if (mode === "mixed") assert((await rim.innerText()).includes(result.apart.rim.after.toFixed(2)));
    }
    const overlap = page.locator(`#toolbar-overlap .capture-${appearance}`);
    const [stack, horizontal, vertical] = await overlap.locator("figcaption a").evaluateAll(items => items.map(a => a.href));
    const column = await page.request.get(stack);
    assert(column.ok() && column.headers()["content-type"].startsWith("image/png"));
    for (const [axis, url] of Object.entries({ horizontal, vertical })) {
      const data = await (await page.request.get(url)).json();
      assert.equal(data.axis, axis);
      const sample = data[appearance];
      assert.equal(sample.cross_sections, 5760);
      assert(sample.profile_mae_pt < 0.6);
      assert.deepEqual(sample.gpui.click_counts, sample.swiftui.click_counts);
      assert.equal(sample.gpui.click_counts.length, 15);
      assert.deepEqual(sample.gpui.click_counts.slice(-3), [[2, 4, 3], [2, 4, 4], [2, 5, 4]]);
    }
    const motion = page.locator(`#toolbar-groups .capture-${appearance} video`);
    const reduced = page.locator(`#toolbar-groups .capture-${appearance}`).getByText("Check macOS Reduce Motion");
    const recording = (await (await page.request.get(await reduced.evaluate(el => el.href))).json())[appearance];
    assert.equal(recording.reduced_by, "system");
    for (const app of [recording.swiftui, recording.gpui]) {
      assert.equal(app.intermediate_frames, 0);
      assert.deepEqual(app.presented_gaps_pt, [4, 32, 4, 32]);
    }
    assert(await motion.isVisible());
    assert(await motion.evaluate(el => el.controls && !el.autoplay && el.paused));
    for (const asset of [await motion.getAttribute("poster"), await motion.locator("source").getAttribute("src")]) {
      assert((await page.request.head(new URL(asset, origin).href)).ok(), asset);
    }
    for (const study of studies) {
      const image = study.locator(`.capture-${appearance} img:visible`);
      assert(await image.isVisible());
      await image.scrollIntoViewIfNeeded();
      await page.waitForFunction(el => el.complete && el.naturalWidth > 0, await image.elementHandle());
      await image.evaluate(img => img.decode());
      assert.equal(await study.locator("figure:visible").count(), 1);
    }
    const lines = page.locator("#toolbar-lines");
    await lines.scrollIntoViewIfNeeded();
    const comparison = lines.locator("figure:visible");
    const images = comparison.locator("img");
    assert.equal(await images.count(), 2);
    await page.waitForFunction(el => [...el.querySelectorAll("img")].every(img => img.complete && img.naturalWidth > 0), await comparison.elementHandle());
    await images.evaluateAll(imgs => Promise.all(imgs.map(img => img.decode())));
    const data = (await (await page.request.get(await comparison.getByText("Check all four widths").evaluate(a => a.href))).json())[appearance];
    const widths = [...data.slate, ...data.sand];
    const mean = widths.reduce((sum, row) => sum + row.overlap.response.after, 0) / widths.length;
    assert((await comparison.innerText()).includes(mean.toFixed(2)));
    const narrow = lines.locator("input[value='1']");
    await narrow.check();
    await narrow.focus();
    for (let i = 0; i < 4; i++) {
      if (i) await page.keyboard.press("ArrowRight");
      const offsets = await images.evaluateAll(imgs => imgs.map(img => {
        const frame = img.parentElement.getBoundingClientRect();
        return (frame.top-img.getBoundingClientRect().top)/frame.height;
      }));
      assert(offsets.every(v => Math.abs(v-i) < .01));
    }
    const field = page.locator(`#toolbar-field .capture-${appearance}`);
    assert.equal(await field.locator("img").evaluate(el => el.naturalWidth), 416);
    assert.equal(await field.locator("video:visible").getAttribute("width"), "336");
    const [liveUrl, fieldUrl, shiftUrl] = await field.locator(".content-clip a, figcaption a").evaluateAll(links => links.map(a => a.href));
    const live = (await (await page.request.get(liveUrl)).json())[appearance];
    assert(live.face < live.previous_step);
    assert((await field.innerText()).includes(live.face.toFixed(2)));
    const photos = (await (await page.request.get(fieldUrl)).json())[appearance];
    const runs = [...photos.chelsea, ...photos.rocket];
    assert.equal(runs.length, 6);
    assert(runs.every(r => r.bare === 0 && r.rim_correlation > .5));
    const average = runs.reduce((sum, r) => sum + r.after.overlap, 0) / runs.length;
    assert((await field.innerText()).includes(average.toFixed(2)));
    const shift = (await (await page.request.get(shiftUrl)).json()).dark;
    assert(shift["left-right-shift"].after < shift["left-right-shift"].before);
    const content = page.locator(`#toolbar-content .capture-${appearance}`);
    assert.equal(await content.locator("video:visible").count(), 2);
    for (const scene of ["text", "photo"]) {
      const clip = content.locator(".content-clip").filter({ hasText: `View ${scene} measurements` });
      const video = clip.locator("video:visible");
      assert.equal(await video.getAttribute("width"), "336");
      assert(await video.evaluate(v => v.controls && !v.autoplay && v.paused));
      for (const url of await video.evaluate(v => [v.poster, v.querySelector("source").src])) {
        assert((await page.request.head(url)).ok());
      }
      const data = await (await page.request.get(await clip.locator("a").evaluate(el => el.href))).json();
      assert.equal(data.scene, scene);
      const score = data[appearance];
      assert(score.after_mae.face < score.before_mae.face);
      assert((await clip.innerText()).includes(score.after_mae.face.toFixed(2)));
    }
    const layers = await (await page.request.get(await content.locator("figcaption a").evaluate(el => el.href))).json();
    assert(layers[appearance].shifted.rim_correlation > .65);
    const scroll = page.locator(`#toolbar-refraction .capture-${appearance}`);
    assert.equal(await scroll.locator("img").evaluate(el => el.naturalWidth), 488);
    const film = scroll.locator("video");
    assert(await film.evaluate(el => el.controls && !el.autoplay && el.paused));
    for (const url of await film.evaluate(el => [el.poster, el.querySelector("source").src])) {
      assert((await page.request.head(url)).ok());
    }
    const [timing, rowUrl, columnUrl] = await scroll.locator("figcaption a").evaluateAll(nodes => nodes.map(a => a.href));
    const run = (await (await page.request.get(timing)).json())[appearance];
    assert((await scroll.innerText()).includes(String(run.matched_steps)));
    assert(run.face_rgb_mae < run.previous_step_rgb_mae);
    for (const [axis, url] of Object.entries({ horizontal: rowUrl, vertical: columnUrl })) {
      const measurement = await (await page.request.get(url)).json();
      assert.equal(measurement.axis, axis);
      assert(measurement[appearance].bend_mae_pt.after < 1);
    }
  }
}

async function checkShowcase(page) {
  await page.goto(origin);
  await page.locator('main a[href="/showcase/"]').click();
  await page.waitForURL("**/showcase/");
  for (const theme of ["light", "dark"]) {
    await page.locator(`input[name=appearance][value=${theme}]`).check();
    for (const feature of await page.locator(".highlight").all()) {
      const video = feature.locator("video:visible");
      assert.equal(await video.count(), 1);
      assert(await video.evaluate(el => !el.autoplay && el.paused && el.getAttribute("aria-label").includes("GPUI")));
      assert.equal(await feature.locator("a").getAttribute("href"), "/showcase/studies/#" + await feature.locator("h2").getAttribute("id"));
      for (const url of await video.evaluate(v => [v.poster, v.querySelector("source").src])) {
        assert((await page.request.head(url)).ok());
      }
    }
  }
  const player = page.locator(".highlight").first();
  const clip = player.locator("video:visible");
  const play = player.locator("button");
  if (await clip.evaluate(v => v.canPlayType('video/mp4; codecs="avc1.42E01E"'))) {
    await play.focus();
    await page.keyboard.press("Enter");
    await page.waitForFunction(v => v.currentTime > 0 && v.controls && !v.paused, await clip.elementHandle());
    assert.equal(await play.innerText(), "Pause");
    await page.keyboard.press("Space");
    await page.waitForFunction(v => v.paused, await clip.elementHandle());
    await play.click();
    await page.waitForFunction(v => !v.paused, await clip.elementHandle());
    await page.locator('input[name=appearance][value=light]').check();
    await page.waitForFunction(() => [...document.querySelectorAll("video")].every(v => v.paused));
    assert.equal(await play.innerText(), "Play");
  }
  await page.locator(".highlight a").first().click();
  await page.waitForURL("**/showcase/studies/#toolbar-groups");
  assert(await page.locator("#toolbar-groups video:visible").isVisible());
  await page.goto(new URL("/#button-pacing", origin).href);
  await page.waitForURL("**/showcase/studies/#button-pacing");
}

for (const engine of [chromium, webkit, firefox]) {
  const browser = await engine.launch({ timeout: 25000 });
  try {
    const page = await browser.newPage({ reducedMotion: "reduce" });
    page.setDefaultTimeout(10000);
    const errors = [];
    page.on("pageerror", error => errors.push(error.message));
    for (const theme of ["light", "dark"]) {
      await page.emulateMedia({ colorScheme: theme });
      for (const [width, textSize] of [[1440, 16], [390, 16], [320, 32]]) {
        for (const route of pages) await checkShell(page, route, width, textSize);
      }
    }
    await checkPreviewFilm(page);
    await page.setViewportSize({ width: 375, height: 812 });
    for (const id of ["#toolbar-layouts", "#toolbar-overlap", "#nested-sheets", "#sheet-recovery", "#button-sizes", "#button-tones", "#button-detail", "#button-scroll", "#button-validation", "#button-contrast", "#button-input", "#button-stripes", "#button-focus", "#button-recovery", "#button-traversal", "#button-edges"]) {
      await page.goto(new URL("/showcase/studies/" + id, origin).href);
      const study = page.locator(id);
      await study.locator("figure:visible :is(img, video)").waitFor();
      assert(await study.evaluate(el => el.scrollWidth <= el.clientWidth + 1));
      const links = study.locator("figure:visible figcaption a");
      assert.equal(await links.count(), ["#button-stripes", "#button-input"].includes(id) ? 4 : 3, id);
      assert(await links.evaluateAll(items => items.every(link => link.getBoundingClientRect().height >= 44)), id);
    }
    const missing = await page.goto(new URL("/missing-glass-example/", origin).href);
    assert.equal(missing.status(), 404);
    assert.equal(await page.locator('meta[name="robots"]').getAttribute("content"), "noindex");
    assert.equal(await page.locator('link[rel="canonical"]').count(), 0);
    assert.equal(await page.locator("main h1").innerText(), "Page not found");
    assert.equal(await page.locator("main .air-button--primary").getAttribute("href"), "/");
    await checkComponents(page);
    await checkLibrarySpeech(page);
    await checkDisplayStep(page);
    await checkAdaptiveRedraws(page);
    await checkInputPairs(page);
    await checkPulses(page);
    await checkRestart(page);
    await checkPacing(page);
    await checkMaterials(page);
    await checkShowcase(page);
    await checkCaptures(page);
    const fallback = await browser.newPage({ viewport: { width: 390, height: 844 }, javaScriptEnabled: false, hasTouch: true });
    await fallback.goto(origin);
    assert(await fallback.locator(".air-segment").evaluateAll(labels =>
      labels.every(label => label.getBoundingClientRect().height >= 44)));
    await fallback.locator(".mobile-nav summary").click();
    assert(await fallback.locator(".mobile-nav a").first().isVisible());
    await fallback.locator('input[name=material][value="50"]').check();
    await fallback.locator('input[name=appearance][value="dark"]').check();
    assert(await fallback.locator(".regular img.capture-dark").isVisible());
    assert(!(await fallback.locator("#split").isVisible()));
    await fallback.locator('main a[href="/showcase/"]').click();
    await fallback.waitForURL("**/showcase/");
    assert.equal(await fallback.locator(".highlight video[controls]:visible").count(), 4);
    await fallback.locator('main a[href="/showcase/studies/"]').click();
    await fallback.waitForURL("**/showcase/studies/");
    await fallback.locator('input[name=appearance][value="dark"]').check();
    await fallback.locator('input[name=library-speech][value=button]').check();
    assert.equal(await fallback.locator('#library-speech [data-speech=button] audio[controls]:visible').count(), 2);
    const bitmap = fallback.locator("#bitmap-images");
    await bitmap.locator('input[value="overflow"]').check();
    assert.equal(await bitmap.locator('figure.capture-dark .bitmap-crop[data-bitmap="overflow"]:visible').count(), 3);
    await bitmap.locator('input[value="Windows"]').check();
    await bitmap.locator('input[value="win-glass"]').check();
    assert.equal(await bitmap.locator(".windows-drawing figure:visible img:visible").count(), 2);
    await bitmap.locator('input[value="Mac and Linux"]').check();
    await fallback.locator('input[name=display-app][value=updates-direct]').check();
    await fallback.locator('input[name=display-frame][value=Before]').check();
    assert.equal(await fallback.locator("#display-step figure:visible").count(), 1);
    assert(await fallback.locator('#display-step [data-rate="60"][data-app=updates-direct] .capture-dark').isVisible());
    await fallback.locator('input[name=pair-stream][value=single]').check();
    assert.equal(await fallback.locator("#input-pairs .pair-count:visible").count(), 8);
    await fallback.locator('input[name=pair-stream][value=dual]').check();
    assert.equal(await fallback.locator("#input-pairs .pair-count:visible").count(), 12);
    await fallback.locator('input[name=pair-rate][value="120"]').check();
    await fallback.locator('input[name=pair-mode][value=even]').check();
    assert.equal(await fallback.locator("#input-pairs figure:visible").count(), 1);
    assert(await fallback.locator('#input-pairs [data-pair-stream=dual][data-pair-rate="120"][data-pair-mode=even] .capture-dark').isVisible());
    await fallback.locator('input[name=adaptive-order][value=original]').check();
    await fallback.locator('input[name=adaptive-rate][value="120"]').check();
    await fallback.locator('input[name=adaptive-phase][value=return]').check();
    assert.equal(await fallback.locator("#adaptive-redraws figure:visible").count(), 1);
    assert(await fallback.locator('#adaptive-redraws [data-order=original][data-rate="120"][data-phase=return] .capture-dark').isVisible());
    await fallback.locator('input[name=pulse-rate][value="120"]').check();
    await fallback.locator('input[name=pulse-gap][value="25"]').check();
    assert.equal(await fallback.locator("#wheel-pulses figure:visible").count(), 1);
    assert(await fallback.locator('#wheel-pulses [data-rate="120"][data-gap="25"] .capture-dark').isVisible());
    await fallback.locator('input[name=restart-rate][value="60"]').check();
    await fallback.locator('input[name=restart-policy][value=updates]').check();
    assert(await fallback.locator('#scroll-restart [data-rate="60"][data-policy=updates] .capture-dark').isVisible());
    assert.equal(await fallback.locator("#scroll-restart figure:visible").count(), 1);
    await fallback.locator('input[name=pacing-rate][value="120"]').check();
    await fallback.locator('input[name=pacing-order][value=reverse]').check();
    assert(await fallback.locator('#button-pacing [data-order=reverse][data-rate="120"] .capture-dark').isVisible());
    assert.equal(await fallback.locator("#button-pacing figure:visible").count(), 1);
    assert.deepEqual(errors, []);
    console.log(engine.name() + " passed the layout, keyboard, capture and no-script checks.");
  } finally {
    await browser.close();
  }
}

async function checkClip(page, study, appearance) {
  const interrupted = study.locator(`.capture-${appearance}`);
  const clip = interrupted.locator("video");
  assert.equal(await study.locator("video:visible").count(), 1);
  assert(await clip.isVisible() && await clip.evaluate(el => el.controls && !el.autoplay && el.paused));
  for (const asset of [await clip.getAttribute("poster"), await clip.locator("source").getAttribute("src")]) {
    assert((await page.request.head(new URL(asset, origin).href)).ok(), asset);
  }
  return interrupted;
}

async function checkChildTurns(page, study, appearance) {
  const figure = await checkClip(page, study, appearance);
  const [report, verifier] = await figure.locator("a").evaluateAll(links => links.map(a => a.href));
  const { standard, reduced } = (await (await page.request.get(report)).json())[appearance];
  for (const run of [standard, reduced]) {
    assert.deepEqual(Object.keys(run.stops), ["early", "rapid", "early-late", "rapid-late"]);
    assert.equal(run.checkpoints, 11);
    assert.deepEqual(run.counts, { opens: 1, reviews: 6, declined: 5, applied: 1, cancelled: 1, places: 0, layers: 0 });
  }
  assert.equal(reduced.travel_mae_pt, 0);
  assert(standard.ring_error_ms < standard.previous.ring_error_ms);
  const caption = await figure.innerText();
  assert(caption.includes(standard.previous.ring_error_ms.toFixed(1)));
  assert(caption.includes(standard.previous.travel_mae_pt.toFixed(2)));
  assert(caption.includes(standard.ring_error_ms.toFixed(1)));
  assert(caption.includes(standard.travel_mae_pt.toFixed(2)));
  assert((await (await page.request.get(verifier)).text()).includes("def check_turn"));
}

async function checkNestedMotion(page, study, appearance) {
  const figure = await checkClip(page, study, appearance);
  const [report, code] = await figure.locator("a").evaluateAll(links => links.map(a => a.href));
  const { standard, reduced } = (await (await page.request.get(report)).json())[appearance];
  assert.equal(Object.keys(standard.stops).length, 4);
  assert(standard.ring_error_ms < standard.previous.ring_error_ms);
  assert(standard.parent_ink_mae < standard.previous.parent_ink_mae);
  assert.equal(reduced.travel_mae_pt, 0);
  const caption = await figure.innerText();
  assert(caption.includes(standard.travel_mae_pt.toFixed(2)));
  assert(caption.includes(reduced.ring_error_ms.toFixed(0)));
  assert((await (await page.request.get(code)).text()).includes("sample_nested"));
}

async function checkInterruptions(page, study, appearance) {
  const interrupted = await checkClip(page, study, appearance);
  const [report, code] = await interrupted.locator("a").evaluateAll(links => links.map(a => a.href));
  const events = (await (await page.request.get(report)).json())[appearance];
  assert.equal(events.checkpoints, 8);
  for (const app of ["swiftui", "gpui"]) {
    assert.equal(events[app].layers_actions, 1);
    assert((await interrupted.innerText()).includes(events[app].restore.focus_ms.toFixed(0)));
  }
  assert((await (await page.request.get(code)).text()).includes("ReopenSheet"));
}
