// Observe the shipped page without dispatching input or changing its markup.
// DOM samples include layout and recorder overhead. They are not presentation timestamps.
(() => {
  const log = {agent:navigator.userAgent, scale:devicePixelRatio,
    reducedMotion:matchMedia("(prefers-reduced-motion: reduce)").matches,
    contrast:matchMedia("(prefers-contrast: more)").matches,
    reducedTransparency:matchMedia("(prefers-reduced-transparency: reduce)").matches,
    graphics:[], pixels:[], events:[], frames:[]};
  // Capture the existing failure signal in the disposable host only.
  // Calling getError here would consume the renderer’s own error.
  const warn = console.warn;
  console.warn = function(...args) {
    const [message, reason, error] = args;
    if (message === "Glassloom switched to an opaque surface" ||
        message === "Glassloom reducing WebGL resolution" ||
        message === "Glassloom retrying a full WebGL overlay") {
      log.graphics.push({time:performance.now(),message,reason,
        error:error?.name,detail:error?.message?.slice(0,160)});
    }
    return warn.apply(this,args);
  };
  const get = id => document.getElementById(id);
  const save = () => window.webkit.messageHandlers.contact.postMessage(JSON.stringify(log));
  const canvas = get("glass");
  for (const type of ["webglcontextlost","webglcontextrestored"]) {
    canvas.addEventListener(type,event=>log.graphics.push({time:performance.now(),message:type,
      detail:event.statusMessage,width:canvas.width,height:canvas.height}));
  }
  // At first presentation the drawing buffer still contains this frame.
  // Afterwards WebGL may discard it. Compare the panel itself with the
  // artwork below it, before CSS, text and album art cover the glass.
  // Never read the canvas repeatedly during a gesture.
  const probe = new MutationObserver(()=>{
    if (canvas.hidden || !get("player").hasAttribute("data-gl-live")) return;
    const rect = get("player").getBoundingClientRect();
    if (!rect.width || !rect.height) return;
    try {
      const sample = document.createElement("canvas");
      sample.width = 32;
      sample.height = 16;
      const ctx = sample.getContext("2d");
      for (const [i,source] of [get("art"),canvas].entries()) {
        const x = source.width/innerWidth, y = source.height/innerHeight;
        ctx.drawImage(source,(rect.x+rect.width*.15)*x,(rect.y+rect.height*.15)*y,
          rect.width*.7*x,rect.height*.7*y,i*16,0,16,16);
      }
      const {data} = ctx.getImageData(0,0,32,16);
      let visible = 0, changed = 0;
      for (let row=0;row<16;row++) for (let col=0;col<16;col++) {
        const i = 4*(32*row+col), j = i+64;
        if (data[j+3]<128) continue;
        visible++;
        if (Math.max(Math.abs(data[i]-data[j]),Math.abs(data[i+1]-data[j+1]),
                     Math.abs(data[i+2]-data[j+2]))>3) changed++;
      }
      log.pixels.push({time:performance.now(),width:canvas.width,height:canvas.height,visible,changed});
    } catch (e) {
      log.graphics.push({time:performance.now(),message:"Canvas comparison failed",detail:e.message});
    }
  });
  probe.observe(canvas,{attributes:true,attributeFilter:["hidden"]});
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
    const thumb = get("thumb");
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
