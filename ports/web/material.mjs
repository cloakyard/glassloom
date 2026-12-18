// Keep the standard background materials independent of Liquid Glass strength.
// Each row holds the SwiftUI solid face, primary and secondary ink, then
// Glassloom's live tint opacity. Blur is in logical pixels (material.rs).
export const thicknesses = Object.freeze(["ultraThin", "thin", "regular", "thick", "ultraThick"]);
const blur = [6, 8, 10, 13, 16];
const lightRows = [
  [222, 67, 95, .54], [228, 69, 101, .62], [234, 71, 107, .70],
  [240, 72, 113, .78], [246, 74, 119, .86],
];
const darkRows = [
  [32, 232, 156, .62], [38, 233, 162, .69], [44, 233, 168, .76],
  [50, 234, 174, .83], [56, 235, 180, .90],
];

function indexOf(thickness) {
  const index = thicknesses.indexOf(thickness);
  if (index < 0) throw new RangeError("Unknown standard material thickness");
  return index;
}

export function standardFinish({thickness, blurScale = 1, tintScale = 1, brightness = 0, saturation = 1.3},
  dark, contrast) {
  const index = indexOf(thickness);
  if (![blurScale, tintScale, saturation].every(n => Number.isFinite(n) && n >= 0 && n <= 2)
      || !Number.isFinite(brightness) || Math.abs(brightness) > 64) {
    throw new RangeError("Invalid standard material profile");
  }
  const opacity = (dark ? darkRows : lightRows)[index][3] * tintScale;
  // Higher contrast keeps a neutral backdrop even at the extremes of the host profile.
  const tone = contrast ? (dark ? 0 : 255) : (dark ? 24 : 252) + brightness;
  return {blur: blur[index] * blurScale, tint: Math.min(1, Math.max(contrast ? .84 : 0, opacity)),
    tone: Math.max(0, Math.min(255, tone)) / 255, saturation: contrast ? 1 : saturation};
}

const gray = (v, alpha = 1) => `rgb(${v} ${v} ${v} / ${alpha})`;

// Use opaque colors until the first successful submit, and whenever a GPU
// disappears. DOM ink must change in the same frame as the canvas visibility.
export function materialPaint(target, thickness) {
  const index = indexOf(thickness);
  let previous;
  return ({live, dark, contrast}) => {
    const state = Number(live) + 2 * Number(dark) + 4 * Number(contrast);
    if (previous === state) return;
    previous = state;
    const [face, primary, secondary] = (dark ? darkRows : lightRows)[index];
    const ink = dark ? 255 : contrast ? 0 : 16;
    target.style.setProperty("--gl-material-face", live ? "transparent" : gray(face));
    target.style.setProperty("--gl-material-primary", gray(live || contrast ? ink : primary));
    target.style.setProperty("--gl-material-secondary",
      contrast ? gray(ink) : live ? gray(ink, .76) : gray(secondary));
  };
}
