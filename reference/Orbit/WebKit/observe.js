// Observe the shipped page without dispatching input or changing its markup.
// DOM samples include layout and recorder overhead. They are not presentation timestamps.
(() => {
  const log = {agent:navigator.userAgent, scale:devicePixelRatio, readArtwork,
    fault:window.orbitFault, memory:window.orbitMemory,
    displayScale:window.orbitDisplayScale ?? devicePixelRatio, sizes:[],
    reducedMotion:matchMedia("(prefers-reduced-motion: reduce)").matches,
    contrast:matchMedia("(prefers-contrast: more)").matches,
    reducedTransparency:matchMedia("(prefers-reduced-transparency: reduce)").matches,
    graphics:[], pixels:[], events:[], frames:[]};
  const get = id => document.getElementById(id);
  const canvas = get("glass"), art = get("art");
  // Memory warnings precede teardown. The restored context can be
  // 1 × 1, so record the actual backing sizes on each failed attempt.
  const buffers = () => ({width:canvas.width,height:canvas.height,
    artWidth:art.width,artHeight:art.height});
  // A failed draw may release the canvas in the same task that grew it.
  // Retain the old attribute values as well as the final backing size.
  const dimensions = new MutationObserver(records=>{
    if (log.sizes.length>=32) return;
    log.sizes.push({time:performance.now(),viewport:[innerWidth,innerHeight],...buffers(),
      previous:records.map(r=>[r.target.id,r.attributeName,r.oldValue])});
  });
  for (const target of [art,canvas]) dimensions.observe(target,
    {attributeOldValue:true,attributeFilter:["width","height"]});
  // Capture the existing failure signal in the disposable host only.
  // Calling getError here would consume the renderer’s own error.
  const warn = console.warn;
  console.warn = function(...args) {
    const [message, reason, error] = args;
    if (message === "Glassloom switched to an opaque surface" ||
        message === "Glassloom reducing WebGL resolution" ||
        message === "Glassloom rebuilding restored WebGL pipeline" ||
        message === "Glassloom retrying a full WebGL overlay") {
      log.graphics.push({time:performance.now(),message,reason,...buffers(),
        error:error?.name,detail:error?.message?.slice(0,160)});
    }
    return warn.apply(this,args);
  };
  const save = () => window.webkit.messageHandlers.contact.postMessage(JSON.stringify(log));
  // Record the backing size before the surface releases the lost frame.
  for (const type of ["webglcontextlost","webglcontextrestored"]) {
    canvas.addEventListener(type,event=>log.graphics.push({time:performance.now(),message:type,
      detail:event.statusMessage,...buffers()}),{capture:true});
  }
  // Queue one small read before presentation. Drawing an entire WebGL
  // canvas into 2D can synchronously resolve the full simulator frame.
  // Restore both bindings before letting the app draw again.
  async function readPanel(gl,x,y) {
    const pack = gl.PIXEL_PACK_BUFFER;
    const previous = gl.getParameter(gl.PIXEL_PACK_BUFFER_BINDING);
    const source = gl.getParameter(gl.READ_FRAMEBUFFER_BINDING);
    const buffer = gl.createBuffer();
    if (!buffer) throw Error("Cannot allocate the panel sample");
    const pixels = new Uint8Array(16*16*4);
    let fence;
    try {
      try {
        gl.bindFramebuffer(gl.READ_FRAMEBUFFER,null);
        gl.bindBuffer(pack,buffer);
        gl.bufferData(pack,pixels.byteLength,gl.STREAM_READ);
        gl.readPixels(x,gl.drawingBufferHeight-y-16,16,16,gl.RGBA,gl.UNSIGNED_BYTE,0);
        fence = gl.fenceSync(gl.SYNC_GPU_COMMANDS_COMPLETE,0);
        gl.flush();
      } finally {
        gl.bindFramebuffer(gl.READ_FRAMEBUFFER,source);
        gl.bindBuffer(pack,previous);
      }
      const deadline = performance.now()+15000;
      while (fence && !gl.isContextLost() && performance.now()<deadline) {
        await new Promise(requestAnimationFrame);
        const result = gl.clientWaitSync(fence,0,0);
        if (result===gl.TIMEOUT_EXPIRED) continue;
        if (result===gl.WAIT_FAILED) break;
        const current = gl.getParameter(gl.PIXEL_PACK_BUFFER_BINDING);
        gl.bindBuffer(pack,buffer);
        try { gl.getBufferSubData(pack,0,pixels); }
        finally { gl.bindBuffer(pack,current); }
        return pixels;
      }
      throw Error("Panel sample did not complete");
    } finally {
      if (fence) gl.deleteSync(fence);
      gl.deleteBuffer(buffer);
    }
  }
  // At first presentation the drawing buffer still contains this frame.
  // Afterwards WebGL may discard it. Compare the panel itself with the
  // artwork below it, before CSS, text and album art cover the glass.
  // Never read the canvas repeatedly during a gesture.
  const probe = new MutationObserver(async ()=>{
    if (canvas.hidden || !get("player").hasAttribute("data-gl-live")) return;
    // The diagnostic loss occurs after drawing and before confirmation.
    // Wait for the new canvas rather than reading an invalid context.
    if (log.fault==="LostContext" && canvas.getContext("webgl2")?.isContextLost()) return;
    const rect = get("player").getBoundingClientRect();
    if (!rect.width || !rect.height) return;
    const extent = {viewport:[innerWidth,innerHeight],...buffers()};
    const {width,height,artWidth,artHeight} = extent;
    let stage = "artwork";
    try {
      let sample;
      function copy(source,sx,sy) {
        if (!sample) {
          const tile = document.createElement("canvas");
          tile.width = tile.height = 16;
          sample = tile.getContext("2d");
        }
        sample.clearRect(0,0,16,16);
        sample.drawImage(source,x*sx,y*sy,16*sx,16*sy,0,0,16,16);
        return sample.getImageData(0,0,16,16).data;
      }
      if (width<16 || height<16) return;
      const x = Math.round((rect.x+rect.width/2)*width/innerWidth)-8;
      const y = Math.round((rect.y+rect.height/2)*height/innerHeight)-8;
      let base;
      if (readArtwork) {
        // Orbit paints an opaque 2D backdrop. At equal scale read the
        // original pixels directly. Copying a whole canvas into a 2D
        // context can force a synchronous snapshot even for a small crop.
        base = artWidth===width && artHeight===height
          ? art.getContext("2d").getImageData(x,y,16,16).data
          : copy(art,artWidth/width,artHeight/height);
        for (let i=3;i<base.length;i+=4) if (base[i]!==255) throw Error("Incomplete artwork sample");
      }
      stage = get("renderer").textContent;
      const gl = get("renderer").textContent==="WebGL 2" && canvas.getContext("webgl2");
      const data = gl ? await readPanel(gl,x,y) : copy(canvas,1,1);
      let visible = 0, changed = 0;
      for (let row=0;row<16;row++) for (let col=0;col<16;col++) {
        const i = 4*(16*row+col), j = gl ? 4*(16*(15-row)+col) : i;
        if (data[j+3]<128) continue;
        visible++;
        if (base && Math.max(Math.abs(base[i]-data[j]),Math.abs(base[i+1]-data[j+1]),
                     Math.abs(base[i+2]-data[j+2]))>3) changed++;
      }
      log.pixels.push({time:performance.now(),...extent,visible,changed:base ? changed : undefined});
    } catch (e) {
      log.graphics.push({time:performance.now(),message:"Canvas comparison failed",stage,...extent,detail:e.message});
    }
    save();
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
    // A cold simulator may deliver its first open frame after the usual
    // 750 ms gesture tail. Keep checking hit targets until exposed.
    const menu = log.frames.at(-1);
    if (time < until || (menu.open && !menu.stable && time < until+10000))
      frame = requestAnimationFrame(sample);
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
