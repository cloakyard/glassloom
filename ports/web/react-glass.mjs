"use client";

// Separate from the solid controls so a document-only app need not bundle
// a shader, request a graphics device or supply any content to a canvas.
import {useLayoutEffect, useMemo, useRef, useState} from "react";
import {editorLayer, loadShader, mountSurface} from "./index.mjs";

export function useEditorGlass({art,canvas,layers,scrollSource,backdrop,
  strength,opaque = false,suspended = false,pixelRatio,maxBackdropPixels,
  appearance,increaseContrast = false,onState}) {
  const active = useRef(null), authorized = useRef(null);
  const [revoked] = useState(() => new WeakSet());
  const controls = useMemo(() => ({
    invalidate() { active.current?.surface.invalidate(); },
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
    const targets = layers.map(({current}) => current?.rail ?? current).filter(Boolean);
    const scroll = scrollSource?.current;
    let view = active.current;
    const source = authorized.current = backdrop && !revoked.has(backdrop) ? backdrop : null;
    if (view && (view.art !== art.current || view.canvas !== canvas.current || view.scroll !== scroll ||
        view.pixelRatio !== pixelRatio || view.maxBackdropPixels !== maxBackdropPixels ||
        (view.appearance == null) !== (appearance == null) ||
        view.targets.length !== targets.length || targets.some((el,i) => view.targets[i] !== el))) {
      view.surface.destroy();
      active.current = view = null;
    }
    if (!art.current || !canvas.current) return;
    if (!view) {
      view = {art:art.current,canvas:canvas.current,targets,scroll,strength,opaque,onState,source,
        pixelRatio,maxBackdropPixels,appearance,increaseContrast};
      view.surface = mountSurface({
        art:view.art,canvas:view.canvas,scrollSource:scroll,shader:loadShader,overlay:true,
        pixelRatio,maxBackdropPixels,appearance:appearance ? () => view.appearance : undefined,
        increaseContrast:() => view.increaseContrast,
        layers:targets.map(target => editorLayer(target,() => ({strength:view.strength}))),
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
    if (view.source !== source) {
      view.source = source;
      view.surface.setBackdrop(source);
    } else if (changed) view.surface.invalidate();
  });
  return controls;
}
