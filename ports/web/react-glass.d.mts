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
  reason: string | null;
  detail: string;
  webgpuReason: string | null;
}
export interface EditorGlassControls {
  invalidate(): void;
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
  pixelRatio?: number;
  /** Maximum backdrop pixels, independent of the CSS size. Defaults to 4096 × 4096. */
  maxBackdropPixels?: number;
  /** Solid controls can still paint artwork. Use revoke() before entering a protected tool. */
  opaque?: boolean;
  suspended?: boolean;
  onState?: (state: EditorGlassState) => void;
}): EditorGlassControls;
