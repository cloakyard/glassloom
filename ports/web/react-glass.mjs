"use client";

// Separate from the solid controls so a document-only app need not bundle
// a shader, request a graphics device or supply any content to a canvas.
import {useLayoutEffect, useMemo, useRef, useState} from "react";
import {editorLayer, mountSurface} from "./surface.mjs";
import {loadShader} from "./shader.mjs";

// Refs can change even when the caller reuses the same array. Compare live
// nodes in paint order without allocating a new stack on every keystroke.
function resolveTargets(refs, previous) {
  let count = 0, next;
  for (const {current} of refs) {
    if (!current) continue;
    const target = "rail" in current ? current.rail : current;
    if (!target) continue;
    if (!next && previous?.[count] !== target) next = previous?.slice(0,count) ?? [];
    next?.push(target);
    count++;
  }
  return next ?? (previous?.length === count ? previous : previous?.slice(0,count) ?? []);
}

function editorLayers(view) {
  return view.targets.map(target => editorLayer(target,() => ({strength:view.strength})));
}

export function useEditorGlass({art,canvas,layers,scrollSource,backdrop,
  strength,opaque = false,suspended = false,pixelRatio,maxBackdropPixels,viewportMargin,startupTimeoutMs,eager = false,
  appearance,increaseContrast = false,adaptiveMaterial,adaptiveForeground = false,foregroundTimeoutMs,foregroundHistory = false,onState}) {
  const active = useRef(null), authorized = useRef(null);
  const [revoked] = useState(() => new WeakSet());
  const controls = useMemo(() => ({
    invalidate() { active.current?.surface.invalidate(); },
    invalidateLayout() { active.current?.surface.invalidateLayout(); },
    retry() { return active.current?.surface.retry() ?? false; },
    revoke() {
      // File replacement and protected tools must not wait for a React
      // transition. A pending commit cannot re-authorize the same source.
      // An editor can detach both canvases while replacing a document.
      // In that gap there is no surface, but the permission still exists.
      if (!authorized.current) return;
      revoked.add(authorized.current);
      authorized.current = null;
      const view = active.current;
      if (!view) return;
      view.source = null;
      view.surface.setBackdrop(null);
    },
  }), [revoked]);

  useLayoutEffect(() => () => {
    active.current?.surface.destroy();
    active.current = null;
    authorized.current = null;
  }, []);
  useLayoutEffect(() => {
    // Resolve refs after child layout effects. The host may replace one
    // panel while leaving the art, canvas and ref objects in place.
    const scroll = scrollSource?.current;
    let view = active.current;
    const source = authorized.current = backdrop && !revoked.has(backdrop) ? backdrop : null;
    if (view && (view.art !== art.current || view.canvas !== canvas.current)) {
      view.surface.destroy();
      active.current = view = null;
    }
    if (!art.current || !canvas.current) return;
    const targets = resolveTargets(layers,view?.targets);
    const labels = Array.isArray(adaptiveForeground)
      ? resolveTargets(adaptiveForeground, Array.isArray(view?.labels) ? view.labels : undefined)
      : adaptiveForeground;
    if (!view) {
      view = {art:art.current,canvas:canvas.current,targets,scroll,strength,opaque,onState,source,
        pixelRatio,maxBackdropPixels,viewportMargin,startupTimeoutMs,appearance,increaseContrast,adaptiveMaterial,labels,foregroundTimeoutMs,foregroundHistory};
      view.surface = mountSurface({
        art:view.art,canvas:view.canvas,scrollSource:scroll,shader:loadShader,overlay:true,preferStandalone:true,
        pixelRatio,maxBackdropPixels,viewportMargin,startupTimeoutMs,eager,appearance:() => view.appearance,
        adaptiveMaterial,adaptiveForeground:labels,foregroundTimeoutMs,foregroundHistory,
        increaseContrast:() => view.increaseContrast,
        layers:editorLayers(view),
        paintBackdrop:source?.paintBackdrop,backdropKey:source?.backdropKey,
        opaque:() => view.opaque,onState:state => view.onState?.(state),
      });
      active.current = view;
      if (suspended) view.surface.setSuspended(true);
      if (!source) view.surface.setBackdrop(null);
      return;
    }
    const changed = strength !== view.strength || opaque !== view.opaque ||
      appearance !== view.appearance || increaseContrast !== view.increaseContrast;
    view.appearance = appearance;
    view.increaseContrast = increaseContrast;
    view.onState = onState;
    view.strength = strength;
    view.opaque = opaque;
    view.surface.setSuspended(suspended);
    if (view.targets !== targets || view.scroll !== scroll ||
        view.pixelRatio !== pixelRatio || view.maxBackdropPixels !== maxBackdropPixels ||
        view.viewportMargin !== viewportMargin || view.startupTimeoutMs !== startupTimeoutMs || view.labels !== labels || view.adaptiveMaterial !== adaptiveMaterial ||
        view.foregroundTimeoutMs !== foregroundTimeoutMs || view.foregroundHistory !== foregroundHistory) {
      const replace = view.targets !== targets;
      view.targets = targets;
      view.scroll = scroll;
      view.pixelRatio = pixelRatio;
      view.maxBackdropPixels = maxBackdropPixels;
      view.viewportMargin = viewportMargin;
      view.startupTimeoutMs = startupTimeoutMs;
      view.adaptiveMaterial = adaptiveMaterial;
      view.labels = labels;
      view.foregroundTimeoutMs = foregroundTimeoutMs;
      view.foregroundHistory = foregroundHistory;
      view.surface.setLayout({layers:replace ? editorLayers(view) : undefined,
        scrollSource:scroll,pixelRatio,maxBackdropPixels,viewportMargin,startupTimeoutMs,
        adaptiveMaterial,adaptiveForeground:labels,foregroundTimeoutMs,foregroundHistory});
    }
    if (view.source !== source) {
      view.source = source;
      view.surface.setBackdrop(source);
    } else if (changed) view.surface.invalidate();
  });
  return controls;
}
