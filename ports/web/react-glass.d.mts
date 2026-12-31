import type {RefObject} from "react";
import type {IconRailHandle} from "./react.mjs";

export interface EditorBackdrop {
  /** Paint only approved artwork or a neutral background. Fill the canvas opaquely. */
  paintBackdrop(canvas: HTMLCanvasElement, dark: boolean): void;
  /** Change the key before invalidating a changed image. Omit for a live painter. */
  backdropKey?: () => unknown;
}
export interface EditorGlassState {
  mode: string;
  backend: "WebGPU" | "WebGL 2" | null;
  available: boolean;
  /** A manual retry can start a new attempt on this surface. */
  canRetry: boolean;
  reason: string | null;
  detail: string;
  webgpuReason: string | null;
}
export interface EditorGlassControls {
  /** Request a fresh frame even when the keyed composition is unchanged. */
  invalidate(): void;
  /** Recheck layout, reusing the displayed frame when every keyed layer matches. */
  invalidateLayout(): void;
  /** Request a new renderer after failure. Returns false when no retry was accepted. */
  retry(): boolean;
  /** Immediately clear both canvases and revoke this backdrop for the life of the hook. */
  revoke(): void;
}
export function useEditorGlass(options: {
  art: RefObject<HTMLCanvasElement | null>;
  canvas: RefObject<HTMLCanvasElement | null>;
  layers: readonly RefObject<HTMLElement | IconRailHandle | null>[];
  scrollSource?: RefObject<HTMLElement | null>;
  /** Keep the object stable across renders. Pass null to remove its pixels. */
  backdrop: EditorBackdrop | null;
  strength?: number;
  /** Defaults to system appearance and the active display's pixel ratio. */
  appearance?: "light" | "dark";
  increaseContrast?: boolean;
  /** Switch each layer's material and ink with the local backdrop. Omit to inherit the document setting. */
  adaptiveMaterial?: boolean;
  /** Sample finished glass under these labels, or pass true for all layer targets. Off by default. */
  adaptiveForeground?: boolean | readonly RefObject<HTMLElement | null>[];
  /** Deadline for the next label read in milliseconds. Default 2000. Zero disables the deadline. */
  foregroundTimeoutMs?: number;
  /** Reuse contrast on recurring immutable backdrop keys. Off by default. */
  foregroundHistory?: boolean;
  pixelRatio?: number;
  /** Maximum backdrop pixels, independent of the CSS size. Defaults to 4096 × 4096. */
  maxBackdropPixels?: number;
  /** Pause outside the viewport plus this many CSS pixels. Zero waits for intersection. */
  viewportMargin?: number;
  /** Start the first paint after mount in a microtask. Later paints remain frame-paced. */
  eager?: boolean;
  /** Per-backend startup deadline for the next attempt. Default 15000 ms. Zero disables the deadline. */
  startupTimeoutMs?: number;
  /** Solid controls can still paint artwork. Use revoke() before entering a protected tool. */
  opaque?: boolean;
  suspended?: boolean;
  onState?: (state: EditorGlassState) => void;
}): EditorGlassControls;
