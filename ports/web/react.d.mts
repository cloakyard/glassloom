import type {ReactElement, Ref, RefObject} from "react";

export type EditorSpace = "phone" | "short" | "tablet" | "wide";
export type EditorBreakpoints = Partial<Record<"tablet" | "wide" | "shortWidth" | "shortHeight", number>>;
export interface RailItem<Id extends string = string, Icon extends string = string> {
  readonly id: Id;
  readonly label: string;
  readonly icon: Icon;
  readonly group?: string;
  readonly aliases?: readonly string[];
  readonly disabled?: boolean;
}
export interface IconRailHandle {
  readonly rail: HTMLElement;
  readonly launcher: HTMLButtonElement;
  open(): void;
  dismiss(): void;
}
export interface IconRailProps<Id extends string = string, Icon extends string = string> {
  ref?: Ref<IconRailHandle>;
  items: readonly RailItem<Id,Icon>[];
  strings: {
    title: string;
    browse: string;
    search: string;
    close: string;
    count(shown: number, total: number): string;
  };
  icon: (name: Icon | "Search" | "X") => ReactElement;
  selected?: NoInfer<Id> | null;
  onChoose: (id: Id) => void;
  section?: boolean;
  delay?: number;
  breakpoints?: EditorBreakpoints;
  /** Defaults to the parent box. Pass a wider editor ref inside a narrow slot. */
  container?: RefObject<HTMLElement | null>;
}
export function IconRail<const Id extends string, const Icon extends string>(
  props: IconRailProps<Id,Icon>
): ReactElement;

export interface PrecisionFieldHandle {
  readonly text: HTMLInputElement;
  readonly range: HTMLInputElement;
  commit(): boolean;
  cancel(): void;
}
export interface PrecisionFieldProps {
  ref?: Ref<PrecisionFieldHandle>;
  label: string;
  unit: string;
  min: number;
  max: number;
  step: number;
  /** The last committed value. Keep previews in separate application state. */
  value: number;
  resetValue?: number;
  commitOnBlur?: boolean;
  resetLabel?: string;
  invalidLabel?: string;
  onCommit: (value: number) => void;
  onPreview?: (value: number) => void;
  onCancel?: (value: number) => void;
}
export function PrecisionField(props: PrecisionFieldProps): ReactElement;
export function useEditorLayout(root: RefObject<HTMLElement | null>, options?: {
  writing?: boolean;
  breakpoints?: EditorBreakpoints;
  onChange?: (space: EditorSpace) => void;
}): void;
