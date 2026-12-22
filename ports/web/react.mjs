"use client";

// Optional entry point. The plain ESM controls never import React or React DOM.
import {createElement, useImperativeHandle, useLayoutEffect, useMemo, useRef, useState} from "react";
import {createPortal} from "react-dom";
import {mountIconRail} from "./icon-rail.mjs";
import {mountEditorLayout, mountPrecisionField} from "./editor.mjs";

// Only committed renders may supply callbacks to a live DOM controller.
function useCommitted(value) {
  const ref = useRef(value);
  useLayoutEffect(() => { ref.current = value; });
  return ref;
}

function sameCatalog(a, b) {
  if (a === b) return true;
  return a.length === b.length && a.every((item, i) => {
    const next = b[i];
    return item === next || (item.id === next.id && item.icon === next.icon &&
      item.label === next.label && item.group === next.group &&
      (item.aliases === next.aliases || (item.aliases?.length === next.aliases?.length &&
        item.aliases.every((alias,j) => alias === next.aliases[j]))));
  });
}

export function IconRail(props) {
  const {items, strings, selected, icon, section = false, delay, breakpoints, container, ref} = props;
  const host = useRef(null), current = useRef(null);
  const committed = useCommitted(props);
  const [slots,setSlots] = useState([]);
  useLayoutEffect(() => () => {
    current.current?.controller.destroy();
    current.current = null;
  }, []);
  useLayoutEffect(() => {
    const root = host.current;
    const box = container?.current ?? root.parentElement;
    const old = current.current;
    // Inline arrays, strings and callbacks are common in an editor. Replacing
    // the modal on each keystroke would lose focus, scroll and composition.
    if (old && old.box === box && old.section === section && old.delay === delay &&
        ["tablet","wide","shortHeight","shortWidth"].every(k => old.breakpoints?.[k] === breakpoints?.[k]) &&
        ["title","browse","search","close"].every(k => old.strings[k] === strings[k])) {
      if (!sameCatalog(old.items,items)) {
        old.controller.setItems(items);
        old.publish();
      } else if (old.items !== items) items.forEach((item,i) => {
        if (!!item.disabled !== !!old.items[i].disabled) old.controller.setDisabled(item.id,!!item.disabled);
      });
      old.items = items;
      if (!old.controller.update(selected)) old.controller.update(null);
      return;
    }
    old?.controller.destroy();
    let next = [], serial = 0;
    function publish() {
      // Dispose portals for removed commands without remounting icons
      // that survived a reorder. Keep React's previous snapshot immutable.
      next = next.filter(({node}) => node.closest(".gl-rail,.gl-index"));
      setSlots(next.slice());
    }
    const controller = mountIconRail(root, {
      items,selected,section,delay,breakpoints,container:box,
      strings:{...strings,count:(shown,total) => committed.current.strings.count(shown,total)},
      onChoose:id => committed.current.onChoose(id),
      onIndexReady:publish,
      icon(key) {
        const node = root.ownerDocument.createElement("span");
        node.className = "gl-rail-icon";
        next.push({node,key,id:serial++});
        return node;
      },
    });
    current.current = {controller,items,strings,box,section,delay,breakpoints,publish};
    setSlots(next.slice());
  });
  useImperativeHandle(ref, () => ({
    get rail() { return current.current?.controller.rail; },
    get launcher() { return current.current?.controller.launcher; },
    open() { current.current?.controller.open(); },
    dismiss() { current.current?.controller.dismiss(); },
  }), []);
  // Portals keep app icon components in the same React tree, including
  // the dialog outside the editor's scroll clip. No extra roots or HTML.
  const glyphs = useMemo(() => slots.map(({node,key,id}) => createPortal(icon(key),node,id)), [slots,icon]);
  return createElement("div",{ref:host,className:"gl-rail-slot"},glyphs);
}

export function PrecisionField(props) {
  const {ref,label,unit,min,max,step,value,resetValue,commitOnBlur,resetLabel,invalidLabel} = props;
  const host = useRef(null), field = useRef(null);
  const committed = useCommitted(props);
  useLayoutEffect(() => {
    const controller = field.current = mountPrecisionField(host.current, {
      label,unit,min,max,step,value:committed.current.value,resetValue,commitOnBlur,resetLabel,invalidLabel,
      onPreview:n => committed.current.onPreview?.(n),
      onCommit:n => committed.current.onCommit(n),
      onCancel:n => (committed.current.onCancel ?? committed.current.onPreview)?.(n),
    });
    return () => { field.current = null; controller.destroy(); };
  }, [label,unit,min,max,step,resetValue,commitOnBlur,resetLabel,invalidLabel,committed]);
  useLayoutEffect(() => {
    // Echoes of the committed number must not replace a draft such as "1.".
    if (field.current.value !== value && !field.current.update(value))
      throw new RangeError("Expected a precision value within the range and step");
  });
  useImperativeHandle(ref, () => ({
    get text() { return field.current?.text; },
    get range() { return field.current?.range; },
    commit() { return field.current?.commit() ?? false; },
    cancel() { field.current?.cancel(); },
  }), []);
  return createElement("div",{ref:host,className:"gl-precision-slot"});
}

export function useEditorLayout(root, {writing,breakpoints,onChange} = {}) {
  const callback = useCommitted(onChange);
  const {tablet,wide,shortWidth,shortHeight} = breakpoints ?? {};
  useLayoutEffect(() => {
    const layout = mountEditorLayout(root.current, {writing,breakpoints,onChange:space => callback.current?.(space)});
    return () => layout.destroy();
  }, [root,writing,tablet,wide,shortWidth,shortHeight,callback]);
}
