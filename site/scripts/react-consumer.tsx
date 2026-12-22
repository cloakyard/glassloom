// Host-owned controls only. This build must never include a renderer.
import {StrictMode, useLayoutEffect, useRef, useState} from "react";
import {createRoot} from "react-dom/client";
import {IconRail, PrecisionField, useEditorLayout, type IconRailHandle} from "./glassloom/react.mjs";
import "./glassloom/editor.css";

const labels = decodeURIComponent(location.search.slice(1)).split("|");
const total = labels.length;
let mounts = 0;
function Editor() {
  const root = useRef<HTMLElement>(null);
  const tools = useRef<IconRailHandle>(null);
  const [selected,select] = useState("1");
  const [revision,refresh] = useState(0);
  const [alternate,swap] = useState(false);
  const [value,commit] = useState(0);
  const [preview,show] = useState(0);
  const [events,log] = useState<string[]>([]);
  useEditorLayout(root);
  useLayoutEffect(() => {
    document.body.dataset.mounts = String(++mounts);
    const change = () => refresh(n => n+1);
    const replace = () => swap(value => !value);
    window.addEventListener("catalog",change);
    window.addEventListener("replaceTools",replace);
    return () => {
      window.removeEventListener("catalog",change);
      window.removeEventListener("replaceTools",replace);
    };
  },[]);
  // A host can reconstruct equivalent arrays and callbacks while typing.
  const items = labels.map((label,i) => ({
    id:String(i+1),label,group:i<5 ? "Basic" : "More",icon:"tool",
    aliases:[i === total-1 ? "last" : "other"], disabled:revision%2 === 1 && i === total-1,
  }));
  if (alternate) {
    items.splice(1,2);
    items[0] = {...items[0],icon:"revised",label:"Revised"};
    items.unshift({...items.pop()!,group:"Pinned"});
  }
  return <main ref={root} style={{height:"100dvh"}} onKeyDown={e => {
    if (e.ctrlKey && e.key === "k") { e.preventDefault(); tools.current?.open(); }
  }}>
    <IconRail ref={tools} items={items} selected={selected} section={total === 13}
      icon={key => <svg data-symbol={key} viewBox="0 0 24 24"><circle cx="12" cy="12" r="8" /></svg>}
      strings={{title:"Tools",browse:"Browse",search:"Find",close:"Close",count:(a,b) => a+"/"+b}}
      onChoose={id => { select(id); log(old => [...old,"tool "+id+" at "+revision]); }} />
    <section className="gl-stage"><output>{events.join(", ")}</output></section>
    <aside className="gl-inspector">
      <h2>Editor</h2>
      <div className="gl-body">
        <PrecisionField label={total === 22 ? "Width" : "Exposure"} unit={total === 22 ? "pt" : "EV"}
          min={0} max={8} step={.1} value={value} onPreview={show} onCancel={show}
          onCommit={n => { commit(n); log(old => [...old,"commit "+n]); }}/>
      </div>
      <footer>{preview}</footer>
    </aside>
  </main>;
}

const app = createRoot(document.getElementById("root")!);
function render() { app.render(<StrictMode><Editor /></StrictMode>); }
window.addEventListener("detach",() => app.render(null));
window.addEventListener("attach",render);
render();
