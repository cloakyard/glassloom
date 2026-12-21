// Simulate an app that retains the last source during a document transition.
import {StrictMode, useRef, useState} from "react";
import {createRoot} from "react-dom/client";
import {useEditorGlass} from "./glassloom/react-glass.mjs";

function source() {
  return {backdropKey:() => 1, paintBackdrop(canvas: HTMLCanvasElement, dark: boolean) {
    const ctx = canvas.getContext("2d")!;
    ctx.fillStyle = dark ? "black" : "white";
    ctx.fillRect(0,0,canvas.width,canvas.height);
    document.body.dataset.paints = String(Number(document.body.dataset.paints ?? 0)+1);
  }};
}
function Host() {
  const [backdrop,replace] = useState(source);
  const [visible,toggle] = useState(true);
  const [count,refresh] = useState(0);
  const art = useRef<HTMLCanvasElement>(null), canvas = useRef<HTMLCanvasElement>(null);
  const panel = useRef<HTMLDivElement>(null);
  const glass = useEditorGlass({art,canvas,backdrop,layers:[panel],maxBackdropPixels:16384,
    opaque:true,appearance:"dark",onState:() => {
      document.body.dataset.frames = String(Number(document.body.dataset.frames ?? 0)+1);
    }});
  const size = {width:512,height:512};
  return <>
    <div ref={panel}>
      <button onClick={() => refresh(n => n+1)}>Refresh {count}</button>
      <button onClick={() => toggle(!visible)}>Toggle</button>
      <button onClick={() => { glass.revoke(); refresh(n => n+1); }}>Revoke</button>
      <button onClick={() => replace(source())}>Replace</button>
    </div>
    {visible && <><canvas ref={art} style={size}/><canvas ref={canvas} style={size} hidden/></>}
  </>;
}
createRoot(document.getElementById("root")!).render(<StrictMode><Host /></StrictMode>);
