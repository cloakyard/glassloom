import {readGeometry, watchScale} from "./adaptive.mjs";
import {movesGeometry, uniformScale} from "./canvas.mjs";
import {getWebGLContext, openGlassRenderer, resizeCanvas} from "./glass.mjs";
import {materialPaint} from "./material.mjs";
import {trackMaterial, watchMaterial} from "./luminance.mjs";
export {setAdaptiveMaterial} from "./luminance.mjs";
import {motionFrame} from "./spring.mjs";
import {trackForeground} from "./foreground.mjs";

// Mark layers that supply canvas artwork. Keep this internal hint through
// layer spreads without evaluating a material or reading layout at startup.
export const usesArtwork = Symbol("usesArtwork");
// Internal opt-in for layers that can project motion without a renderer.
export const fallbackMotion = Symbol("fallbackMotion");
// Internal layers may derive their size from a separately observed control.
export const resizeSource = Symbol("resizeSource");

// Resolve physical corners after layout, including logical radii mirrored
// by CSS. Keep scalar radii on the common path. A 50% radius uses a
// different axis for each percentage and fills the whole ellipse.
export function shapeLayer(target, finish = () => ({})) {
  return styledShape(target, (box, scale, dark) => finish(box, scale, dark));
}

// Let a built-in layer read the same declaration as its corners. Keep
// the public callbacks at three arguments and measure anew on each draw.
function styledShape(target, finish) {
  return {target, material(box, scale, dark) {
    const css = getComputedStyle(target);
    const tl = css.borderTopLeftRadius, tr = css.borderTopRightRadius;
    const br = css.borderBottomRightRadius, bl = css.borderBottomLeftRadius;
    const uniform = tr === tl && br === tl && bl === tl;
    const limit = Math.min(box.width, box.height) / 2;
    if (uniform && tl === "50%") {
      return {...finish(box, scale, dark, css), ellipse: true};
    }
    const length = /^[\d.]+px$/;
    if (uniform && length.test(tl)) {
      const radius = parseFloat(tl);
      const visual = radius && radius * uniformScale(box, css);
      return {...finish(box, scale, dark, css), radius: Math.min(visual, limit)};
    }
    const corners = [tl, tr, br, bl];
    if (!corners.every(value => length.test(value))) {
      throw new RangeError("A glass layer needs four CSS lengths or a 50% ellipse");
    }
    // Computed style exposes requested lengths, before CSS scales
    // overlapping corners to fit a side. Match the actual pointer target.
    const zoom = uniformScale(box, css);
    const radii = corners.map(value => parseFloat(value) * zoom);
    const [a, b, c, d] = radii;
    const ratio = Math.min(1, box.width / Math.max(a+b, c+d), box.height / Math.max(a+d, b+c));
    if (ratio < 1) for (let i=0; i<4; i++) radii[i] *= ratio;
    return {...finish(box, scale, dark, css), radii};
  }};
}

// Multiple optical layers may share one control. Save its inline corners
// when the first layer takes ownership, after any previous layer's teardown.
const capsules = new WeakMap();
const capsuleCorners = ["border-top-left-radius", "border-top-right-radius",
  "border-bottom-right-radius", "border-bottom-left-radius"];

// GlassSurface.default_shape resolves from the *current* short axis. A large
// CSS length (unlike 50%) clamps to the same capsule for solid controls.
export function defaultGlassLayer(target, finish = () => ({})) {
  let owner;
  return {target,
    present() {
      const {style} = target;
      if (!owner) {
        owner = capsules.get(target);
        if (!owner) {
          const original = capsuleCorners.map(key => [key, style.getPropertyValue(key), style.getPropertyPriority(key)]);
          capsules.set(target, owner = {original, count:0});
        }
        owner.count++;
      }
      if (style.borderRadius !== "99999px") style.borderRadius = "99999px";
    },
    destroy() {
      if (!owner) return;
      if (!--owner.count) {
        for (const args of owner.original) target.style.setProperty(...args);
        capsules.delete(target);
      }
      owner = undefined;
    },
    material(box, scale, dark) {
      return {...finish(box, scale, dark), radius: Math.min(box.width, box.height) / 2, continuous: true};
    },
  };
}

// A stack handoff can hide the canvas for a frame. Only built-in standard
// materials own the solid face and both ink roles during that interval.
const coverMaterial = Symbol("coverMaterial");

// Mix standard materials and refracting lenses in the same ordered stack.
// Read the active profile on every draw so theme edits stay independent.
export function materialLayer(target, thickness, profile = () => ({})) {
  const present = materialPaint(target, thickness);
  const layer = shapeLayer(target);
  // Keep the policy on the layer. Restoring solid ink after device loss
  // must not call into a profile that may itself revoke the surface.
  return {
    target, protectText: false,
    present(state) { present(state, this.protectText); },
    [coverMaterial](dark, contrast) {
      present({live:false, dark, contrast}, this.protectText);
    },
    material(box, scale, dark) {
      const standard = {...profile(dark), thickness, protectText: this.protectText};
      return {...layer.material(box, scale), standard};
    },
  };
}

// Only built-in hooks can describe all their writes before touching the
// artwork. Keep plans free of DOM references and compare them in paint order.
const edgePlans = new WeakMap();

function planHooks(layers) {
  let hooks;
  for (const {backdrop} of layers) {
    if (!backdrop) continue;
    const plan = edgePlans.get(backdrop);
    if (!plan) return null;
    (hooks ??= []).push(plan);
  }
  return hooks;
}

function sameEdges(a, b) {
  if (a === b) return true;
  if (a?.length !== b?.length) return false;
  return a.every((edge, i) => {
    for (const field in edge) if (edge[field] !== b[i][field]) return false;
    return true;
  });
}

// Hard safe-area bars show a low-frequency copy of the content below
// their tint. Bound the work to the strip and retain just a small tile.
const edgeTiles = [new WeakMap(), new WeakMap()];
function softenStrip(art, ctx, x, y, width, height, scaleX, scaleY, reverse, w, h) {
  // Avoid alternating allocations when the two opposing bars differ in size.
  const cache = edgeTiles[Number(reverse)];
  let tile = cache.get(art);
  if (!tile) {
    tile = art.ownerDocument.createElement("canvas");
    cache.set(art, tile);
  }
  if (tile.width !== w) tile.width = w;
  if (tile.height !== h) tile.height = h;
  const sample = tile.getContext("2d");
  sample.imageSmoothingQuality = "high";
  try {
    sample.drawImage(art, x * scaleX, y * scaleY, width * scaleX, height * scaleY, 0, 0, w, h);
    ctx.imageSmoothingEnabled = true;
    ctx.drawImage(tile, x, y, width, height);
  } finally {
    // Only the empty canvas may survive a backdrop change.
    sample.clearRect(0, 0, w, h);
  }
}

function paintEdge(art, {x,y,width,height,scaleX,scaleY,color,alpha,dx,dy,reverse,rule,tileWidth,tileHeight}) {
  const ctx = art.getContext("2d");
  ctx.save();
  ctx.setTransform(scaleX, 0, 0, scaleY, 0, 0);
  if (rule) {
    softenStrip(art, ctx, x, y, width, height, scaleX, scaleY, reverse, tileWidth, tileHeight);
    // The rule falls outside the bar on the content side, one physical pixel.
    const boundary = Math.round(scaleY * (reverse ? y : y + height));
    ctx.fillStyle = rule;
    ctx.fillRect(x, (boundary - Number(reverse)) / scaleY, width, 1 / scaleY);
    ctx.fillStyle = color;
    ctx.globalAlpha = alpha;
  } else if (alpha === undefined) ctx.fillStyle = color;
  else {
    const fade = reverse ? ctx.createLinearGradient(x + dx, y + dy, x, y)
      : ctx.createLinearGradient(x, y, x + dx, y + dy);
    fade.addColorStop(0, color);
    fade.addColorStop(1, color + "00");
    ctx.globalAlpha = alpha;
    ctx.fillStyle = fade;
  }
  ctx.fillRect(x, y, width, height);
  ctx.restore();
}

// Draw the fade or safe-area treatment into the backdrop before refraction.
// A plain hard edge shares the ordered shader pass with the controls above it.
export function scrollEdgeLayer(target, viewport, {edge, axis = "vertical", profile = () => ({})}) {
  if (!["start", "end"].includes(edge) || !["vertical", "horizontal"].includes(axis)) {
    throw new RangeError("Invalid scroll edge or axis");
  }
  const horizontal = axis === "horizontal";
  let hard = false, strength, coarse;
  const layer = shapeLayer(target, () => ({strength, bend: 0}));
  function plan(art, {dark, live, reduced}, source) {
    const settings = profile();
    const {style = "soft", opaque = false} = settings;
    strength = Math.max(0, Math.min(1, settings.strength ?? .5));
    hard = false;
    if (style === "hidden" || (reduced && !opaque)) return;
    // No geometry is needed for an untreated horizontal safe area.
    const pinned = settings.safeArea && !opaque;
    if (pinned && horizontal) return;
    const size = horizontal ? viewport.clientWidth : viewport.clientHeight;
    const limit = (horizontal ? viewport.scrollWidth : viewport.scrollHeight) - size;
    const pos = Math.min(limit, horizontal ? Math.abs(viewport.scrollLeft) : Math.max(0, viewport.scrollTop));
    const depth = edge === "start" ? pos : limit - pos;
    // SwiftUI safeAreaBar leaves the horizontal strips untreated. On
    // vertical strips the fade stays fixed while rows enter it. The hard
    // boundary remains visible even with the content flush to the inset.
    if (pinned) {
      if (depth <= 0 && style !== "hard") return;
      source ??= readGeometry(art);
      const box = target.getBoundingClientRect();
      if (!box.width || !box.height) return;
      const length = target.offsetHeight || box.height;
      const hardBar = style === "hard";
      // Share the touch presentation with GlassSafeAreaBar. Read the media
      // query once per layer and keep an explicit application choice stable.
      const touch = settings.presentation == null
        ? (coarse ??= target.ownerDocument.defaultView.matchMedia("(any-pointer: coarse)")).matches
        : settings.presentation === "touch";
      const reach = touch ? 36 : 10;
      const extra = hardBar ? 0 : Math.min(reach, Math.max(0, size - length)) * box.height / length;
      const reverse = edge === "end";
      let color = dark ? "#1e1e1e" : "#ffffff";
      let alpha = .7 + .3 * strength;
      if (touch) {
        color = hardBar ? (dark ? "#191919" : "#e0e0e0") : (dark ? "#1e1e1e" : "#d3d3d3");
        const density = hardBar ? (dark ? .73 : .67) : (dark ? .9 : .75);
        alpha = Math.min(1, alpha * (density / .85));
      }
      color = settings.background ?? color;
      if (!/^#[0-9a-f]{6}$/i.test(color)) throw new RangeError("Expected a six-digit hex background");
      return {x: box.x - source.frame.x, y: box.y - source.frame.y - (reverse ? extra : 0),
        width: box.width, height: box.height + extra,
        tileWidth: hardBar && Math.max(1, Math.round(target.offsetWidth / 12)),
        tileHeight: hardBar && Math.max(1, Math.round(length / 12)),
        scaleX: art.width / source.frame.width, scaleY: art.height / source.frame.height,
        color, alpha, dx: 0, dy: box.height + extra, reverse,
        rule: hardBar ? (dark ? "#ffffff12" : "#0000001a") : undefined};
    }
    if (depth <= 0) return;
    if (live && style === "hard" && !opaque) { hard = true; return; }
    source ??= readGeometry(art);
    const box = target.getBoundingClientRect();
    const {width, height} = box;
    if (!width || !height) return;
    const fade = !opaque && style !== "hard";
    // Scroll offsets are local CSS lengths. Keep the gradient in display
    // coordinates, but normalize its intensity in the scroller's units.
    const length = fade && ((horizontal ? target.offsetWidth : target.offsetHeight) ||
      (horizontal ? width : height));
    const color = !opaque && style === "hard" ? (dark ? "#2c2c2c" : "#eaeaea") : (dark ? "#1e1e1e" : "#ffffff");
    return {x: box.x - source.frame.x, y: box.y - source.frame.y, width, height,
      scaleX: art.width / source.frame.width, scaleY: art.height / source.frame.height,
      color, alpha: fade ? Math.min(1, depth / length) * (.64 + .36 * strength) : undefined,
      dx: fade && horizontal ? width : 0, dy: fade && !horizontal ? height : 0,
      reverse: fade && (edge === "end") !== (horizontal && viewport.matches(":dir(rtl)"))};
  }
  function backdrop(art, state) {
    const write = plan(art, state);
    if (write) paintEdge(art, write);
  }
  edgePlans.set(backdrop, plan);
  return {...layer, enabled: () => hard, backdrop};
}

// Keep device identifiers, paths and raw browser errors out of the UI.
const explanations = {
  "backdrop-lost": "The backdrop canvas was lost. Waiting for the browser to restore it.",
  "backdrop-error": "The background could not be painted. Controls are available without glass.",
  "insecure-context": "This page is not a secure context. Open it over HTTPS to use WebGPU.",
  "missing-api": "This page is secure, but the browser did not expose WebGPU.",
  "adapter-request": "The browser rejected the WebGPU adapter request.",
  "no-adapter": "WebGPU is present, but the browser offered no compatible graphics adapter.",
  "webgpu-disabled": "WebGPU is disabled for this surface.",
  "webgl-context": "WebGL 2 is also unavailable.",
  "webgl-source": "The WebGL 2 translation does not match the requested glass shader.",
  "webgl-pipeline": "The browser could not load or compile the WebGL 2 glass shader.",
  "webgl-draw": "Drawing the WebGL 2 surface failed.",
  "webgl-memory": "WebGL 2 ran out of graphics memory.",
  "webgl-lost": "The WebGL 2 context was lost. Waiting for the browser to restore it.",
  "webgl-recovery-limit": "The WebGL 2 context was lost again. Retry glass when ready.",
  canvas: "The browser could not create a WebGPU canvas.",
  "shader-load": "The glass shader could not be loaded or verified.",
  "startup-timeout": "Graphics setup timed out. The controls still work without glass.",
  "webgpu-timeout": "WebGPU did not offer a device in time.",
  "device-request": "The graphics adapter could not start a WebGPU device.",
  pipeline: "WebGPU started, but the glass rendering pipeline could not be created.",
  "device-lost": "The WebGPU device was lost again after recovery.",
  "gpu-error": "The graphics device reported a WebGPU error.",
  draw: "WebGPU started, but drawing the glass surface failed.",
};

const defaultPixelBudget = 4096 * 4096;
const defaultStartupTimeout = 15000;
const defaultForegroundTimeout = 2000;

function validateTimeout(ms, task = "startup") {
  if (!Number.isInteger(ms) || ms < 0 || ms > 2147483647) {
    throw new RangeError("Expected a " + task + " timeout in whole milliseconds from 0 to 2147483647");
  }
}

function validateResolution(pixelRatio, maxBackdropPixels, viewportMargin) {
  if (pixelRatio !== undefined && (!Number.isFinite(pixelRatio) || pixelRatio <= 0)) {
    throw new RangeError("Expected a positive pixel ratio");
  }
  if (!Number.isSafeInteger(maxBackdropPixels) || maxBackdropPixels < 1) {
    throw new RangeError("Expected a positive integer backdrop pixel budget");
  }
  if (viewportMargin !== undefined && (!Number.isSafeInteger(viewportMargin) || viewportMargin < 0)) {
    throw new RangeError("Expected a nonnegative integer viewport margin");
  }
}

// Both canvases share a CSS box. Anchors supply geometry in back-to-front order.
function validateMaterial(enabled) {
  if (enabled!==undefined && typeof enabled!=="boolean")
    throw new TypeError("Expected a boolean adaptive material setting");
}

// The host owns the art and controls. Invalidate on content or position changes.
export function mountSurface({art, canvas, target, shader, paintBackdrop, backdropKey, material,
  layers = [{target, material}], scrollSource, profiles, active, appearance, increaseContrast = false, adaptiveMaterial, adaptiveForeground, pixelRatio,
  maxBackdropPixels = defaultPixelBudget, viewportMargin, startupTimeoutMs = defaultStartupTimeout, eager = false,
  foregroundTimeoutMs = defaultForegroundTimeout, foregroundHistory = false,
  opaque = () => false, webgpu = true, webgl = true, overlay = false, preferStandalone = false, diagnostic, onState = () => {}}) {
  const doc = art.ownerDocument, win = doc.defaultView;
  const reduced = win.matchMedia("(prefers-reduced-transparency: reduce), (forced-colors: active)");
  const contrast = win.matchMedia("(prefers-contrast: more)");
  const dark = win.matchMedia("(prefers-color-scheme: dark)");
  // Remember which preferences belong to the browser without retaining
  // any application data. Commit them only when a frame is presented.
  let nextFollowsScheme, followsScheme;
  let requestedContrast = !!increaseContrast;
  let nextRequestedContrast;
  const isDark = () => {
    const value = appearance?.();
    nextFollowsScheme = value == null;
    return nextFollowsScheme ? dark.matches : value === "dark";
  };
  // Don't enter the app when the system already requires high contrast.
  // Keep the stronger palette if a callback has never been read.
  const isIncreased = () => {
    const high = contrast.matches;
    nextRequestedContrast = high ? requestedContrast :
      !!(typeof increaseContrast === "function" ? increaseContrast() : increaseContrast);
    return high || nextRequestedContrast;
  };
  validateMaterial(adaptiveMaterial);
  validateResolution(pixelRatio, maxBackdropPixels, viewportMargin);
  validateTimeout(startupTimeoutMs);
  validateTimeout(foregroundTimeoutMs, "foreground");
  let renderer = null, painting, backdropLost = false, backdropError = false, showing = false;
  let revision = 0;
  const disabled = !webgpu && !webgl;
  const initialReason = !webgpu && webgl ? "webgpu-disabled" : null;
  let webgpuReason = initialReason, webgpuBound = false, webglBound = false;
  let pending = null, failure = null, compatibility = false, frame = 0, paused = false;
  let viewport, outside = viewportMargin !== undefined;
  let suspended = false, pageHidden = false, frozen = false;
  let foreground, tones;
  function clearMaterial() {
    tones?.clear();
    tones = undefined;
  }

  // A preference change can schedule a frame that a later listener cancels.
  // Read the current browser settings at handoff, but keep the last presented
  // app overrides. Revocation can run inside either appearance callback.
  let shownDark, shownContrast;
  function syncSolidPreferences() {
    if (followsScheme) shownDark = dark.matches;
    shownContrast = contrast.matches || requestedContrast;
  }
  // Keep the tone actually submitted for each layer. Later layers can
  // change the same target's appearance before its ink is presented.
  const submittedTones = [];
  function present(live, dark, increased, fallbackScale) {
    const current = revision;
    if (dark === undefined) {
      syncSolidPreferences();
      dark = shownDark;
      increased = shownContrast;
    } else {
      followsScheme = nextFollowsScheme;
      requestedContrast = nextRequestedContrast;
      shownDark = dark;
      shownContrast = increased;
    }
    if (!live) {
      foreground?.clear();
      clearMaterial();
    }
    if (!live && (showing || !canvas.hidden)) {
      // Release the drawing buffer even if a device loss already tore
      // down the renderer. A solid panel still displays the backdrop.
      renderer?.releaseFrames();
      resizeCanvas(canvas, 1, 1);
    }
    showing = live;
    if (canvas.hidden !== !live) canvas.hidden = !live;
    let index = 0;
    for (const anchor of layers) {
      const tone = live ? submittedTones[index++] : undefined;
      const mode = tone ?? tones?.dark(anchor.toneSource ?? anchor.target,dark) ?? dark;
      if (fallbackScale && anchor[fallbackMotion]) anchor[fallbackMotion](fallbackScale);
      else anchor.present?.({live:live && (tone!==undefined || !anchor[coverMaterial]), dark:mode, contrast:increased});
      // A layer can synchronously revoke the artwork or suspend the view.
      if (current !== revision) return;
    }
  }

  // A mounted control can stay visible without a drawable backdrop. Update
  // only built-in material colors, never the painter, profile or app hooks.
  let solidLayers;
  function refreshSolid() {
    syncSolidPreferences();
    // Text protection can change without a preference event. While stopped,
    // only the last material on each element owns its solid colors.
    if (!solidLayers) {
      const top = new Map();
      for (const layer of layers) if (layer[coverMaterial]) top.set(layer.target, layer);
      solidLayers = [...top.values()];
    }
    for (const layer of solidLayers) layer[coverMaterial](shownDark, shownContrast);
  }

  function clearBackdrop() {
    painting = undefined;
    clearMaterial();
    // Assigning the same width resets a one-pixel source too.
    if (art.width === 1 && art.height === 1) art.width = 1;
    else resizeCanvas(art, 1, 1);
  }
  // Both canvases have independent CSS sizes. Discard the cached key
  // with the pixels so an unchanged backdrop is repainted on return.
  function releaseCanvases() {
    clearBackdrop();
    // The app can hide its canvas before suspending the surface.
    if (showing || !canvas.hidden) present(false);
    else {
      refreshSolid();
      resizeCanvas(canvas, 1, 1);
      // A CSS lens can still be raised with a hidden canvas. Revoke its
      // projection synchronously without re-entering app presentation hooks.
      for (const layer of layers) layer[fallbackMotion]?.(0);
    }
  }

  // Both backends get one automatic replacement per mounted surface.
  // Neither a page restore nor a manual retry replenishes this allowance.
  let attemptedRecovery = false;
  let presentedWebGL = false, restoringWebGL = false, recoveryScale = Infinity;
  const confirmed = () => { presentedWebGL = true; };
  function claimRecovery() {
    if (attemptedRecovery) return false;
    attemptedRecovery = true;
    return true;
  }
  function fallback(error, reason = webgpuReason ? "webgl-draw" : "draw", scale = 0) {
    // Device loss can beat pipeline creation. Detach that request now so
    // its late completion cannot overwrite a replacement or block a retry.
    if (reason === "device-lost" || reason === "gpu-error") cancelSetup();
    // WebKit can report OUT_OF_MEMORY without losing the context. Release
    // the failed frame before trying smaller backing stores on the next paint.
    const shrink = reason === "webgl-memory" && !presentedWebGL && pixelRatio === undefined && scale > 1;
    const recover = (reason === "device-lost" || shrink) && claimRecovery();
    if (shrink && recover) {
      recoveryScale = 1;
      console.warn("Glassloom reducing WebGL resolution", reason, error);
    }
    if (error && !recover) console.warn("Glassloom switched to an opaque surface", reason, error);
    renderer?.destroy();
    renderer = null;
    if (reason === "webgl-memory") resizeCanvas(canvas, 1, 1);
    // A device can fail while offscreen or after artwork was revoked.
    // Stopped controls already show their solid face. Keep app hooks idle.
    if (paintBackdrop && !paused && !backdropLost) present(false);
    failure = recover ? null : reason;
    schedule();
  }
  function cancelSetup() {
    const request = pending;
    pending = null;
    request?.abort();
  }
  // Linking before the browser presents the initial artwork can stall
  // the first frames in WebKit. Overlap downloads with that rendering
  // opportunity, then link in a task after the animation callbacks.
  function afterFirstFrame(signal) {
    return new Promise(resolve => {
      let task;
      const tick = win.requestAnimationFrame(() => { task = win.setTimeout(done, 0); });
      function done() {
        if (signal.aborted) {
          win.cancelAnimationFrame(tick);
          if (task !== undefined) win.clearTimeout(task);
        }
        signal.removeEventListener("abort", done);
        resolve();
      }
      signal.addEventListener("abort", done, {once:true});
    });
  }
  let earlyPaint = false;
  async function prepare(code, useGeneral) {
    const eagerSetup = earlyPaint, owner = revision;
    if (initialReason && !globalThis.isSecureContext) return fallback(null,"insecure-context");
    const request = pending = new AbortController();
    const {signal} = request;
    // A WebGPU device refusal can fall back to WebGL. Use exactly the
    // same shader bytes, including the WebGL source integrity check.
    let loading = false, timer;
    async function load() {
      if (code !== undefined) return code;
      loading = true;
      try {
        code = typeof shader === "function" ? await shader(signal) : await shader;
        return code;
      } finally { loading = false; }
    }
    // A driver promise may never settle. Abort ownership immediately, even
    // while compiling, so late devices cannot take over the current canvas.
    function expire() {
      if (pending !== request) return;
      const current = revision;
      cancelSetup();
      if (current !== revision) return;
      if (webgl && !webgpuBound && !webgpuReason && !loading) {
        webgpuReason = "webgpu-timeout";
        void prepare(code);
        schedule();
      } else fallback(null, "startup-timeout");
    }
    function clearTimer() { win.clearTimeout(timer); }
    function arm() {
      clearTimer();
      if (startupTimeoutMs) timer = win.setTimeout(expire, startupTimeoutMs);
    }
    signal.addEventListener("abort", clearTimer, {once:true});
    arm();
    try {
      // A canvas cannot switch context types. Only try WebGL before a
      // WebGPU context has been acquired, and reuse that choice on resume.
      let next;
      if (useGeneral) {
        next = {renderer:await useGeneral(signal), compatibility};
      } else if (!webgpuReason) {
        const variant = preferStandalone === "dock" ? "controls" : preferStandalone;
        next = await openGlassRenderer(canvas, load, fallback, signal, () => { webgpuBound = true; }, overlay, variant);
        if (signal.aborted) return next.renderer?.destroy();
        if (next.reason === "pipeline") preferStandalone = false;
        if (webgl && !webgpuBound && ["missing-api", "no-adapter", "device-request", "canvas"].includes(next.reason)) {
          webgpuReason = next.reason;
          arm();
        }
      }
      if (webgpuReason && !useGeneral) {
        // No supported context means no WebGL module or generated GLSL
        // download. Don't bind a context after the owner revoked access.
        if (reduced.matches || opaque() || signal.aborted) return;
        let gl;
        try { gl = getWebGLContext(canvas,overlay); }
        catch (error) { if (!signal.aborted) fallback(error,"webgl-context"); return; }
        if (signal.aborted) return;
        if (!gl) return fallback(null,"webgl-context");
        webglBound = true;
        // Start all three requests only after acquiring a permitted
        // context. The module map shares the GLSL import with webgl.mjs
        // without waiting for that file to download and parse.
        let module;
        try {
          const pipelineError = error => { throw {reason:"webgl-pipeline", error}; };
          [module] = await Promise.all([
            import("./webgl.mjs").catch(pipelineError),
            import("./glass-glsl.mjs").catch(pipelineError),
            eagerSetup ? afterFirstFrame(signal) : undefined,
            load().catch(error => { throw {reason:"shader-load", error}; }),
          ]);
        } catch ({reason, error}) {
          if (signal.aborted) return;
          // A failed import must release an outstanding source request.
          // A custom abort listener can synchronously unmount the surface.
          request.abort();
          if (pending === request) fallback(error, reason);
          return;
        }
        if (signal.aborted || reduced.matches || opaque()) return;
        const restored = restoringWebGL;
        restoringWebGL = false;
        next = await module.openWebGLRenderer(canvas, () => code, signal, overlay, gl, preferStandalone, {
          restored,
          lowMemory: recoveryScale === 1,
          warmArtwork: layers.some(layer => layer[usesArtwork]),
        });
        if (!signal.aborted && next.reason === "webgl-pipeline") preferStandalone = false;
      }
      if (signal.aborted) next.renderer?.destroy();
      else if (!next.renderer) fallback(next.error, next.reason);
      else {
        renderer = next.renderer;
        compatibility = next.compatibility;
      }
    } catch (error) {
      if (!signal.aborted) fallback(error, webgpuReason ? "webgl-pipeline" : useGeneral ? "pipeline" : "gpu-error");
    } finally {
      clearTimer();
      signal.removeEventListener("abort", clearTimer);
      if (pending === request) {
        pending = null;
        // A ready pipeline can submit in this turn. Leave a
        // pending input, resize or replacement with its scheduled paint.
        if (eagerSetup && renderer && !frame && owner === revision) {
          win.queueMicrotask(() => {
            if (!frame && owner === revision) paint();
          });
        } else schedule();
      }
    }
  }
  // Geometry notifications can arrive even when all lenses stay fixed.
  // Explicit invalidations always take priority, including in the same tick.
  let geometryOnly = false;
  function scheduleGeometry() {
    if (paintBackdrop && !frame && !paused && !backdropLost) {
      geometryOnly = true;
      const motion = motionFrame(win);
      const pending = frame = win.requestAnimationFrame(time => {
        motion.sample(time);
        // A step can revoke the backdrop or replace the whole surface.
        if (frame===pending) paint();
      });
    }
  }
  function schedule() {
    scheduleGeometry();
    geometryOnly = false;
  }
  function stopFrames({keepSetup = false} = {}) {
    revision++;
    if (!keepSetup) cancelSetup();
    win.cancelAnimationFrame(frame);
    frame = 0;
    releaseCanvases();
  }
  // The browser can lose the backdrop during a pause. There is no paint
  // to report its status until restoration, so notify the returning owner.
  function syncBackdrop() {
    if (!paintBackdrop || paused) return;
    if (backdropLost) report("Opaque · Backdrop unavailable","backdrop-lost",explanations["backdrop-lost"],null);
    else schedule();
  }
  // Opacity controls the lens, not permission to sample a document. Drop
  // both callbacks and all keyed pixels before a new source can be used.
  function setBackdrop(source) {
    if (events.signal.aborted) return;
    const paint = source?.paintBackdrop, key = source?.backdropKey;
    if (source !== null && (typeof paint !== "function" || (key != null && typeof key !== "function"))) {
      throw new TypeError("Expected a backdrop painter and optional key, or null");
    }
    const wasRevoked = !paintBackdrop;
    paintBackdrop = paint;
    backdropKey = key;
    backdropError = false;
    stopFrames({keepSetup:!!paint});
    if (!paint) report("Opaque", null, "", null);
    // An onState handler may replace the source in response to a loss.
    // Do not recursively announce the same failure to that handler.
    else if (wasRevoked) syncBackdrop();
    else schedule();
  }
  function needsGeneral(lens) {
    if (!lens.active || lens.group || lens.radii || lens.ellipse) return true;
    if (preferStandalone === "dock") {
      // Only the WebGL dock trims these finishes. WebGPU shares the controls pipeline.
      return webglBound && (lens.standard !== undefined || lens.role === "pull-sheet" ||
        lens.continuous || (lens.controlBevel !== undefined && lens.controlBevel !== "tab"));
    }
    return preferStandalone !== "controls" && lens.role === "button";
  }
  function paint() {
    frame = 0;
    const reuseOutput = geometryOnly && showing && !canvas.hidden;
    const current = revision;
    if (!paintBackdrop || paused) return;
    const backdrop = readGeometry(art);
    const area = backdrop.frame;
    const requested = Math.min(pixelRatio ?? backdrop.scaleFactor, 3, recoveryScale);
    let w = Math.round(area.width * requested), h = Math.round(area.height * requested);
    // A collapsed panel or a fractional layout transition can round
    // down to zero backing pixels. Wait for ResizeObserver to resume.
    if (!w || !h) {
      cancelSetup();
      releaseCanvases();
      return;
    }
    // Constrain only backing pixels. Keep CSS layout, input targets and
    // material geometry together at one scale, even during display changes.
    // Use a conservative edge limit before the renderer reports its own.
    const limit = renderer?.maxDimension ?? 8192;
    let scale = requested;
    if (Math.max(w, h) > limit || w * h > maxBackdropPixels) {
      const longest = Math.max(area.width, area.height);
      scale = Math.min(requested, limit / longest, maxBackdropPixels / longest,
        Math.sqrt(maxBackdropPixels / (area.width * area.height)));
      // Round down when constrained so a pair of round-ups can't exceed
      // the budget. A very thin but visible strip still needs one pixel.
      w = Math.max(1, Math.floor(area.width * scale));
      h = Math.max(1, Math.floor(area.height * scale));
    }
    if (art.width !== w || art.height !== h) {
      resizeCanvas(art, w, h);
      painting = undefined;
    }
    const dark = isDark();
    if (current !== revision) return;
    const increased = isIncreased();
    if (current !== revision) return;
    let solid;
    try {
      solid = paintSource(current, dark, backdrop);
      backdropError = false;
    } catch (error) {
      // The host can retire an image before the scheduled draw. Discard
      // both partial artwork and the last lens, retaining a healthy device
      // for the next invalidation. A replacement owns its own diagnostics.
      if (current !== revision) return;
      if (!backdropError) console.warn("Glassloom could not paint the backdrop", error);
      backdropError = true;
      cancelSetup();
      if (current !== revision) return;
      releaseCanvases();
      if (current === revision) report("Opaque · Backdrop unavailable","backdrop-error",explanations["backdrop-error"],null);
      return;
    } finally {
      // The painter or a scroll edge can revoke the source and then
      // continue drawing into the reset canvas before returning.
      if (current !== revision) clearBackdrop();
    }
    if (current !== revision) return;
    drawGlass(current, backdrop, scale, dark, increased, solid, reuseOutput);
  }
  function paintSource(current, dark, backdrop) {
    // Custom painters still get clean artwork and run in layer order.
    const hooks = backdropKey ? planHooks(layers) : null;
    const key = hooks === null ? undefined : backdropKey();
    if (current !== revision) return;
    if (key === undefined || !painting || !Object.is(key, painting.key) || dark !== painting.dark) {
      painting = undefined;
      paintBackdrop(art, dark);
      if (current !== revision) return;
    }
    const solid = disabled || opaque() || reduced.matches || (overlay && layers.length === 0);
    if (current !== revision) return;
    if (solid && pending) cancelSetup();
    if (!solid && !renderer && !failure && !pending) void prepare();
    if (current !== revision) return;
    if (key === undefined) {
      for (const layer of layers) {
        layer.backdrop?.(art, {dark, live: !solid && !!renderer, reduced: reduced.matches});
        if (current !== revision) return;
      }
      return solid;
    }
    let edges;
    if (hooks) {
      const state = {dark, live: !solid && !!renderer, reduced: reduced.matches};
      for (const plan of hooks) {
        const write = plan(art, state, backdrop);
        if (current !== revision) return;
        if (write) (edges ??= []).push(write);
      }
    }
    if (!painting || !sameEdges(edges, painting.edges)) {
      // A changed or removed fade needs a clean base. Never blend over
      // the previous frame or keep a second canvas to undo those writes.
      if (painting) {
        painting = undefined;
        paintBackdrop(art, dark);
        if (current !== revision) return;
      }
      if (edges) for (const edge of edges) paintEdge(art, edge);
      painting = {key, dark, edges};
    }
    return solid;
  }
  function drawGlass(current, backdrop, scale, dark, increased, solid, reuseOutput) {
    let visible = true, followSample = false;
    if (!solid && renderer) {
      try {
        const stack = [];
        const adapt = adaptiveMaterial ?? preference.enabled;
        tones?.begin();
        const labels = typeof adaptiveForeground === "function" ? adaptiveForeground() : adaptiveForeground;
        if (current !== revision) return;
        // Reuse this frame's layer measurements for labels on the targets
        // themselves. Descendant text still needs its own current bounds.
        const boxes = labels ? new Map() : undefined;
        const isActive = typeof active === "function" ? active() : active ?? true;
        if (current !== revision) return;
        let index = 0;
        for (const anchor of layers) {
          // A control can advance before this paint. Its invalidation then
          // joins this frame, so book the next geometry check after the
          // control has booked its next step. Translation alone produces
          // no ResizeObserver event to keep the two clocks in sync.
          // A timestamp can predate contact. Follow pending pickup even
          // when the first sample has zero lift and no visible layer.
          if (anchor.needsFrame?.()) {
            // Give the WebGL label fence first turn on the next frame.
            // Otherwise a moving label invalidates even a ready read
            // before its poll, starving the text until motion stops.
            if (webglBound && labels) followSample = true;
            else scheduleGeometry();
          }
          if (current !== revision) return;
          const enabled = !anchor.enabled || anchor.enabled();
          if (current !== revision) return;
          // A sibling can keep the canvas live while this material has
          // no submitted face. Its labels still need the solid palette.
          const box = enabled && !anchor.target.closest("[data-gl-fit] > [inert]") &&
            anchor.target.getBoundingClientRect();
          if (!box || !box.width || !box.height) {
            submittedTones[index++] = undefined;
            continue;
          }
          // Read the underlying artwork before drawing any glass. A lifted
          // selection follows its plate, even while it overhangs another tone.
          let layerDark = dark;
          if (anchor.toneSource) {
            layerDark = tones?.dark(anchor.toneSource,dark) ?? dark;
          } else if ((anchor.adaptiveMaterial ?? adapt) === true) {
            tones ??= trackMaterial(art);
            layerDark = tones.resolve(anchor.target,box,backdrop.frame,painting,dark);
          } else tones?.restore(anchor.target);
          submittedTones[index++] = layerDark;
          if (current !== revision) return;
          const finish = anchor.material(box, scale, layerDark);
          if (current !== revision) return;
          // Only the optical plate stretches. Keep label measurement and
          // event routing in the host's original coordinate system.
          const paint = anchor.paintBounds?.(box) ?? box;
          if (current !== revision) return;
          const x = paint.x - backdrop.frame.x, y = paint.y - backdrop.frame.y;
          boxes?.set(anchor.target, box);
          // A control can supply a default when the host hasn't calibrated
          // its surface. Explicit per-layer profiles still take precedence.
          stack.push({profiles:profiles ?? finish.defaultProfiles, active: isActive, ...finish, x, y,
            width: paint.width, height: paint.height, scale, dark:layerDark, contrast: increased});
        }
        if (current !== revision) return;
        if (tones && !tones.finish()) clearMaterial();
        // With the art canvas visible underneath, an empty overlay has
        // nothing to present. Discard the previous lens and its snapshot.
        visible = !overlay || stack.length > 0;
        // Material callbacks can change roles between frames. Switch
        // before drawing any part of a mixed stack, and stay general
        // through future restores. The controls remain usable meanwhile.
        if (renderer.useGeneral && stack.some(needsGeneral)) {
          preferStandalone = false;
          const upgrade = renderer.useGeneral;
          renderer = null;
          void prepare(undefined, upgrade);
        } else if (visible) {
          const targets = labels === true ? boxes.keys() : labels;
          if (targets) foreground ??= trackForeground(schedule, () => frame !== 0);
          const inspect = foreground?.inspect(targets, backdrop.frame, painting, boxes, foregroundTimeoutMs, foregroundHistory === true, tones, webglBound);
          visible = renderer.draw(art, stack, painting, inspect, reuseOutput, () => current === revision) !== false;
          if (current !== revision) {
            // A lazy label list may have started a read after revocation.
            // It will never be submitted, so retire it without a deadline.
            foreground?.clear();
            return;
          }
          if (visible && webglBound && !presentedWebGL && !attemptedRecovery) {
            if (pixelRatio === undefined && scale>1) renderer.confirmFrame(confirmed);
            else confirmed();
          }
        }
      } catch (error) {
        // A superseded callback cannot disable the replacement surface.
        if (current !== revision) return;
        fallback(error, webglBound && error?.webglOutOfMemory ? "webgl-memory" : undefined, scale);
      }
    }
    if (current !== revision) return;
    if (motion.size) {
      for (const animation of motion) {
        if (animation.playState !== "running") motion.delete(animation);
      }
      if (motion.size && renderer && !solid) followSample = true;
    }
    if (followSample) scheduleGeometry();
    // A finger may already be holding a tab while the pipeline links.
    // Carry the projection through the first live frame, but never
    // override explicit opaque mode or accessibility settings.
    present(visible && !solid && !!renderer, dark, increased,
      !solid && (pending || failure) ? scale : undefined);
    if (current !== revision) return;
    const backend = webgpuReason ? "WebGL 2" : "WebGPU";
    const mode = solid ? "Opaque" : failure ? (initialReason ? "Opaque · WebGL 2 unavailable" : "Opaque · WebGPU unavailable")
      : renderer ? backend + " · Shared glass shader" : "Checking " + backend + "…";
    const reason = solid ? null : failure;
    const detail = reason ? (webgpuReason ? explanations[webgpuReason] + " " : "") + explanations[reason]
      : !solid && renderer && webgpuReason ? "Using WebGL 2 because " + ({
          "webgpu-disabled": "WebGPU is disabled for this surface.",
          "no-adapter": "WebGPU offered no adapter.",
          "missing-api": "WebGPU is unavailable.",
          "device-request": "the adapter could not start a WebGPU device.",
          "webgpu-timeout": "WebGPU did not offer a device in time.",
          canvas: "the browser could not create a WebGPU canvas.",
        })[webgpuReason]
      : !solid && renderer && compatibility ? "Using a WebGPU compatibility adapter." : "";
    report(mode,reason,detail,!solid && renderer ? backend : null);
  }
  function report(mode,reason,detail,backend) {
    if (diagnostic && diagnostic.textContent !== detail) {
      diagnostic.textContent = detail;
      diagnostic.hidden = !detail;
    }
    onState({mode, available: !disabled && !reduced.matches && !failure && !backdropLost && !backdropError, canRetry:canRetry(reason), reason, detail,
      backend, webgpuReason});
  }
  function canRetry(reason) {
    return !!reason && reason === failure && reason !== "insecure-context" && reason !== "webgl-lost" &&
      !!paintBackdrop && !paused && !pending && !backdropLost && !reduced.matches;
  }
  function retry() {
    const current = revision;
    if (!canRetry(failure) || opaque() || current !== revision) return false;
    // An acquired context fixes the backend for the canvas lifetime.
    if (!webglBound) webgpuReason = initialReason;
    failure = null;
    schedule();
    return true;
  }
  // A padding change can grow the glass edge without resizing the
  // content, or move child lenses inside a fixed border box. One observer
  // can only watch one box per target. Both coalesce into the same frame.
  const content = new ResizeObserver(scheduleGeometry);
  const borders = new ResizeObserver(scheduleGeometry);
  // A CSS press or reveal can move glass without resizing its box. Follow
  // only geometric animations, using the same clock as gesture updates.
  const motion = new Set();
  let movingNodes = new Set();
  function followMotion(event) {
    if (event.target !== event.currentTarget || event.pseudoElement) return;
    for (const animation of event.target.getAnimations()) {
      if (!motion.has(animation) && movesGeometry(animation)) motion.add(animation);
    }
    if (motion.size && renderer) scheduleGeometry();
  }
  function watchMotion(stack) {
    const nodes = new Set();
    for (const layer of stack) {
      // A shared wrapper moves the artwork and the lens together.
      for (let node = layer.target; node && !nodes.has(node) && !node.contains(art);
           node = node.assignedSlot || node.parentElement || node.getRootNode().host) nodes.add(node);
    }
    for (const name of ["transitionstart","animationstart"]) {
      for (const node of movingNodes) if (!nodes.has(node)) node.removeEventListener(name,followMotion);
      for (const node of nodes) if (!movingNodes.has(node)) node.addEventListener(name,followMotion);
    }
    for (const animation of motion) if (!nodes.has(animation.effect?.target)) motion.delete(animation);
    movingNodes = nodes;
  }
  // Keep one pair per element, even when several layers share a control.
  // Reordering layers or replacing an optical finish preserves the watchers.
  let observed = new Set();
  function observeLayers(stack) {
    watchMotion(stack);
    const targets = new Set([art]);
    for (const layer of stack) targets.add(layer[resizeSource] ?? layer.target);
    for (const target of observed) {
      if (targets.has(target)) continue;
      content.unobserve(target);
      borders.unobserve(target);
    }
    for (const target of targets) {
      if (observed.has(target)) continue;
      content.observe(target);
      borders.observe(target,{box:"border-box"});
    }
    observed = targets;
  }
  observeLayers(layers);
  for (const anchor of layers) anchor.observeGeometry?.(scheduleGeometry);
  const events = new AbortController();
  const preference = watchMaterial(doc, () => {
    if (adaptiveMaterial===undefined) schedule();
  }, events.signal);
  const options = {signal: events.signal};
  // Canvas 2D can lose its backing store independently of the GPU. Do
  // not prevent the browser's default restoration or discard a healthy
  // renderer. The next frame must upload fresh pixels even for a stable key.
  art.addEventListener("contextlost", () => {
    backdropLost = true;
    revision++;
    painting = undefined;
    cancelSetup();
    win.cancelAnimationFrame(frame);
    frame = 0;
    if (!paused && paintBackdrop) present(false);
    syncBackdrop();
  }, options);
  art.addEventListener("contextrestored", () => {
    backdropLost = false;
    painting = undefined;
    schedule();
  }, options);
  canvas.addEventListener("webglcontextlost", event => {
    if (!webgpuReason) return;
    event.preventDefault();
    // A cold loss before the first frame should not repeat the exact
    // same high-density allocation and fill. Keep logical geometry and
    // every lens, and leave an explicit application pixel ratio alone.
    if (!presentedWebGL && pixelRatio === undefined) recoveryScale = 1;
    cancelSetup();
    fallback(null, "webgl-lost");
  }, options);
  canvas.addEventListener("webglcontextrestored", () => {
    if (failure !== "webgl-lost") return;
    // Only offer Retry once the browser can accept a new program.
    restoringWebGL = claimRecovery();
    failure = restoringWebGL ? null : "webgl-recovery-limit";
    schedule();
  }, options);
  function invalidate() {
    schedule();
    if (!frame && !events.signal.aborted) refreshSolid();
  }
  for (const pref of [dark, contrast, reduced]) pref.addEventListener("change", invalidate, options);
  const unsubscribe = profiles?.subscribe(schedule);
  if (typeof active === "function") {
    win.addEventListener("focus", schedule, options);
    win.addEventListener("blur", schedule, options);
  }
  let watchingScale = false;
  function followDisplay() {
    if (pixelRatio !== undefined || watchingScale) return;
    watchingScale = true;
    watchScale(win, () => { if (pixelRatio === undefined) schedule(); }, events.signal);
  }
  followDisplay();
  win.addEventListener("resize", scheduleGeometry, options);
  // A keyboard can pan or resize just the visual viewport. The host may
  // move a lens without resizing it or scrolling the document. Coalesce
  // these signals with layout changes and reuse unchanged GPU output.
  win.visualViewport?.addEventListener("resize", scheduleGeometry, options);
  win.visualViewport?.addEventListener("scroll", scheduleGeometry, options);
  win.navigator.virtualKeyboard?.addEventListener("geometrychange", scheduleGeometry, options);
  // Element scroll events do not bubble or cross shadow boundaries. Follow
  // only the roots on the path from a measured box to the registered source.
  const scrollOptions = {passive:true,capture:true};
  let scrollScopes = new Set();
  function observeScroll() {
    const next = new Set();
    if (scrollSource) next.add(scrollSource);
    const boundary = scrollSource === win ? doc : scrollSource;
    if (boundary?.nodeType) {
      const roots = [];
      for (let node of observed) {
        roots.length = 0;
        while (node && node !== boundary) {
          if (node.nodeType === 11 && node.host) {
            if (next.has(node)) break;
            roots.push(node);
            node = node.host;
          } else node = node.assignedSlot || node.parentNode;
        }
        if (node) for (const root of roots) next.add(root);
      }
    }
    for (const scope of scrollScopes) {
      if (!next.has(scope)) scope.removeEventListener("scroll",scheduleGeometry,scrollOptions);
    }
    for (const scope of next) {
      if (!scrollScopes.has(scope)) scope.addEventListener("scroll",scheduleGeometry,scrollOptions);
    }
    scrollScopes = next;
  }
  observeScroll();
  // A panel replacement or budget change doesn't change the canvas context.
  // Keep the renderer, its pending setup, and any valid keyed artwork alive.
  function setLayout(next) {
    if (events.signal.aborted) return;
    const ratio = "pixelRatio" in next ? next.pixelRatio : pixelRatio;
    const budget = "maxBackdropPixels" in next ? next.maxBackdropPixels ?? defaultPixelBudget : maxBackdropPixels;
    const margin = "viewportMargin" in next ? next.viewportMargin : viewportMargin;
    const timeout = "startupTimeoutMs" in next ? next.startupTimeoutMs ?? defaultStartupTimeout : startupTimeoutMs;
    const readTimeout = "foregroundTimeoutMs" in next ? next.foregroundTimeoutMs ?? defaultForegroundTimeout : foregroundTimeoutMs;
    const remember = "foregroundHistory" in next ? next.foregroundHistory === true : foregroundHistory;
    const adapt = "adaptiveMaterial" in next ? next.adaptiveMaterial : adaptiveMaterial;
    const labels = "adaptiveForeground" in next ? next.adaptiveForeground : adaptiveForeground;
    const scroll = "scrollSource" in next ? next.scrollSource : scrollSource;
    const stack = next.layers ?? layers;
    validateMaterial(adapt);
    validateResolution(ratio, budget, margin);
    validateTimeout(timeout);
    validateTimeout(readTimeout, "foreground");
    if (stack !== layers && (!Array.isArray(stack) || stack.some(layer => layer?.target?.nodeType !== 1))) {
      throw new TypeError("Expected an array of layers with element targets");
    }
    if (scroll != null && (typeof scroll.addEventListener !== "function" || typeof scroll.removeEventListener !== "function")) {
      throw new TypeError("Expected a scroll event source");
    }
    // A new policy applies to the next attempt. Layout edits must not
    // repeatedly extend a pending driver's deadline.
    startupTimeoutMs = timeout;
    foregroundTimeoutMs = readTimeout;
    if (margin !== viewportMargin) {
      viewportMargin = margin;
      watchViewport();
    }
    if (stack === layers && scroll === scrollSource && ratio === pixelRatio && budget === maxBackdropPixels &&
        labels === adaptiveForeground && remember === foregroundHistory && adapt === adaptiveMaterial) return;
    revision++;
    if (adapt !== adaptiveMaterial || stack !== layers) {
      clearMaterial();
      adaptiveMaterial = adapt;
    }
    if (labels !== adaptiveForeground || remember !== foregroundHistory || (stack !== layers && labels === true)) {
      foregroundHistory = remember;
      foreground?.clear();
      if (!labels) foreground = undefined;
      adaptiveForeground = labels;
    }
    if ("pixelRatio" in next) recoveryScale = Infinity;
    pixelRatio = ratio;
    followDisplay();
    maxBackdropPixels = budget;
    if (scroll !== scrollSource || stack !== layers) {
      if (stack !== layers) observeLayers(stack);
      scrollSource = scroll;
      observeScroll();
    }
    if (stack !== layers) {
      const old = layers;
      layers = stack;
      submittedTones.length = 0;
      solidLayers = undefined;
      foreground?.clear();
      // Don't leave a stale lens over a detached tool. The next paint
      // decides whether to reuse or release the current frame textures.
      if (showing) canvas.hidden = true;
      // A destroy hook can itself change the stack or revoke the artwork.
      const retained = new Set(stack);
      // A media listener can replace layers before the scheduled paint.
      // Retiring plates may stay visible after they stop receiving frames.
      syncSolidPreferences();
      // Cover removed plates before a destroy hook can reuse their elements.
      // Present the incoming stack last so same-target replacements win.
      for (const layer of old) {
        if (!retained.has(layer)) layer[coverMaterial]?.(shownDark, shownContrast);
      }
      for (const layer of stack) layer[coverMaterial]?.(shownDark, shownContrast);
      for (const layer of old) {
        if (!retained.has(layer) && (layers === stack || !layers.includes(layer))) layer.destroy?.();
      }
      // A replacement can inherit the same target. Snapshot its styles
      // only after the previous layer has restored the application values.
      if (layers === stack && !events.signal.aborted) {
        for (const layer of stack) layer.observeGeometry?.(scheduleGeometry);
      }
    }
    schedule();
  }
  // A hidden tab can freeze before it becomes visible again. Keep compiled
  // pipelines for a short absence, but release the device on freeze or exit.
  // Each owner clears only its own reason for stopping.
  function syncActivity() {
    const next = suspended || outside || doc.hidden || pageHidden || frozen;
    if (pageHidden || frozen) {
      renderer?.destroy();
      renderer = null;
    }
    if (next === paused) return;
    paused = next;
    if (paused) stopFrames();
    else syncBackdrop();
  }
  // Observe the CSS-sized artwork. The output canvas is hidden until
  // first presentation and could never wake itself. Keep a visible frame
  // during a margin change until the new observer reports its first entry.
  function watchViewport() {
    viewport?.disconnect();
    viewport = undefined;
    if (viewportMargin !== undefined && typeof win.IntersectionObserver === "function") {
      const observer = viewport = new win.IntersectionObserver(entries => {
        if (observer !== viewport || events.signal.aborted) return;
        outside = !entries[entries.length - 1].isIntersecting;
        syncActivity();
      }, {rootMargin:viewportMargin + "px"});
      observer.observe(art);
    } else outside = false;
    syncActivity();
  }
  doc.addEventListener("visibilitychange", syncActivity, options);
  doc.addEventListener("freeze", () => { frozen = true; syncActivity(); }, options);
  doc.addEventListener("resume", () => { frozen = false; syncActivity(); }, options);
  win.addEventListener("pagehide", () => { pageHidden = true; syncActivity(); }, options);
  win.addEventListener("pageshow", () => { pageHidden = false; syncActivity(); }, options);
  present(false, isDark(), isIncreased());
  watchViewport();
  schedule();
  // A newly interactive page may wait several hundred ms for its first
  // animation callback. Let a small, ready backdrop start in this turn
  // after the caller has mounted the controls and can revoke or suspend.
  // Resume and subsequent redraws stay frame-paced.
  if (eager && frame) {
    const initial = frame;
    win.queueMicrotask(() => {
      if (frame !== initial || paused || backdropLost || events.signal.aborted) return;
      win.cancelAnimationFrame(initial);
      earlyPaint = true;
      try { paint(); }
      finally { earlyPaint = false; }
    });
  }
  return {
    invalidate,
    invalidateLayout: scheduleGeometry,
    retry,
    setBackdrop,
    setLayout,
    setSuspended(value) {
      if (events.signal.aborted) return;
      if (typeof value !== "boolean") throw new TypeError("Expected a boolean suspension state");
      suspended = value;
      syncActivity();
    },
    destroy() {
      if (events.signal.aborted) return;
      paintBackdrop = backdropKey = undefined;
      events.abort();
      for (const scope of scrollScopes) scope.removeEventListener("scroll",scheduleGeometry,scrollOptions);
      scrollScopes.clear();
      viewport?.disconnect();
      content.disconnect();
      borders.disconnect();
      watchMotion([]);
      observed.clear();
      unsubscribe?.();
      paused = true;
      renderer?.destroy();
      renderer = null;
      stopFrames();
      for (const layer of layers) layer.destroy?.();
    },
  };
}

// Match one solid DOM group to one lens in the host's ordered surface.
// Controls keep their own readable fill until a live frame is presented.
export function editorLayer(target, finish) {
  return styledEditorLayer(target, (box, scale, dark) => finish?.(box, scale, dark));
}

export function styledEditorLayer(target, finish) {
  // The dock's hit geometry stays fixed while its inner lens stretches.
  const face = target.firstElementChild;
  const lens = face?.classList.contains("gl-selection-face") ? face : target;
  return {...styledShape(lens, finish),
    present({live}) { target.toggleAttribute("data-gl-live", live); },
    destroy() { target.removeAttribute("data-gl-live"); }};
}
