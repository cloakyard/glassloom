// Only bundled by --editor-check. Reading the report doesn't access
// the draft, sample pixels or request another graphics context.
export function mountDeviceCheck(version, mountEditorSurface) {
  const main = document.querySelector("main");
  const output = main.querySelector("output");
  let auto = true;
  const open = document.createElement("button");
  open.type = "button";
  open.textContent = "Device check";
  open.setAttribute("aria-haspopup","dialog");
  main.querySelector(".options").append(open);
  const dialog = document.createElement("dialog");
  dialog.id = "device-check";
  dialog.setAttribute("aria-labelledby","check-title");
  dialog.innerHTML = `
    <style>
      #device-check { box-sizing:border-box; width:min(26rem,94vw); max-height:90dvh;
        padding:1.25rem; border:0; border-radius:1.75rem; color:CanvasText; background:Canvas; }
      #device-check[open] { display:flex; flex-direction:column; gap:.75rem; }
      #device-check::backdrop { background:rgb(0 0 0 / .33); }
      #device-check h2 { font-size:1.15rem; margin:0; }
      #device-check header { flex-wrap:wrap; }
      #device-check header button { border:0; border-radius:1.5rem; padding-inline:.75rem;
        background:var(--gl-editor-selected,light-dark(#e3e6eb,#393b41));
        color:var(--gl-editor-tint,light-dark(#03439b,#b6e5ff)); font-weight:500; cursor:pointer; }
      #device-check p { font-size:.92rem; line-height:1.4; margin:0; }
      #device-check textarea { box-sizing:border-box; width:100%; min-height:6rem; height:19rem;
        padding:.75rem; border-radius:.875rem; font:1rem/1.4 system-ui,sans-serif; resize:none; }
      #device-check footer { flex-wrap:wrap; flex-shrink:0; margin:0; }
      #device-check button { min-height:44px; }
      @media (max-width:22rem) {
        #device-check[open] { padding:1rem; }
        #device-check h2 { font-size:1rem; }
      }
      @media (max-height:30rem) {
        #device-check[open] { padding:1rem; gap:.5rem; }
        #device-check header + p { display:none; }
      }
    </style>
    <header><h2 id="check-title">Device check</h2><button type="button">Try WebGL 2</button></header>
    <p>Try the slider, rotate the screen and return from another tab. Reopen this report to see changes.</p>
    <textarea readonly aria-label="Device report"></textarea>
    <p role="status">This report stays on your device. It excludes text, photos and file names.</p>
    <footer><button type="button" autofocus>Close</button><button type="button">Copy report</button></footer>`;
  document.body.append(dialog);
  const report = dialog.querySelector("textarea");
  const status = dialog.querySelector('[role="status"]');
  const hint = status.textContent;
  const [change,close,copy] = dialog.querySelectorAll("button");
  change.onclick = () => {
    auto = !auto;
    change.textContent = auto ? "Try WebGL 2" : "Use Auto";
    dialog.close();
    mountEditorSurface(auto);
  };
  const inputs = new Set(), layouts = new Set();
  let hidden = document.hidden, returns = 0, edits = 0, zoom = 1;
  function sample() {
    layouts.add(innerWidth > innerHeight ? "landscape" : "portrait");
    zoom = Math.max(zoom,window.visualViewport?.scale ?? 1);
  }
  sample();
  window.addEventListener("resize",sample);
  window.visualViewport?.addEventListener("resize",sample);
  document.addEventListener("visibilitychange",() => {
    if (hidden && !document.hidden) returns++;
    hidden = document.hidden;
  });
  main.addEventListener("pointerdown",event => {
    if (event.isTrusted && event.target !== open && ["mouse","pen","touch"].includes(event.pointerType))
      inputs.add(event.pointerType);
  },true);
  main.addEventListener("keydown",event => {
    if (event.isTrusted && event.target !== open) inputs.add("keyboard");
  },true);
  main.addEventListener("change",event => {
    if (event.target.matches('input[type="range"]')) edits++;
  });
  open.onclick = () => {
    sample();
    const glass = document.getElementById("glass");
    report.value = [
      "Field Notes · " + version,
      "Preference · " + (auto ? "Auto" : "WebGL 2 only"),
      "Renderer · " + output.value,
      output.title,
      !glass.hidden && "Glass · " + glass.width + " × " + glass.height + " px",
      "Viewport · " + innerWidth + " × " + innerHeight + " CSS px at " + devicePixelRatio + "×",
      "Layouts · " + [...layouts].join(", "),
      "Peak zoom · " + Math.round(zoom*100) + "%",
      "Input · " + ([...inputs].join(", ") || "none yet"),
      "Slider changes · " + edits,
      "Returns from hidden · " + returns,
    ].filter(Boolean).join("\n");
    status.textContent = hint;
    dialog.showModal();
  };
  close.onclick = () => dialog.close();
  copy.onclick = async () => {
    try {
      await navigator.clipboard.writeText(report.value);
      status.textContent = "Report copied.";
    } catch {
      // Downloads opened through Android content URLs can lack clipboard access.
      if (!dialog.open) return;
      report.focus();
      report.select();
      status.textContent = "Use Copy on the selected report.";
    }
  };
}
