// Opt-in example for three cooperating origins. No keyboard payload, text,
// selectors or origins come from the other frame. Never guess an origin.
const HOST = "glassloom:panel-host:1", EDITOR = "glassloom:panel-editor:1";

function exact(origin) {
  if (typeof origin !== "string" || !/^https?:\/\//.test(origin) || new URL(origin).origin !== origin)
    throw new TypeError("Expected an explicit HTTP(S) origin");
  return origin;
}

// Accept a port only from the specified application window and origin.
// A new opening supersedes the previous port, even if close is still queued.
function receiver(kind,origin,source,onPresentation) {
  exact(origin);
  let current;
  function release() {
    if (!current) return;
    current.close();
    current = null;
    onPresentation?.(false);
  }
  function connect(event) {
    if (!event.isTrusted || !event.source || event.origin !== origin || event.source !== source() ||
        event.data !== kind || event.ports.length !== 1) return;
    const first = !current;
    current?.close();
    const port = current = event.ports[0];
    port.onmessage = e => { if (port === current && e.data === "stop") release(); };
    if (first) onPresentation?.(true);
  }
  window.addEventListener("message",connect);
  return {
    send(action) {
      if (!current) return false;
      current.postMessage(action);
      return true;
    },
    destroy() {
      window.removeEventListener("message",connect);
      release();
    },
  };
}

// Install in the parent that contains the Glassloom app.
export function observeHostFocus(appFrame,appOrigin) {
  const link = receiver(HOST,appOrigin,()=>appFrame.contentWindow);
  function moved(event) {
    if (event.isTrusted && event.target !== appFrame && document.activeElement !== appFrame)
      link.send("outside");
  }
  document.addEventListener("focus",moved,true);
  return () => {
    document.removeEventListener("focus",moved,true);
    link.destroy();
  };
}

// Install in the editor. Call offer() only after the editor has declined
// the key. A search field, composition or nested popup keeps its Escape.
export function editorDismissal(appOrigin,onPresentation) {
  const link = receiver(EDITOR,appOrigin,()=>parent,onPresentation);
  return {
    offer(event) {
      if (!event.isTrusted || event.type !== "keydown" || event.key !== "Escape" ||
          event.defaultPrevented || !event.cancelable || event.repeat || event.isComposing ||
          event.keyCode === 229 || event.shiftKey || event.altKey || event.ctrlKey || event.metaKey ||
          !document.hasFocus() || document.querySelector(":modal,:popover-open") ||
          (event.target.type === "search" && event.target.value) || !link.send("escape")) return false;
      event.preventDefault();
      return true;
    },
    destroy:link.destroy,
  };
}

// A separate port per presentation avoids treating a late message from a
// previous opening as a command to close a new one.
function invite(target,origin,kind,action,apply) {
  const {port1,port2} = new MessageChannel();
  port1.onmessage = event => { if (event.data === action) apply(); };
  target.postMessage(kind,origin,[port2]);
  return () => {
    port1.onmessage = null;
    port1.postMessage("stop");
    port1.close();
  };
}

// Install in the Glassloom app, one adapter per panel. The editor is a
// direct child frame in the panel or inside its Help dialog.
export function bindPanelFrames({extra,dialog,editor,hostOrigin,editorOrigin}) {
  exact(hostOrigin);
  exact(editorOrigin);
  if (window === parent || editor?.localName !== "iframe" || !dialog.contains(editor))
    throw new TypeError("Expected an embedded app and its panel editor");
  const owner = editor.closest("dialog");
  const active = () => dialog.isConnected && dialog.open && extra.expanded && extra.panel;
  let host,child;
  function reconnectEditor() {
    child?.();
    child = null;
    if (!active() || !owner.open || !editor.contentWindow || !owner.requestClose) return;
    child = invite(editor.contentWindow,editorOrigin,EDITOR,"escape",()=>{
      if (active() && owner.open && document.hasFocus() && document.activeElement === editor &&
          editor.closest("dialog[open],:popover-open") === owner) owner.requestClose();
    });
  }
  function reconnect() {
    host?.();
    host = null;
    if (active()) host = invite(parent,hostOrigin,HOST,"outside",()=>{
      if (!active()) return;
      // Dialog close can move focus across frame boundaries. Keep the
      // launcher out of focus order only while the peer still has focus.
      const {opener} = extra, inert = opener.inert;
      if (!document.hasFocus()) opener.inert = true;
      try { extra.activate(); } finally { opener.inert = inert; }
    });
    reconnectEditor();
  }
  const observer = new MutationObserver(changes=>{
    if (changes.some(change=>change.target === dialog)) reconnect();
    else reconnectEditor();
  });
  const options = {attributes:true,attributeFilter:["open"]};
  observer.observe(dialog,options);
  if (owner !== dialog) observer.observe(owner,options);
  editor.addEventListener("load",reconnectEditor);
  reconnect();
  return () => {
    observer.disconnect();
    editor.removeEventListener("load",reconnectEditor);
    host?.();
    child?.();
  };
}
