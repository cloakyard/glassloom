import {glassParameters} from "./parameters.mjs";

const single = "glassloom-calibration-v1";
const paired = "glassloom-calibration-v2";
const keys = Object.keys(glassParameters);
const defaults = Object.freeze(Object.fromEntries(keys.map(key => [key, Math.fround(glassParameters[key].initial)])));
const appearances = ["light", "dark"];

function validate(key, value) {
  if (!Object.hasOwn(glassParameters, key)) throw new RangeError("Unknown parameter " + key);
  const {min, max} = glassParameters[key];
  if (!Number.isFinite(value) || Math.fround(value) < min || Math.fround(value) > max) {
    throw new RangeError(`${key} must be between ${min} and ${max}`);
  }
  return Math.fround(value);
}

// Use the shortest significant digits that reproduce the native f32.
function format(value) {
  for (let digits = 1; digits <= 9; digits++) {
    const candidate = Number(value.toPrecision(digits));
    if (Math.fround(candidate) === value) return String(candidate);
  }
  return String(value);
}

export class GlassProfiles {
  #values = {light: defaults, dark: defaults};
  #listeners = new Set();

  static parse(text) {
    const lines = text.split(/\r?\n/);
    const header = lines.shift();
    if (header !== single && header !== paired) throw new SyntaxError("Unknown Glassloom profile format");
    if (lines.at(-1) === "") lines.pop();
    const deltas = {light: Object.create(null), dark: Object.create(null)};
    for (const line of lines) {
      const match = line.match(/^([a-z.]+)=([+-]?(?:\d+\.?\d*|\.\d+)(?:[eE][+-]?\d+)?)$/);
      if (!match) throw new SyntaxError("Invalid setting " + line);
      let key = match[1];
      const scope = header === paired && appearances.find(name => key.startsWith(name + "."));
      if (scope) key = key.slice(scope.length + 1);
      const value = validate(key, Number(match[2]));
      for (const name of scope ? [scope] : appearances) {
        if (Object.hasOwn(deltas[name], key)) throw new SyntaxError("Duplicate parameter " + key);
        deltas[name][key] = value;
      }
    }
    const pair = new GlassProfiles();
    for (const name of appearances) pair.#values[name] = Object.freeze({...defaults, ...deltas[name]});
    return pair;
  }

  forAppearance(dark) {
    return this.#values[dark ? "dark" : "light"];
  }

  set(key, value, scope = "both") {
    value = validate(key, value);
    if (scope !== "both" && !appearances.includes(scope)) throw new RangeError("Unknown appearance");
    const next = {...this.#values};
    for (const name of scope === "both" ? appearances : [scope]) {
      next[name] = Object.freeze({...next[name], [key]: value});
    }
    this.#apply(next);
  }

  // Parse the entire file before changing either profile or scheduling paint.
  load(text) {
    this.#apply(GlassProfiles.parse(text).#values);
  }

  reset() {
    this.#apply({light: defaults, dark: defaults});
  }

  #apply(next) {
    if (!appearances.some(name => keys.some(key => this.#values[name][key] !== next[name][key]))) return;
    this.#values = next;
    for (const change of this.#listeners) change();
  }

  subscribe(change) {
    this.#listeners.add(change);
    return () => this.#listeners.delete(change);
  }

  toString() {
    const {light, dark} = this.#values;
    const lines = [keys.every(key => light[key] === dark[key]) ? single : paired];
    for (const key of keys) {
      if (light[key] === dark[key]) lines.push(key + "=" + format(light[key]));
      else lines.push("light." + key + "=" + format(light[key]), "dark." + key + "=" + format(dark[key]));
    }
    return lines.join("\n") + "\n";
  }
}

// Keep the material curve and role adjustments in calibration.rs order.
// Geometry and animation remain with the host, just as they do in GPUI.
export function resolveLens({profiles, dark, active = true, role = "surface", group, strength,
  lift = 0, pressed = false, adjustInactive = true, refracts = true, width, height}) {
  const p = profiles?.forAppearance(dark) ?? defaults;
  const button = role === "button";
  const sheet = role === "pull-sheet";
  if (!["surface", "button", "menu", "slider", "switch", "pull-sheet"].includes(role) || (group && role !== "surface")) {
    throw new RangeError("Invalid glass role");
  }
  if (!Number.isFinite(lift) || lift < 0 || lift > 1) throw new RangeError("Invalid glass lift");
  const chosen = strength ?? (button ? (dark ? p["button.dark.strength"] : p["button.light.strength"]) : sheet ? 0 : .5);
  if (sheet && chosen !== 0) throw new RangeError("Pull sheets require Clear strength");
  if (!Number.isFinite(chosen)) throw new RangeError("Invalid glass strength");
  const s = Math.max(0, Math.min(1, chosen));
  // Use fixed keys on the live profile. These reads run for each lens,
  // including every moving frame and every caller-supplied appearance.
  const clear = active ? p["frost.active.clear"] : p["frost.inactive.clear"];
  const regular = active ? p["frost.active.regular"] : p["frost.inactive.regular"];
  const frosted = active ? p["frost.active.frosted"] : p["frost.inactive.frosted"];
  const frost = s <= .5 ? clear + (regular - clear) * s * 2 : regular + (frosted - regular) * (s * 2 - 1);
  const menu = role === "menu";
  const scale = (key, groupKey) => {
    const base = p[key];
    if (!group || !active) return base;
    const {min, max} = glassParameters[key];
    return Math.max(min, Math.min(max, base * p[groupKey]));
  };
  const sheetDepth = sheet && active && refracts && p["refraction.scale"] > 0
    ? Math.min(p["sheet.depth"], width / 16, height / 4) : 0;
  let bend = sheet ? sheetDepth : p["surface.refraction"];
  if (!refracts) bend = 0;
  else if (!active) bend = role === "surface" && !group ? bend * p["inactive.refraction.scale"] / (1 + s) : 0;
  else if (group) bend *= p["group.refraction.scale"];
  else if (role === "slider") bend = -p["slider.refraction"] * lift;
  else if (role === "switch") bend = -p["switch.refraction"] * lift;
  bend *= p["refraction.scale"] * (menu ? p["menu.refraction.scale"] : 1);
  if (!active) bend = Math.min(bend, Math.min(width, height) * .625);
  let brightness = p.brightness;
  if (button && pressed) brightness += dark ? p["button.dark.press"] : p["button.light.press"];
  if (button && !active && adjustInactive) brightness += p["button.inactive.brightness"];
  if (menu) brightness += dark ? p["menu.dark.brightness"] : p["menu.light.brightness"];
  if (role === "slider" && active && !dark) brightness += Math.max(0, 1 - 2 * s) * p["slider.light.clear.brightness"];
  return {s, bend, button, sheetDepth, brightness: brightness / 255,
    dispersion: sheet ? p["sheet.dispersion"] : group ? 0 : role==="slider" || role==="switch"
      ? p["lift.dispersion"] * lift : p["surface.dispersion"],
    frost: sheetDepth ? 0 : frost * scale("frost.scale", "group.frost.scale") * (menu ? p["menu.frost.scale"] : 1),
    saturation: Math.min(2, scale("saturation", "group.saturation.scale") * (menu ? p["menu.saturation.scale"] : 1)),
    rim: scale("rim.width.scale", "group.rim.width.scale"),
    highlight: scale("highlight.scale", "group.highlight.scale"),
    halo: scale("halo.scale", "group.halo.scale"),
    falloff: p["group.edge.falloff"], filter: p["group.edge.filter"],
    diffusion: p["group.edge.diffusion"], shadow: p["group.shadow"]};
}
