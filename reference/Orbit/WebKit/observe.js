// Observe the shipped page without dispatching input or changing its markup.
// DOM samples include layout and recorder overhead. They are not presentation timestamps.
(() => {
  const log = {agent:navigator.userAgent, scale:devicePixelRatio,
    reducedMotion:matchMedia("(prefers-reduced-motion: reduce)").matches,
    contrast:matchMedia("(prefers-contrast: more)").matches,
    reducedTransparency:matchMedia("(prefers-reduced-transparency: reduce)").matches,
    graphics:[], events:[], frames:[]};
  // Capture the existing failure signal in the disposable host only.
  // Calling getError here would consume the renderer’s own error.
  const warn = console.warn;
  console.warn = function(...args) {
    const [message, reason, error] = args;
    if (message === "Glassloom switched to an opaque surface" ||
        message === "Glassloom retrying a full WebGL overlay") {
      log.graphics.push({time:performance.now(),message,reason,
        error:error?.name,detail:error?.message?.slice(0,160)});
    }
    return warn.apply(this,args);
  };
  const get = id => document.getElementById(id);
  const save = () => window.webkit.messageHandlers.contact.postMessage(JSON.stringify(log));
  const size = el => {
    const {x,y,width,height} = el.getBoundingClientRect();
    return [x,y,width,height].map(n=>Math.round(n*100)/100);
  };
  let frame, until = 0, ready;
  // Accessibility exposes the rows before WebKit has finished expanding
  // their clip. Only allow the test to tap a row the user can hit.
  function menuState() {
    const open = get("settings").matches(":popover-open");
    if (!open) { ready = undefined; return {open}; }
    const choices = get("choices"), ink = get("menu-ink");
    const opacity = Number(getComputedStyle(ink).opacity);
    const rows = [...choices.querySelectorAll("label")];
    const exposed = rows.length===4 && rows.every(row=>{
      const box = row.getBoundingClientRect();
      return row.contains(document.elementFromPoint(box.x+box.width/2,box.y+box.height/2));
    });
    const stable = exposed && opacity===1 &&
      !choices.getAnimations().some(a=>a.playState==="running" || a.pending);
    const phase = innerWidth>innerHeight ? "landscape" : "portrait";
    if (stable && ready!==phase) {
      window.webkit.messageHandlers.contact.postMessage({menu:phase});
      ready = phase;
    }
    return {open,exposed,opacity,stable};
  }
  function sample(time) {
    const face = document.querySelector(".gl-selection-face");
    const canvas = get("glass"), thumb = get("thumb");
    log.frames.push({time,viewport:[innerWidth,innerHeight],renderer:get("renderer").textContent,
      live:!canvas.hidden && canvas.width>1 && canvas.height>1 && get("player").hasAttribute("data-gl-live"),
      // data-gl-live alone also marks resting controls. The slider enables
      // its second lens on lift. The dock scales its ink on a touch lift.
      thumbLive:thumb.hasAttribute("data-gl-live") && Number(thumb.dataset.lift)>0,
      tabLive:parseFloat(face?.style.scale)>1 && face.parentElement.hasAttribute("data-gl-live") &&
        get("dock").hasAttribute("data-gl-tab-ink"),
      theme:document.documentElement.dataset.theme,finish:document.documentElement.dataset.finish,
      detail:get("detail").textContent,favorite:get("heart").getAttribute("aria-pressed")==="true",
      ...menuState(),menu:size(get("settings")),
      thumb:size(thumb),value:get("seek").value,
      tab:document.querySelector('#dock [aria-selected="true"]')?.id,lens:face && size(face)});
    if (time < until) frame = requestAnimationFrame(sample);
    else { frame = 0; save(); }
  }
  function watch(e) {
    log.events.push({time:e.timeStamp,type:e.type,source:e.pointerType,x:e.clientX,y:e.clientY,
      target:e.target.id || e.target.closest?.("label")?.control?.value});
    until = performance.now()+750;
    if (!frame) frame = requestAnimationFrame(sample);
  }
  for (const type of ["load","pointerdown","pointermove","pointerup","pointercancel","resize","change","toggle"])
    window.addEventListener(type,watch,{capture:true,passive:true});
})();
