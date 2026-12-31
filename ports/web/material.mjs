// Keep the standard background materials independent of Liquid Glass strength.
// Each row holds the SwiftUI solid face, primary and secondary ink, then
// Glassloom's live tint opacity. Blur is in logical pixels (material.rs).
export const thicknesses = Object.freeze(["ultraThin", "thin", "regular", "thick", "ultraThick"]);
// A wider minimum span attenuates moving bars under the thin plates.
const blur = [12.25, 12.375, 12.5, 13, 13.5];
// Match GlassMaterialThickness.live_ink. Thin plates need more contrast.
const darkPrimary = [.92, .90, .90, .90, .90];
const darkSecondary = [.82, .79, .76, .69, .64];
const lightSecondary = [.70, .66, .63, .60, .58];
const lightRows = [
  [222, 67, 95, .77], [228, 69, 101, .81], [234, 71, 107, .85],
  [240, 72, 113, .89], [246, 74, 119, .932],
];
const darkRows = [
  [32, 232, 156, .79], [38, 233, 162, .82], [44, 233, 168, .85],
  [50, 234, 174, .89], [56, 235, 180, .93],
];

// A SwiftUI standard material with increased contrast stops sampling
// the backdrop. Keep all five tones and both foreground levels distinct.
const highLight = [
  [210, 0, 51], [220, 0, 54], [230, 0, 56], [240, 0, 58], [250, 0, 61],
];
const highDark = [
  [0, 255, 178], [10, 255, 181], [20, 255, 184], [30, 255, 187], [40, 255, 190],
];

function indexOf(thickness) {
  const index = thicknesses.indexOf(thickness);
  if (index < 0) throw new RangeError("Unknown standard material thickness");
  return index;
}

// Maximum neutral distance from black (dark) or white (light) for both
// live ink roles at 4.5:1, including rounding. Match material.rs.
const darkRange = [99, 96, 92, 83, 75];
const lightRange = [104, 91, 79, 61, 45];
const protectedSolidInk = [95, 101, 104, 108, 112];

export function standardFinish({thickness, blurScale = 1, tintScale = 1, brightness = 0, saturation = 1.3, protectText = false},
  dark, contrast) {
  const index = indexOf(thickness);
  if (![blurScale, tintScale, saturation].every(n => Number.isFinite(n) && n >= 0 && n <= 2)
      || !Number.isFinite(brightness) || Math.abs(brightness) > 64) {
    throw new RangeError("Invalid standard material profile");
  }
  if (contrast) {
    const face = (dark ? highDark : highLight)[index][0];
    return {blur: 0, tint: 1, tone: face / 255, saturation: 1};
  }
  const opacity = (dark ? darkRows : lightRows)[index][3] * tintScale;
  const tone = (dark ? [86, 77, 69, 60, 54] : [180, 193, 205, 215, 223])[index] + brightness;
  const finish = {blur: blur[index] * blurScale, tint: Math.min(1, opacity),
    tone: Math.max(0, Math.min(255, tone)) / 255,
    saturation: Math.min(2 - (2 - saturation) * (.15 / .7), saturation * (1.85 / 1.3))};
  if (protectText === true) {
    // Match material.rs. Keep the neutral span and the saturated
    // backdrop variance within the two ink roles' contrast bounds.
    const limit = (dark ? darkRange : lightRange)[index] / 255;
    const weight = 1 - finish.tint;
    const span = weight + finish.tint * (dark ? finish.tone : 1 - finish.tone);
    const s = Math.max(1, finish.saturation);
    const spread = dark ? Math.max(s, .75 * s * s) : s;
    if (span > limit || weight * spread > limit) {
      const live = Math.min(span > limit ? weight * (limit / span) : weight, limit / spread);
      finish.tint = 1 - live;
      const distance = Math.max(0, Math.min(1, (Math.min(span, limit) - live) / finish.tint));
      finish.tone = dark ? distance : 1 - distance;
    }
  }
  return finish;
}

const gray = (v, alpha = 1) => `rgb(${v} ${v} ${v} / ${alpha})`;

// A replacement and its predecessor can alternate on one DOM element.
// Only the last writer can reuse its cached palette.
const writers = new WeakMap();

// Use opaque colors until the first successful submit, and whenever a GPU
// disappears. DOM ink must change in the same frame as the canvas visibility.
export function materialPaint(target, thickness) {
  const index = indexOf(thickness);
  let previous;
  return function paint({live, dark, contrast}, protectText = false) {
    const protectSolid = protectText === true && !live && !dark && !contrast;
    const state = Number(live) + 2 * Number(dark) + 4 * Number(contrast) + 8 * Number(protectSolid);
    if (previous === state && writers.get(target) === paint) return;
    writers.set(target, paint);
    previous = state;
    const rows = contrast ? (dark ? highDark : highLight) : (dark ? darkRows : lightRows);
    const [face, primary, secondary] = rows[index];
    const ink = dark ? 255 : 0;
    target.style.setProperty("--gl-material-face", live ? "transparent" : gray(face));
    target.style.setProperty("--gl-material-primary", live && !contrast ? gray(ink, dark ? darkPrimary[index] : .72) : gray(primary));
    target.style.setProperty("--gl-material-secondary",
      live && !contrast ? gray(ink, dark ? darkSecondary[index] : lightSecondary[index]) :
        gray(protectSolid ? protectedSolidInk[index] : secondary));
  };
}
