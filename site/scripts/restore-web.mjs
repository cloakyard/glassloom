// Native inputs consumed by test-web.mjs and its per-demo replays.
// Keep the site build and the standalone package tests independent of these runs.
import {execFileSync} from "node:child_process";
import {fileURLToPath} from "node:url";

const paths = [
  "preferences-availability/mac/observations.json",
  "library-actions/windows/light/results.json",
  "navigation/results.json", "navigation/focus/keyboard-on/*/swiftui/*.json",
  "navigation/focus/keyboard-on/*/swiftui/states.txt", "navigation/*/swiftui/states.txt",
  "stacks/results.json", "links/navigation/results.json", "links/navigation/*/swiftui/*.json",
  "sidebar/results.json", "sidebar/*/swiftui/state.txt", "sidebar/scroll-215/light/swiftui/state.txt",
  "sheet/*/swiftui/events.json", "fields/*/swiftui/states.txt",
  "indicators/*/swiftui/input.json", "indicators/*/swiftui/ax-*.json",
  "palette/linux/wayland/*/1/tree.json", "palette/swiftui/*/frames.json",
  "search/linux/light/x11-1/states.txt", "search/light/swiftui/states.txt",
  "adaptive-toolbar/search/linux/x11/1/tree.json", "adaptive-toolbar/edge/results.json",
  "adaptive-toolbar/resize/swiftui/*/resize.json", "adaptive-toolbar/direction/mac/light/direction/tree.json",
  "scroll-bars/linux/wayland/*/1/tree.json", "folio/mac/disk.tsv",
  "quill/mac/edits.tsv", "quill/mac/swiftui/conditions.json",
  "notebook/linux/x11/1/tree.json", "notebook/mac/results.json",
];
for (const name of ["library", "library-actions", "library-settings"])
  paths.push(name + "/*/swiftui/observations.json");
for (const name of ["studio", "dispatch", "lightbox", "postcard"])
  paths.push(name + "/mac/results.json", name + "/linux/x11/1/observations.json");
for (const name of ["lightbox", "postcard"]) paths.push(name + "/linux/x11/1/actions.tsv");

const python = process.env.PYTHON || (process.platform === "win32" ? "python" : "python3");
const restore = fileURLToPath(new URL("../../scripts/restore-study.py", import.meta.url));
execFileSync(python, [restore, "--fetch", ...paths.map(path => "evidence/interaction/" + path)], {stdio: "inherit"});
