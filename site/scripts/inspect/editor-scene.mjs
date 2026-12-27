// Only the shipped Field Notes fixture. Never inspect title, note or photo data.
export const editorScenes = {
  "editor/title-size": {
    path: "/editor.html", name: "Title size px",
    source: "ports/web/example/editor.html#type", implementation: "ports/web/editor.mjs",
    scenarios: ["step-undo", "invalid-cancel"],
  },
};

export async function readyEditor(page) {
  // The initial "Solid" label also appears while the shader is loading.
  const result = await page.waitForFunction(() => {
    const output = document.querySelector("#panel output"), glass = document.querySelector("#glass");
    if (!output || !glass) return false;
    if (!glass.hidden && ["WebGPU", "WebGL 2"].includes(output.value)) return output.value;
    const opaque = document.querySelector("#solid")?.checked ||
      matchMedia("(prefers-reduced-transparency: reduce), (forced-colors: active)").matches;
    if (glass.hidden && output.value === "Solid" && (opaque || output.title)) return "Solid";
  });
  try {
    return await result.jsonValue();
  } finally {
    await result.dispose();
  }
}

export async function replayEditor(page, scene, scenario, onCheckpoint) {
  if (!scene.scenarios.includes(scenario)) throw new Error("Unknown editor scenario");
  const checks = [], observations = {checkpoints: []};
  const check = (name, actual, expected, pass = actual === expected) => checks.push({name, actual, expected, pass});
  const group = page.locator("#panel #type");
  const number = group.getByRole("spinbutton", {name: scene.name, exact: true});
  const slider = group.getByRole("slider", {name: "Title size (px)", exact: true});
  const undo = page.locator("#undo").and(page.getByRole("button", {name: "Undo size", exact: true}));
  for (const [key, locator] of Object.entries({
    title: page.locator("#title"), group: page.locator("#type"), number, slider, range: group.locator("input[type=range]"),
    undo: page.locator("#undo"), undoButton: undo,
    heading: page.locator("#page article h1"), feedback: group.getByRole("status", {includeHidden: true}),
  })) check("matches." + key, await locator.count(), 1);
  if (checks.some(c => !c.pass)) return {checks, observations};

  const keyboard = scenario === "invalid-cancel";
  if (keyboard) {
    // Natural tabbing can leave the error below a fixed footer. Scrolling the
    // group into view here would mask that regression.
    await page.locator("#title").focus();
    await page.keyboard.press("Tab");
    await page.keyboard.press("Tab");
  } else {
    await group.evaluate(el => el.scrollIntoView({block: "center", behavior: "instant"}));
  }
  const {x, y, width, height, hit, visible} = await number.evaluate(el => {
    const {x, y, width, height} = el.getBoundingClientRect();
    return {x, y, width, height, hit: document.elementFromPoint(x + width/2, y + height/2) === el,
      visible: el.checkVisibility({opacityProperty: true, visibilityProperty: true})};
  });
  observations.initialBounds = {x, y, width, height};
  check("layout.width", width, ">=44", width >= 44);
  check("layout.height", height, ">=44", height >= 44);
  check("layout.visible", visible, true);
  check("hit.center", hit, true);
  check("enabled", await number.isEditable(), true);

  async function sample(stage, value, {invalid = false, focused = true, canUndo = false} = {}) {
    // The hidden Preview tab still receives the committed title size on phones.
    const snapshot = () => number.evaluate(el => {
      const root = el.closest("#type"), range = root.querySelector("input[type=range]");
      const feedback = root.querySelector("[role=status]");
      const exposed = target => {
        const {x, y, width, height} = target.getBoundingClientRect();
        return target.checkVisibility({opacityProperty: true, visibilityProperty: true}) &&
          document.elementFromPoint(x + width/2, y + height/2) === target;
      };
      return {
        number: /^\d{2}$/.test(el.value) ? Number(el.value) : null, slider: range.valueAsNumber,
        preview: parseFloat(getComputedStyle(document.querySelector("#page article h1")).fontSize),
        semantics: el.getAttribute("aria-valuenow") === (el.validity.valid ? el.value : null) &&
          el.getAttribute("aria-valuetext") === el.value + (el.validity.valid ? " px" : "") &&
          range.getAttribute("aria-valuetext") === range.value + " px",
        error: el.getAttribute("aria-invalid") === "true", valid: el.validity.valid,
        fieldVisible: exposed(el), sliderVisible: exposed(range), message: feedback.textContent.length > 0 && exposed(feedback),
        focused: document.activeElement === el, canUndo: !document.querySelector("#undo").disabled,
      };
    });
    const state = await snapshot();
    observations.checkpoints.push({phase: stage, ...state});
    const expected = {
      number: invalid ? 61 : value, slider: value, preview: value, semantics: true,
      error: invalid, valid: !invalid, fieldVisible: true, message: invalid, focused, canUndo,
      ...(!keyboard || invalid ? {sliderVisible:true} : {}),
    };
    for (const [key, target] of Object.entries(expected)) check(stage + "." + key, state[key], target);
    await onCheckpoint?.(stage,state,snapshot);
  }
  await sample("initial", 36, {focused: keyboard});
  if (checks.some(c => !c.pass)) return {checks, observations};
  if (scenario === "step-undo") {
    await number.press("ArrowUp");
    await sample("step", 37, {canUndo: true});
    if (await undo.isEnabled()) {
      await undo.click();
      await sample("undo", 36, {focused: false});
    }
  } else {
    await page.keyboard.press("ControlOrMeta+a");
    await page.keyboard.type("61");
    await page.keyboard.press("Enter");
    await sample("rejected", 36, {invalid: true});
    await page.keyboard.press("Escape");
    await sample("cancel", 36);
  }
  observations.bounds = await number.boundingBox();
  return {checks, observations};
}
