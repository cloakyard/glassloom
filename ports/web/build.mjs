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
export {mountSurface, setAdaptiveMaterial, editorLayer, shapeLayer, defaultGlassLayer, materialLayer, scrollEdgeLayer} from "./surface.mjs";
export {thicknesses} from "./material.mjs";
export {setLinkDestination} from "./link.mjs";
export {mountPicker} from "./picker.mjs";
export {mountSwitch} from "./switch.mjs";
export {mountStepper} from "./stepper.mjs";
export {mountGlassButton} from "./button.mjs";
export {mountDatePicker, mountMultiDatePicker} from "./calendar.mjs";
export {mountMediaSlider} from "./media-slider.mjs";
export {mountTouchSlider} from "./slider.mjs";
export {mountPreferences} from "./preferences.mjs";
export {mountLibrary} from "./library.mjs";
export {mountEditorLayout, mountPrecisionField} from "./editor.mjs";
export {editorDefaults} from "./editor-space.mjs";
export {createGlassMorph, createSpring} from "./spring.mjs";
export {menuTiming, menuCurves} from "./menu-motion.mjs";
export {mountIconRail} from "./icon-rail.mjs";
export {mountSearch} from "./search.mjs";
export {mountTabSearch} from "./tab-search.mjs";
export {mountLibrarySettings} from "./library-settings.mjs";
export {tabDockLayers} from "./dock-lens.mjs";
export {mountTabs, mountTabDock, mountNavigationStack, mountSplitView, mountInspector} from "./navigation.mjs";
export {mountNavigationColumns} from "./navigation-columns.mjs";
export {mountSplitPanes, mountArrangement, arrangementFrames} from "./panes.mjs";
export {mountForEach, mountDisclosure, mountTree, mountLazyCollection, mountLazyPicker} from "./collections.mjs";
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
export {loadIntrinsicGrid} from "./intrinsic-grid.mjs";
export {mountCanvas, createContainerShape} from "./canvas.mjs";
export {drawBitmap, tintBitmap, createGradient, createMeshGradient} from "./drawing.mjs";
export {mountPopover, mountColorPicker, mountHelpLink} from "./popover.mjs";
export {loadShader} from "./shader.mjs";
`;
const loader = `const url = new URL("./${filename}", import.meta.url);
const integrity = "sha256-${digest.toString("base64")}";
` + await read("shader-loader.mjs");

const files = new Map([["index.mjs", entry], ["shader.mjs",loader], [filename, shader], ["LICENSE", await read("../../LICENSE")]]);
files.set("layout.css", await read("layout.css"));
files.set("intrinsic-grid.mjs", await read("intrinsic-grid.mjs"));
files.set("grid-core.wasm", await read("grid-core.wasm"));
// React stays optional. No React dependency or import in the plain entry.
for (const name of ["react.mjs","react.d.mts","react-glass.mjs","react-glass.d.mts"]) {
  files.set(name, await read(name));
}
for (const css of ["editor.css","documents.css","commands.css","presentation.css","share.css"]) files.set(css, await read(css));
for (const name of ["editor", "editor-dock", "dock-lens", "editor-space", "spring", "menu-motion", "icon-rail", "parameters", "profiles", "glass", "webgl", "glass-glsl", "surface", "luminance", "foreground", "material", "link", "picker", "selection-motion", "stepper", "button", "switch", "calendar", "preferences", "library", "search", "tab-search", "library-settings", "navigation", "navigation-columns", "panes", "collections", "table", "table-input", "row-input", "table-model", "adaptive", "toolbar", "controls", "documents", "launch-view", "text-document", "text-editor", "editing-viewport", "windows", "commands", "extra", "contact", "slider", "media-slider", "swipe", "presentation", "share", "drawing", "animation", "async-image", "refresh", "canvas", "popover"]) {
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
await writeFile(join(output,"explore.html"),await consumer("explore.html"));
const explore = (await consumer("explore.mjs")).replaceAll('from "../','from "./'+version+'/');
await writeFile(join(output,"explore.mjs"),explore);
for (const file of ["editor.html","editor.mjs","react-editor.tsx","react-editor.css","create-react.mjs"]) {
  await writeFile(join(output,file), await consumer(file));
}
await writeFile(join(output, "index.html"), html);
await writeFile(join(output, "check-gpu.html"), check);
console.log(version);
