import {canShowFocus,disabledRegion,touchActivation,trackComposition} from "./contact.mjs";
import {availableArea,revealItem} from "./editing-viewport.mjs";
import {menuAnchor,menuMotion,menuMovement,menuRect,touchMenuPosition,watchMenuAnchor,watchMenuExit} from "./menu-motion.mjs";

// Compose menus without mutating the host's original groups.
export function placeCommandGroup(groups, anchor, position, group) {
  const index = groups.findIndex(item => item.id === anchor);
  if (index < 0 || !["before","after","replace"].includes(position)) throw new RangeError("Invalid command placement");
  const result = [...groups];
  result.splice(index + Number(position === "after"), Number(position === "replace"), group);
  if (new Set(result.map(item => item.id)).size !== result.length) throw new Error("Duplicate command group");
  return result;
}

// One private clipboard per command set. The target supplies a text model
// and mounted editor, so selection and history follow the focused field.
export function textEditingCommands() {
  let clipboard = "";
  const selected = model => model.selection.start !== model.selection.end;
  function copy(model) {
    const {start,end} = model.selection;
    clipboard = model.text.slice(start,end);
  }
  function command(id, label, shortcut, available, action) {
    return {id, label, shortcut,
      enabled: target => !!target?.model && available(target.model),
      run: target => target.editor.run(model => action(model,target.editor.singleLine))};
  }
  return [
    {id:"history", items:[
      command("undo","Undo","Ctrl+Z", m => m.canUndo, m => m.undo()),
      command("redo","Redo","Ctrl+Shift+Z", m => m.canRedo, m => m.redo()),
    ]},
    {id:"selection", items:[
      command("cut","Cut","Ctrl+X", selected, m => { copy(m); m.replace(""); }),
      command("copy","Copy","Ctrl+C", selected, copy),
      command("paste","Paste","Ctrl+V", () => true, (m,singleLine) => {
        // Match the native single-line editor before recording history.
        // Assigning line breaks to an input silently strips them, moving
        // its caret away from the model. Keep the original for text areas.
        if (clipboard) m.replace(singleLine ? clipboard.replace(/[\r\n\t]/g," ") : clipboard);
      }),
      command("select","Select All","Ctrl+A", m => !!m.text, m => m.select(0,m.text.length)),
    ]},
  ];
}

function chord(event) {
  return [event.ctrlKey && "Ctrl", event.metaKey && "Meta", event.altKey && "Alt",
    event.shiftKey && "Shift", event.key.toUpperCase()].filter(Boolean).join("+");
}

// Keep the normal Menu origin until it would put an action on top of a
// different opener. Work in viewport coordinates, including wrapped bars.
function avoidOverlap(panel,width,height,box,anchor,trigger,buttons,bar,zoom,movement) {
  let top = anchor.top, bottom = anchor.bottom, collision = false;
  for (const button of buttons) {
    if (trigger===button || !bar.contains(button)) continue;
    const sibling = menuAnchor(button);
    movement.watch(button,sibling);
    const r = menuRect(sibling,zoom);
    if (!r.width || !r.height || r.right<=panel.left || r.left>=panel.left+width ||
        r.bottom<=box.top || r.top>=box.bottom || getComputedStyle(button).visibility!=="visible") continue;
    top = Math.min(top,r.top);
    bottom = Math.max(bottom,r.bottom);
    if (r.top<panel.top+height && r.bottom>panel.top) collision = true;
  }
  if (!collision) return;
  // Keep a complete row and its padding. If the bar fills the viewport
  // there is no usable detached panel, so retain the native placement.
  const gap = 6, above = top-gap-box.top, below = box.bottom-bottom-gap;
  const up = height>below && above>below;
  const room = Math.floor(up ? above : below);
  if (room<Math.min(60,height)) return;
  if (height>room) panel.maxHeight = room;
  panel.top = up ? top-gap-Math.min(height,room) : bottom+gap;
  panel.detached = true;
}

// The editor needs its command set to see shortcuts before its own key
// listener. In capture order an outer app sees the same key first. Let
// the nearest binding own the key, even when disabled. Other shortcuts
// still reach their application.
const commandRoots = new WeakMap(), shadows = new WeakMap();
function claimScope(root,keys,signal) {
  const sets = commandRoots.get(root) ?? new Set();
  sets.add(keys);
  commandRoots.set(root,sets);
  // Closed shadow boundaries hide the focused path from the outer app.
  for (let tree=root.getRootNode(); tree.nodeType===11 && tree.host; tree=tree.host.getRootNode()) {
    shadows.set(tree.host,tree);
  }
  signal.addEventListener("abort",()=>{
    sets.delete(keys);
    if (!sets.size) commandRoots.delete(root);
  },{once:true});
}

function boundInside(root,event,key) {
  let node = event.composedPath()[0];
  let focused;
  while ((focused=shadows.get(node)?.activeElement)) node = focused;
  while (node && node!==root) {
    const sets = commandRoots.get(node);
    if (sets) for (const keys of sets) if (keys.has(key)) return true;
    node = node.assignedSlot ?? node.parentNode ?? (node.nodeType===11 && node.host);
  }
  return false;
}

let sequence = 0;
// Scope all shortcuts, validation and focus restoration to one application.
// Menu buttons and keyboard equivalents invoke the very same command.
export function mountCommands(root, {bar, menus, context = () => null, touchPlacement = "native",
  apple = /Mac|iPad|iPhone/.test(navigator.platform)}) {
  if (touchPlacement!=="native" && touchPlacement!=="avoid-overlap")
    throw new RangeError("Invalid command menu touch placement");
  const protect = touchPlacement==="avoid-overlap" && menus.length>1;
  const commands = new Map(), keys = new Map(), bindings = new Map();
  for (const menu of menus) {
    const groups = new Set();
    for (const group of menu.groups) {
      if (groups.has(group.id)) throw new Error("Duplicate command group");
      groups.add(group.id);
      for (const item of group.items) {
        if (!item.id || commands.has(item.id) || typeof item.run !== "function") {
          throw new Error("Invalid or duplicate command");
        }
        const key = apple ? item.apple ?? item.shortcut?.replace("Ctrl+", "Meta+") : item.shortcut;
        if (key) {
          if (keys.has(key)) throw new Error("Duplicate keyboard equivalent");
          keys.set(key, item.id);
          bindings.set(item.id, key);
        }
        commands.set(item.id, {item,menu});
      }
    }
  }

  const events = new AbortController();
  const composing = trackComposition(root,events.signal);
  const listen = (node, name, handler, capture = false) =>
    node.addEventListener(name, handler, {signal:events.signal, capture});
  const popup = document.createElement("div");
  popup.className = "gl-command-popup";
  popup.setAttribute("popover", "manual");
  popup.setAttribute("role", "menu");
  popup.tabIndex = -1;
  popup.id = "gl-commands-" + ++sequence;
  root.append(popup);
  let placement, placedWidth, placedHeight, pending;
  const reflow = ()=>position({type:"reflow"});
  const motion = menuMotion(popup,events.signal,root,()=>{
    // The first resize notification may arrive after the user has
    // scrolled. Avoid releasing and reapplying a still-valid height cap.
    if (placedWidth===popup.offsetWidth && placedHeight===popup.offsetHeight) return;
    // The new placement may constrain this very box. Never change its
    // size inside ResizeObserver delivery.
    pending ??= requestAnimationFrame(reflow);
  });
  const movement = menuMovement(reflow);
  let trigger = null, owner = null, target, prefix = "", typed = 0, presentation = 0;
  const buttons = [];
  const entries = new Map();
  const disabled = node => node.matches(":disabled") || disabledRegion(node,true);
  // Keyboard traversal and delayed clicks must see the same live rows.
  // During a reveal the ink can be transparent while focus is already valid.
  const available = node => !disabled(node) && canShowFocus(node);
  const current = entry => entries.has(entry) && entry.parentElement===popup && available(entry);
  // Walk only as far as the next eligible row. Read siblings and disabled
  // state live so host changes between keystrokes take effect immediately.
  const eligible = row => current(row) && row.getAttribute("role")==="menuitem";
  function choice(from, backwards = false, match = "") {
    let row = eligible(from) ? from : null;
    for (let left = popup.childElementCount; left; left--) {
      row = backwards ? row?.previousElementSibling ?? popup.lastElementChild
                      : row?.nextElementSibling ?? popup.firstElementChild;
      if (match && !row.getAttribute("aria-label")?.toLocaleLowerCase().startsWith(match)) continue;
      if (eligible(row)) return row;
    }
  }
  function active(binding) {
    return !!binding && !events.signal.aborted && !disabledRegion(root,true) &&
      (!binding.menu.active || binding.menu.active());
  }
  // beforetoggle runs synchronously. A second native show/hide inside
  // that event throws, and destroying the host can abort the first show.
  let toggling = false;
  function present(show) {
    if (toggling || !popup.isConnected) return;
    toggling = true;
    try {
      if (show) popup.showPopover();
      else popup.hidePopover();
    } catch (error) {
      if (error.name!=="InvalidStateError" || popup.isConnected) throw error;
    } finally { toggling = false; }
  }
  function close(restore = true, next) {
    if (!trigger) return;
    const opener = trigger, previous = owner, visit = presentation;
    trigger = target = owner = null;
    if (pending!=null) cancelAnimationFrame(pending);
    pending = undefined;
    placement?.abort();
    movement.clear();
    prefix = "";
    entries.clear();
    opener.setAttribute("aria-expanded", "false");
    motion.stop(undefined,next);
    present(false);
    if (visit!==presentation || events.signal.aborted) return;
    popup.replaceChildren();
    // Resolve the current focus target after dismissal. A disabled or
    // inert owner can still have bounds but cannot accept keyboard focus.
    if (restore) {
      for (const node of [previous,opener]) {
        if (!node?.isConnected || !available(node)) continue;
        const scope = node.getRootNode(), doc = node.ownerDocument;
        const before = scope.activeElement, outer = doc.activeElement;
        node.focus({preventScroll:true});
        // Respect a host redirect, including a move out of a shadow root.
        if (scope.activeElement===node || scope.activeElement!==before || doc.activeElement!==outer ||
            presentation!==visit || events.signal.aborted) break;
      }
    }
  }
  // A host can withdraw its commands synchronously as focus returns,
  // even after the popup has closed. Keep that cancellation separate
  // from presentation so the original dismissal still finishes cleanup.
  let dismissals = 0;
  function dismiss(restore) {
    dismissals++;
    close(restore);
  }
  // A host can change devices inside a context, label or availability
  // callback. Even a shortcut with no open menu must honor that withdrawal.
  function currentVisit(visit, before, opener) {
    return !events.signal.aborted && visit===presentation && before===dismissals && opener===trigger;
  }
  function dispatch(id, event, checkOnly = false) {
    const visit = presentation, before = dismissals, opener = trigger;
    const binding = commands.get(id);
    if (!active(binding) || !currentVisit(visit,before,opener)) return false;
    const command = binding.item;
    if (checkOnly && !command.enabled) return true;
    // A live context may change on every read. Validate and run against
    // the same object for shortcuts, toolbar actions and menu clicks.
    const value = opener ? target : context();
    if (!opener && !currentVisit(visit,before,null)) return false;
    if (command.enabled && !command.enabled(value)) return false;
    if (!currentVisit(visit,before,opener)) return false;
    if (checkOnly) return true;
    if (event) {
      event.preventDefault();
      event.stopPropagation();
      if (event.repeat) return false;
    }
    if (opener) {
      // Focus restoration can revoke this command or open and dismiss
      // another menu in the same task. Revalidate the original target.
      close();
      if (!currentVisit(visit,before,null) || !opener.isConnected || !bar.contains(opener) || !available(opener)) return false;
      if (!active(binding) || (command.enabled && !command.enabled(value))) return false;
      if (!currentVisit(visit,before,null)) return false;
    }
    command.run(value);
    return true;
  }
  function position(event) {
    if (!trigger) return;
    if (event?.type==="scroll" && event.composedPath().includes(popup)) return;
    if (pending!=null) cancelAnimationFrame(pending);
    pending = undefined;
    if (event?.type==="resize") movement.clear();
    // Measuring a long list without its bar-dependent height cap can
    // clamp scrollTop. Restore the user's position once the cap is final.
    const scroll = event && popup.scrollTop;
    // Pinch zoom and software keyboards can move the usable rectangle
    // without resizing the layout viewport. Cap the menu before placement
    // so long lists keep their first and last commands reachable.
    const zoom = popup.currentCSSZoom || 1;
    const area = menuRect(availableArea(window),zoom);
    const bounds = {left:area.left+6,top:area.top+6,right:area.right-6,bottom:area.bottom-6};
    const w = Math.max(1,bounds.right-bounds.left), h = Math.max(1,bounds.bottom-bounds.top);
    // Keep placement limits separate from a host's inline scroll limits.
    popup.style.setProperty("--gl-command-width",w<innerWidth-12 ? w+"px" : "");
    popup.style.setProperty("--gl-command-height",h<innerHeight-12 ? h+"px" : "");
    const anchor = menuAnchor(trigger);
    movement.watch(trigger,anchor);
    const box = menuRect(anchor,zoom);
    const width = popup.offsetWidth, height = popup.offsetHeight;
    placedWidth = width;
    placedHeight = height;
    let detached;
    if (popup.hasAttribute("data-touch")) {
      const panel = touchMenuPosition(box,width,height,bounds);
      if (protect) avoidOverlap(panel,width,height,bounds,box,trigger,buttons,bar,zoom,movement);
      if (panel.maxHeight) {
        placedHeight = panel.maxHeight;
        popup.style.setProperty("--gl-command-height",panel.maxHeight+"px");
      }
      popup.style.left = panel.left+"px";
      popup.style.top = panel.top+"px";
      detached = panel.detached || box.bottom<=bounds.top || box.top>=bounds.bottom ||
        box.right<=bounds.left || box.left>=bounds.right;
      if (event) motion.reposition(anchor,detached);
    } else {
      const top = box.bottom + 5;
      const x = getComputedStyle(bar).direction === "rtl" ? box.right - width : box.left;
      popup.style.left = Math.max(bounds.left,Math.min(bounds.right-width,x)) + "px";
      popup.style.top = Math.max(bounds.top,top + height <= bounds.bottom ? top :
        Math.min(box.top-height-5,bounds.bottom-height)) + "px";
    }
    if (scroll) popup.scrollTop = scroll;
    if (event && event.type!=="scroll") {
      const focus = popup.getRootNode().activeElement;
      if (entries.has(focus)) revealItem(popup,focus);
    }
    return detached;
  }
  function open(i, touch = false, step = 0) {
    if (toggling) {
      if (step) return; // No stable starting menu during beforetoggle.
      // Revoke the old selection now. Only the last requested replacement
      // survives and it must still be current when the native toggle ends.
      dismiss(false);
      const visit = presentation, before = dismissals;
      queueMicrotask(() => {
        if (currentVisit(visit,before,null)) open(i,touch);
      });
      return;
    }
    const previous = trigger, before = dismissals, start = presentation;
    let menu, button;
    const canOpen = () => popup.isConnected && bar.contains(button) && available(button) &&
      (!menu.active || menu.active());
    // Walk past unavailable openers without dismissing the current menu.
    // An active() callback can replace the presentation during the walk.
    for (let left=buttons.length;;) {
      if (step) {
        if (--left<=0) return;
        i = (i+step+buttons.length)%buttons.length;
      }
      menu = menus[i];
      button = buttons[i];
      const ready = canOpen();
      if (!currentVisit(start,before,previous)) return;
      if (ready) break;
      if (!step) return;
    }
    if (trigger === button) return close();
    if (trigger) {
      close(true,button);
      // Restoring focus can remove the next opener or change which
      // menus are active. Check again before binding the new target.
      if (!currentVisit(start,before,null) || !canOpen() || !currentVisit(start,before,null)) return;
    }
    const visit = ++presentation;
    const value = context();
    if (!currentVisit(visit,before,null)) return;
    const focused = root.getRootNode().activeElement;
    const restore = value?.element ?? (focused && root.contains(focused) ? focused : button);
    const title = menu.label;
    if (!currentVisit(visit,before,null)) return;
    owner = restore;
    target = value;
    trigger = button;
    button.setAttribute("aria-expanded", "true");
    popup.setAttribute("aria-label", title);
    for (const group of menu.groups) {
      if (!group.items.length) continue;
      if (popup.childElementCount) {
        const rule = document.createElement("hr");
        rule.setAttribute("role", "separator");
        popup.append(rule);
      }
      for (const item of group.items) {
        const entry = document.createElement("button");
        entry.type = "button";
        entry.tabIndex = -1;
        entry.setAttribute("role","menuitem");
        // A dynamic label can depend on the selection. Announce exactly
        // what we display, with one read for both representations.
        const label = item.label;
        if (!currentVisit(visit,before,button)) return;
        entry.setAttribute("aria-label",label);
        entry.textContent = label;
        entry.disabled = !!item.enabled && !item.enabled(target);
        if (!currentVisit(visit,before,button)) return;
        const binding = bindings.get(item.id);
        if (binding) {
          entry.setAttribute("aria-keyshortcuts", binding.replace("Ctrl+", "Control+"));
          const hint = document.createElement("kbd");
          hint.textContent = binding.replace("Meta+", "⌘").replace("Alt+","⌥").replace("Shift+","⇧");
          entry.append(hint);
        }
        entries.set(entry,item.id);
        popup.append(entry);
      }
    }
    popup.toggleAttribute("data-touch",touch);
    present(true);
    // beforetoggle can veto opening, close it, or install a replacement.
    if (!currentVisit(visit,before,button)) {
      if (!trigger && popup.matches(":popover-open")) present(false);
      return;
    }
    if (!popup.matches(":popover-open")) return close(false);
    // Only the visible command bar needs viewport and scroll updates.
    placement = new AbortController();
    const {signal} = placement;
    watchMenuAnchor(bar,signal,position);
    window.visualViewport?.addEventListener("resize",position,{signal});
    window.visualViewport?.addEventListener("scroll",position,{signal,capture:true});
    navigator.virtualKeyboard?.addEventListener("geometrychange",position,{signal});
    const detached = position();
    motion.open(menuAnchor(button),button,detached);
    popup.focus({preventScroll:true});
    return currentVisit(visit,before,button);
  }
  // Delegate to the active presentation. A detached command, even if
  // reinserted later, must never run against a different editor.
  listen(popup,"click",event=>{
    const entry = event.target.closest('button[role="menuitem"]');
    if (!current(entry) || !popup.matches(":popover-open") || event.defaultPrevented) return;
    dispatch(entries.get(entry));
  });
  for (const [index, menu] of menus.entries()) {
    const button = document.createElement("button");
    button.type = "button";
    button.textContent = menu.label;
    button.setAttribute("aria-controls", popup.id);
    button.setAttribute("aria-haspopup", "menu");
    button.setAttribute("aria-expanded", "false");
    // Keep the editing target while a pointer moves to the menu bar.
    listen(button,"mousedown",e => e.preventDefault());
    const touched = touchActivation(button, events.signal);
    listen(button,"click",event => open(index,touched(event)));
    motion.attach(button,() => open(index,true),close);
    listen(button,"keydown",e => {
      if ((e.key === "ArrowDown" || e.key === "ArrowUp") && !e.defaultPrevented && !composing(e)) {
        e.preventDefault();
        if (open(index)) choice(null,e.key==="ArrowUp")?.focus();
      }
    });
    buttons.push(button);
    bar.append(button);
  }
  claimScope(root,keys,events.signal);
  listen(root, "keydown", event => {
    if (event.defaultPrevented || composing(event)) return;
    const key = chord(event), id = keys.get(key);
    if (id) {
      if (!boundInside(root,event,key)) dispatch(id,event);
      return;
    }
    if (!trigger || event.ctrlKey || event.metaKey || event.altKey) return;
    let next;
    switch (event.key) {
      case "Escape": close(); break;
      case "Tab": close(); return;
      case "ArrowLeft": case "ArrowRight": {
        const step = event.key === "ArrowLeft" ? -1 : 1;
        const dir = getComputedStyle(bar).direction === "rtl" ? -step : step;
        open(buttons.indexOf(trigger),false,dir); break;
      }
      case "Home": case "End": next = choice(null,event.key==="End"); break;
      case "ArrowDown": case "ArrowUp":
        next = choice(popup.getRootNode().activeElement,event.key==="ArrowUp"); break;
      default: {
        if (event.key.length !== 1 || event.key === " ") return;
        const key = event.key.toLocaleLowerCase();
        prefix = event.timeStamp - typed > 700 || prefix === key ? key : prefix + key;
        typed = event.timeStamp;
        next = choice(popup.getRootNode().activeElement,false,prefix);
      }
    }
    event.preventDefault();
    event.stopPropagation();
    next?.focus();
  }, true);
  watchMenuExit(popup,bar,events.signal,()=>trigger,()=>close(false));
  return {invoke:id => dispatch(id), enabled:id => dispatch(id,undefined,true),
    close:dismiss, triggers:buttons, shortcut: id => bindings.get(id),
    destroy() {
      close(false);
      events.abort();
      popup.remove();
      for (const button of buttons) button.remove();
    }};
}
