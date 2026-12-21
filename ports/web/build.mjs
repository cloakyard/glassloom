// Build a portable ESM directory and a separate consumer using only Node built-ins.
import {createHash} from "node:crypto";
import {mkdir, readFile, writeFile} from "node:fs/promises";
import {join} from "node:path";
import "./profile-schema.mjs";
import {buildGPUCheck} from "./gpu-check.mjs";

const output = process.argv[2];
if (!output || process.argv.length !== 3) throw new Error("Usage: node ports/web/build.mjs <new directory>");
const read = file => readFile(new URL(file, import.meta.url));
const shader = await read("../../shaders/glass.wgsl");
const digest = createHash("sha256").update(shader).digest();
const filename = "glass-" + digest.toString("hex").slice(0, 16) + ".wgsl";
const entry = `export {GlassProfiles} from "./profiles.mjs";
export {glassParameters} from "./parameters.mjs";
export {createGlassRenderer, lensParameters} from "./glass.mjs";
export {mountSurface, editorLayer, shapeLayer, defaultGlassLayer, materialLayer, scrollEdgeLayer} from "./surface.mjs";
export {thicknesses} from "./material.mjs";
export {setLinkDestination} from "./link.mjs";
export {mountPicker} from "./picker.mjs";
export {mountDatePicker, mountMultiDatePicker} from "./calendar.mjs";
export {mountTouchSlider} from "./slider.mjs";
export {mountPreferences} from "./preferences.mjs";
export {mountLibrary} from "./library.mjs";
export {mountEditorLayout, mountPrecisionField} from "./editor.mjs";
export {editorDefaults} from "./editor-space.mjs";
export {mountIconRail} from "./icon-rail.mjs";
export {mountSearch} from "./search.mjs";
export {mountLibrarySettings} from "./library-settings.mjs";
export {mountTabs, mountTabDock, mountNavigationStack, mountSplitView, mountInspector} from "./navigation.mjs";
export {mountNavigationColumns} from "./navigation-columns.mjs";
export {mountSplitPanes, mountArrangement, arrangementFrames} from "./panes.mjs";
export {mountForEach, mountTree, mountLazyCollection, mountLazyPicker} from "./collections.mjs";
export {mountTable, moveTableRow, moveTableRows} from "./table.mjs";
export {mountViewThatFits, mountGeometryReader, readGeometry} from "./adaptive.mjs";
export {mountToolbar, mountToolbarTitleMenu} from "./toolbar.mjs";
export {mountConfirmation, mountSecureField, setIndicator} from "./controls.mjs";
export {createDocumentLibrary, downloadDocument} from "./documents.mjs";
export {mountDocumentLaunchView} from "./launch-view.mjs";
export {createTextDocument, createDocumentGroup} from "./text-document.mjs";
export {placeCommandGroup, textEditingCommands, mountCommands} from "./commands.mjs";
export {mountMenuExtra, importFromDevices, toolbarDefault} from "./extra.mjs";
export {mountSwipeActions} from "./swipe.mjs";
export {mountPresentation} from "./presentation.mjs";
export {mountShareLink} from "./share.mjs";
export {mountTextEditor} from "./text-editor.mjs";
export {createWindowGroup, showAlert} from "./windows.mjs";
export {createTimeline, createPhases, createKeyframes} from "./animation.mjs";
export {createAsyncImage} from "./async-image.mjs";
export {mountRefreshable} from "./refresh.mjs";
export {mountCanvas, createContainerShape} from "./canvas.mjs";
export {drawBitmap, tintBitmap, createGradient, createMeshGradient} from "./drawing.mjs";
export {mountPopover, mountColorPicker, mountHelpLink} from "./popover.mjs";
export {loadShader} from "./shader.mjs";
`;
const loader = `
// This module names one immutable shader. Share a pending download and its
// verified text across surfaces, independently of devices and artwork.
let shader;
export function loadShader() {
  if (shader) return shader;
  const url = new URL("./${filename}", import.meta.url);
  const controller = new AbortController();
  function detach() {
    globalThis.removeEventListener?.("pagehide", cancel);
    globalThis.document?.removeEventListener("freeze", cancel);
  }
  function cancel() {
    detach();
    shader = undefined;
    controller.abort();
  }
  // A returning page must not wait for a suspended connection. An old
  // rejection must not evict a replacement started by pageshow.
  globalThis.addEventListener?.("pagehide", cancel, {once:true});
  globalThis.document?.addEventListener("freeze", cancel, {once:true});
  shader = fetch(url, {integrity: "sha256-${digest.toString("base64")}", signal:controller.signal})
    .then(response => {
      if (!response.ok) throw new Error("Glass shader request failed with " + response.status);
      return response.text();
    })
    .catch(error => {
      if (!controller.signal.aborted) shader = undefined;
      throw error;
    })
    .finally(detach);
  return shader;
}
`;

const files = new Map([["index.mjs", entry], ["shader.mjs",loader], [filename, shader], ["LICENSE", await read("../../LICENSE")]]);
files.set("layout.css", await read("layout.css"));
// React stays optional. No React dependency or import in the plain entry.
for (const name of ["react.mjs","react.d.mts","react-glass.mjs","react-glass.d.mts"]) {
  files.set(name, await read(name));
}
for (const css of ["editor.css","documents.css","commands.css","presentation.css","share.css"]) files.set(css, await read(css));
for (const name of ["editor", "editor-dock", "editor-space", "icon-rail", "parameters", "profiles", "glass", "webgl", "glass-glsl", "surface", "foreground", "material", "link", "picker", "calendar", "preferences", "library", "search", "library-settings", "navigation", "navigation-columns", "panes", "collections", "table", "table-input", "row-input", "table-model", "adaptive", "toolbar", "controls", "documents", "launch-view", "text-document", "text-editor", "editing-viewport", "windows", "commands", "extra", "contact", "slider", "swipe", "presentation", "share", "drawing", "animation", "async-image", "refresh", "canvas", "popover"]) {
  files.set(name + ".mjs", await read(name + ".mjs"));
}
const hash = createHash("sha256");
for (const [name, contents] of files) hash.update(name).update("\0").update(contents).update("\0");
const version = "glassloom-" + hash.digest("hex").slice(0, 16);
const consumer = async file => (await read("example/" + file)).toString().replaceAll("./glassloom/", "./" + version + "/");
const app = await consumer("app.mjs");
const html = await consumer("index.html");
// A downloaded check must work without module imports, fetch or a server.
const check = buildGPUCheck(await consumer("check-gpu.html"), shader.toString(), files.get("LICENSE"));
// Never overwrite an existing directory or mix two builds.
await mkdir(output);
await mkdir(join(output, version));
for (const [name, contents] of files) await writeFile(join(output, version, name), contents);
await writeFile(join(output, "app.mjs"), app);
for (const file of ["editor.html","editor.mjs","react-editor.tsx","react-editor.css","create-react.mjs"]) {
  await writeFile(join(output,file), await consumer(file));
}
await writeFile(join(output, "index.html"), html);
await writeFile(join(output, "check-gpu.html"), check);
console.log(version);
