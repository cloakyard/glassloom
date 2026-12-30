// Native inputs consumed by test-web.mjs and its per-demo replays.
// Keep the site build and the standalone package tests independent of these runs.
import {execFileSync} from "node:child_process";
import {fileURLToPath} from "node:url";

const paths = [
  "preferences-availability/mac/observations.json",
  "library-actions/windows/light/results.json",
  "navigation/results.json", "navigation/focus/keyboard-on/*/swiftui/*.json",
  "navigation/focus/keyboard-on/*/swiftui/states.txt", "navigation/*/swiftui/states.txt",
  "stacks/results.json", "atlas/mac/results.json", "links/navigation/results.json", "links/navigation/*/swiftui/*.json",
  "sidebar/results.json", "sidebar/*/swiftui/state.txt", "sidebar/scroll-215/light/swiftui/state.txt",
  "sheet/*/swiftui/events.json", "fields/*/swiftui/states.txt",
  "indicators/*/swiftui/input.json", "indicators/*/swiftui/ax-*.json",
  "palette/linux/wayland/*/1/tree.json", "palette/swiftui/*/*", "scroll-bars/swiftui/*/*",
  "almanac/mac/conditions.json", "almanac/mac/swiftui/*", "daybreak/mac/swiftui/*.png",
  "material/swiftui/*", "table/mac/*/swiftui/*",
  "apple-27/catalog/0.3/sequence/iPhone.json", "apple-27/catalog/0.3/sequence/iPad.json",
  "search/linux/light/x11-1/states.txt", "search/light/swiftui/states.txt",
  "adaptive-toolbar/search/linux/x11/1/tree.json", "adaptive-toolbar/edge/results.json",
  "adaptive-toolbar/resize/swiftui/*/resize.json", "adaptive-toolbar/direction/mac/light/direction/tree.json",
  "scroll-bars/linux/wayland/*/1/tree.json", "folio/mac/disk.tsv",
  "quill/mac/edits.tsv", "quill/mac/swiftui/conditions.json",
  "notebook/linux/x11/1/tree.json", "notebook/mac/results.json",
];
// Python graders compare rendered pixels and sometimes verify the original
// desktop run before using its SwiftUI measurements.
for (const name of ["shapes", "stacks", "forms", "gradients", "images", "adaptive", "paths", "collections", "splits"])
  paths.push(name + "/*/swiftui/*");
for (const name of ["collections", "splits"]) paths.push(name + "/*/gpui/*");
for (const name of ["library", "library-actions", "library-settings"])
  paths.push(name + "/*/swiftui/observations.json");
for (const name of ["studio", "dispatch", "lightbox", "postcard"])
  paths.push(name + "/mac/results.json", name + "/linux/x11/1/observations.json");
for (const name of ["lightbox", "postcard"]) paths.push(name + "/linux/x11/1/actions.tsv");

const inputs = paths.map(path => "evidence/interaction/" + path);
inputs.push("evidence/verification/material-contrast/swiftui/*-contrast-normal.png");
for (const state of ["normal", "shift", "tint", "gray", "tone", "sharp"])
  inputs.push("evidence/verification/material-contrast/mac/*/" + state + ".png");

const python = process.env.PYTHON || (process.platform === "win32" ? "python" : "python3");
const restore = fileURLToPath(new URL("../../scripts/restore-study.py", import.meta.url));
execFileSync(python, [restore, "--fetch", ...inputs], {stdio: "inherit"});
