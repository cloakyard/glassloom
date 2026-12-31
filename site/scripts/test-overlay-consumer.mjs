import assert from "node:assert/strict";

// Compare the last frame the dock actually requested with a fresh paint
// of the same geometry. Reading only the DOM would miss a lagging lens.
export async function checkDockLens(page, src, backend) {
  const base = new URL(src,page.url());
  const styles = [];
  for (const name of ["layout","editor"]) {
    styles.push(await page.addStyleTag({url:new URL(name+".css",base).href}));
  }
  try {
    await page.evaluate(async ({src,backend}) => {
      const {mountSurface,editorLayer,mountTabDock,tabDockLayers,loadShader} = await import(src);
      if (backend === "WebGL 2") Object.defineProperty(navigator,"gpu",{value:undefined,configurable:true});
      const host = document.body.appendChild(document.createElement("div"));
      host.style.cssText = "position:fixed;left:8px;top:8px;width:264px;height:56px";
      host.innerHTML = '<nav><div role="tablist" data-gl-section="view">' +
        '<button id="photo" role="tab" aria-controls="one">Photo</button>' +
        '<button id="batch" role="tab" aria-controls="two">Batch</button></div></nav>' +
        '<div id="one"></div><div id="two"></div><canvas></canvas><canvas hidden></canvas>';
      const [bar,,,art,canvas] = host.children;
      // Match the editor's two presentation canvases. A synthetic pen
      // down alone can otherwise mask a button covered by the overlay.
      art.style.cssText = canvas.style.cssText = "position:fixed;inset:0;width:280px;height:72px;pointer-events:none";
      const read = document.createElement("canvas").getContext("2d",{willReadFrequently:true});
      const frame = () => new Promise(resolve => requestAnimationFrame(resolve));
      let surface, pixels, revision = 0, reason;
      const dock = mountTabDock(bar,{adaptive:{container:host,invalidate:() => surface?.invalidate()}});
      const [photo,batch] = bar.querySelectorAll("button");
      const a = photo.getBoundingClientRect(), b = batch.getBoundingClientRect();
      function send(type,part,pointerType="pen") {
        photo.dispatchEvent(new PointerEvent(type,{bubbles:true,pointerType,pointerId:3,isPrimary:true,
          clientX:a.left+a.width/2+(b.left-a.left)*part,clientY:a.top+20,buttons:type === "pointerup" ? 0 : 1}));
      }
      try {
        surface = mountSurface({art,canvas,overlay:true,shader:loadShader,pixelRatio:1.5,
          layers:[editorLayer(bar),editorLayer(dock.indicator,() => ({strength:.15}))],
          backdropKey:() => revision,paintBackdrop(el) {
            const ctx = el.getContext("2d");
            ctx.fillStyle = "#142642";
            ctx.fillRect(0,0,el.width,el.height);
            ctx.fillStyle = "#ffcc77";
            for (let x=0;x<el.width;x+=17) ctx.fillRect(x,0,7,el.height);
          },
          onState(state) {
            if (state.reason || state.backend && state.backend !== backend) reason = state.mode;
            if (!state.backend) return;
            read.canvas.width = art.width;
            read.canvas.height = art.height;
            read.drawImage(art,0,0);
            read.drawImage(canvas,0,0);
            pixels = read.getImageData(0,0,art.width,art.height).data;
          }});
        const start = performance.now();
        while (!pixels && !reason && performance.now()-start < 10000) await frame();
        if (!pixels || reason) throw Error(reason ?? backend+" did not draw");
        for (const [tab,box] of [[photo,a],[batch,b]]) {
          if (!tab.contains(document.elementFromPoint(box.left+box.width/2,box.top+20)))
            throw Error(backend+" canvas intercepts the "+tab.id+" tab");
        }
        const same = (x,y) => x.length === y.length && x.every((v,i) => v === y[i]);
        const initial = pixels;
        // The lifted face moves independently of the tab's translation.
        // Compare cached and fresh artwork at the *same* measured size.
        const face = dock.indicator.querySelector(".gl-selection-face");
        async function settled(padding) {
          const until = performance.now()+4000;
          for (;;) {
            const box = face.getBoundingClientRect();
            // A returning lens can cross zero lift while its spring is
            // still moving. The controller clears the transform on the
            // final sample. Allow its queued surface paint to run once.
            if ((padding || !face.style.transform) &&
                box.width === a.width+2*padding && box.height === a.height+2*padding) {
              await frame();
              const next = face.getBoundingClientRect();
              if (next.width === box.width && next.height === box.height && next.x === box.x) return;
            }
            if (performance.now() > until) throw Error(backend+" lens did not settle at inset "+padding);
            await frame();
          }
        }
        async function compare(phase) {
          const actual = pixels;
          revision++;
          surface.invalidate();
          await frame();
          if (reason || actual === pixels || !same(actual,pixels)) throw Error(backend+" stale selection "+phase);
        }
        // A failed icon draw must not publish a partial plate under the
        // requested key. Retry at the same size with the same selection.
        const icon = document.createElementNS("http://www.w3.org/2000/svg","svg");
        icon.style.cssText = "position:absolute;width:12px;height:12px;left:4px;top:4px";
        photo.append(icon);
        const failure = Error("Interrupted icon");
        let paints = 0;
        const trial = tabDockLayers(dock,{paintIcon(ctx) {
          if (++paints === 1) {
            ctx.save();
            ctx.translate(500,0);
            throw failure;
          }
          ctx.fillRect(0,0,24,24);
        }});
        try {
          const draw = () => trial[0].material(bar.getBoundingClientRect(),1,false);
          try { draw(); throw Error("Missing draw error"); }
          catch (error) { if (error!==failure) throw error; }
          const recovered = draw();
          if (paints!==2 || !recovered.foreground.getContext("2d").getTransform().isIdentity)
            throw Error("Retry reused incomplete artwork or leaked an icon transform");
          if (draw().foregroundKey!==recovered.foregroundKey || paints!==2)
            throw Error("Recovered plate did not resume caching");
        } finally {
          trial.forEach(layer=>layer.destroy());
          icon.remove();
        }
        // The same dock can switch from a mouse to a pen. Only direct
        // contacts need the additional overhang and room around the bar.
        send("pointerdown",0,"mouse");
        await settled(3);
        const [mousePlate,mouseLens] = tabDockLayers(dock);
        const area = bar.getBoundingClientRect();
        mousePlate.material(area,1,false);
        const held = face.getBoundingClientRect();
        if (!mouseLens.enabled() || mousePlate.paintBounds(area).width!==area.width ||
            Math.abs(held.width-a.width-6)>.1 || mouseLens.material(held,1,false).magnification<=1)
          throw Error("Mouse failed to lift the selected tab in place");
        // Just over the boundary the incoming label owns the accent,
        // even though the lens still straddles both words.
        bar.style.setProperty("--gl-editor-tint","#ff0000");
        send("pointermove",.52,"mouse");
        await frame();
        const mouseInk = mousePlate.material(area,1,false).foreground.getContext("2d");
        const red = tab => mouseInk.getImageData(tab.x-area.x,tab.y-area.y,tab.width,tab.height)
          .data.some((r,i,pixels)=>i%4===0 && r>200 && pixels[i+1]<60 && pixels[i+2]<60);
        if (red(a) || !red(b) || mouseLens.material(held,1,false).magnification>1.01 ||
            dock.value!==photo.id)
          throw Error("Mouse crossover split a label or switched pages early");
        bar.style.removeProperty("--gl-editor-tint");
        send("pointercancel",0,"mouse");
        mousePlate.destroy();
        mouseLens.destroy();
        await settled(0);
        if (!same(pixels,initial)) throw Error("Mouse cancellation left glass behind");
        for (const cancel of [true,false]) {
          // Prime the snapshot, then let the control schedule the drag.
          surface.invalidate();
          await frame();
          send("pointerdown",0);
          send("pointermove",.5);
          await frame();
          if (same(pixels,initial)) throw Error(backend+" did not refract during tracking");
          await settled(3);
          await compare("during drag");
          if (cancel) {
            // Sample the packaged ink layer at the midpoint. Both labels
            // must contain the accent before selection changes.
            bar.style.setProperty("--gl-editor-tint","#ff0000");
            let appearance;
            const [base,lens] = tabDockLayers(dock,{finish:(_,__,dark)=>{ appearance=dark; return {}; }});
            const box = bar.getBoundingClientRect();
            base.material(box,1,true);
            if (appearance!==true) throw Error("Dock lost dark appearance before painting");
            const first = base.material(box,1,false);
            const plate = base.paintBounds(box);
            if (plate.width <= box.width || Math.abs(plate.x+plate.width/2-box.x-box.width/2)>.01 ||
                photo.getBoundingClientRect().x!==a.x || batch.getBoundingClientRect().x!==b.x)
              throw Error("Optical spread moved the tab targets or lost its center");
            const raised = face.getBoundingClientRect();
            const glass = lens.material(raised,1,false);
            if (glass.magnification<1.1 || raised.height<=box.height || dock.value!==photo.id)
              throw Error("Dock lost its magnification between labels");
            const ctx = first.foreground.getContext("2d");
            for (const tab of [a,b]) {
              const {data} = ctx.getImageData(tab.x-box.x,tab.y-box.y,tab.width,tab.height);
              if (!data.some((r,i)=>i%4===0 && r>200 && data[i+1]<60 && data[i+2]<60))
                throw Error("Moving accent missed a neighboring label");
            }
            if (first.foregroundKey!==base.material(box,1,false).foregroundKey)
              throw Error("A stationary lens rebuilt its artwork");
            // Hold position fixed. Only pressure changes. Sample a clear
            // patch between the two labels inside the travelling plate.
            let pressure, deformation = 0;
            const [plateLayer,glassLayer] = tabDockLayers({
              indicator:dock.indicator, get lift() { return pressure; },
              get deformation() { return deformation; }
            },{elasticity:.1});
            for (const dark of [true,false]) {
              const widths = [];
              const samples = [0,.5,1].map(value=>{
                pressure = value;
                const {foreground} = plateLayer.material(box,1,dark);
                widths.push(foreground.width);
                return foreground.getContext("2d").getImageData(foreground.width/2,box.height/2,1,1).data[3];
              });
              if (new Set(widths).size!==1 || widths[2]!==Math.round(plateLayer.paintBounds(box).width))
                throw Error("Dock resized its texture during lift or resampled the settled labels");
              if (!(samples[0]>samples[1] && samples[1]>samples[2]))
                throw Error("Tab fill snapped during release "+samples);
            }
            // Exercise the actual lens bounds sent to the shader, keeping
            // pressure and spacing fixed. Explicit elasticity opts into
            // compression on an end pull as well as a stretch on a sweep.
            const [rest,sweep,end] = [0,1,-1].map(value=>{
              deformation = value;
              plateLayer.material(box,1,false);
              return face.getBoundingClientRect();
            });
            if (sweep.width<rest.width*1.09 || sweep.height>rest.height*.86 ||
                end.width>rest.width*.91 || end.height<rest.height*1.1 ||
                Math.abs(sweep.left+sweep.right-end.left-end.right)>.1)
              throw Error("A tab sweep or resisted end lost its shape or centre");
            plateLayer.destroy();
            glassLayer.destroy();
            base.destroy();
            lens.destroy();
            bar.style.removeProperty("--gl-editor-tint");
            if (face.style.scale) throw Error("Detached lens left a scaled target");
            send("pointermove",-.65);
            const pull = a.x-dock.indicator.getBoundingClientRect().x;
            if (pull<4 || pull>16.01 || dock.value!==photo.id)
              throw Error("Tab end failed to resist an outward pull");
            await settled(3);
            if (!(dock.deformation<-.9) || photo.getBoundingClientRect().x!==a.x)
              throw Error("An end hold lost compression or moved the target");
          }
          send("pointermove",.75);
          await frame();
          send(cancel ? "pointercancel" : "pointerup",1);
          for (const animation of dock.indicator.getAnimations()) await animation.finished;
          await settled(0);
          const phase = cancel ? "cancellation" : "release";
          if (reason) throw Error(reason);
          if (dock.value !== (cancel ? photo.id : batch.id))
            throw Error(backend+" wrong tab after "+phase+": "+dock.value);
          if (dock.lift!==0 || dock.deformation!==0 || face.style.transform)
            throw Error(backend+" residual lens after "+phase+": "+[dock.lift,dock.deformation,face.style.transform]);
          if (same(pixels,initial) !== cancel)
            throw Error(backend+" incorrect tab pixels after "+phase);
          await compare(cancel ? "after cancellation" : "after release");
          if (cancel) {
            const layers = tabDockLayers(dock);
            try {
              for (const dark of [false,true]) {
                const ctx = layers[0].material(area,1,dark).foreground.getContext("2d");
                // Sample above the glyphs, on the same row of the plate.
                const shade = tab => ctx.getImageData(tab.x+tab.width/2-area.x,10,1,1).data[1];
                if ((shade(a)-shade(b))*(dark ? 1 : -1)<12)
                  throw Error("Resting touch selection lost its contrast against the plate");
              }
            } finally { layers.forEach(layer=>layer.destroy()); }
          }
        }
        // Drive the actual compositor animation without relying on frame
        // delivery speed. A keyboard change starts with no finger pressure.
        const [plate,optic] = tabDockLayers(dock);
        const zoom = () => {
          plate.material(area,1,false);
          return optic.material(face.getBoundingClientRect(),1,false).magnification;
        };
        try {
          photo.click();
          const [glide] = dock.indicator.getAnimations();
          glide.pause();
          const samples = [0,16,80].map(ms=>{
            glide.currentTime = ms;
            return zoom();
          });
          if (samples[0]!==1 || samples[1]<=1 || samples[1]>=samples[2] || samples[2]<1.1)
            throw Error("Tab magnifier jumped on departure "+samples);
          const grip = dock.indicator.getBoundingClientRect();
          const at = (grip.left+grip.width/2-a.left-a.width/2)/(b.left-a.left);
          send("pointerdown",at);
          if (Math.abs(zoom()-samples[2])>.001) throw Error("Re-grip collapsed the moving lens");
          send("pointercancel",at);
        } finally {
          plate.destroy();
          optic.destroy();
        }
        // Vertical stripes should split along both horizontal lips of
        // the raised tab. Isolate dispersion from the bend and keyline.
        await settled(0);
        send("pointerdown",0,"touch");
        await settled(3);
        const layers = tabDockLayers(dock);
        const material = layers[1].material;
        let separate = false;
        layers[1].material = (...args)=>{
          const lens = material(...args);
          return separate ? lens : {...lens,dispersion:0};
        };
        surface.setLayout({layers});
        await frame();
        await frame();
        const neutral = pixels;
        separate = true;
        surface.invalidate();
        await frame();
        const box = face.getBoundingClientRect();
        function difference(y) {
          const x = Math.round(1.5*(box.left+box.width/2));
          const start = 4*(read.canvas.width*Math.floor(1.5*y)+x-20);
          let peak = 0;
          for (let i=start;i<start+40*4;i++)
            peak = Math.max(peak,Math.abs(pixels[i]-neutral[i]));
          return peak;
        }
        if (difference(box.top+2)<5 || difference(box.bottom-2)<5 || difference(box.top+box.height/2))
          throw Error(backend+" tab dispersion missing on a lip or leaking into the face");
        send("pointercancel",0,"touch");
      } finally {
        surface?.destroy();
        dock.destroy();
        host.remove();
      }
    },{src,backend});
  } finally {
    for (const style of styles) await style.evaluate(el => el.remove());
  }
}

// A clipped upload must produce exactly the same composite as a full
// repaint, including the very first frame after reusing or leaving a region.
export async function checkOverlay(page, src, backend) {
  const result = await page.evaluate(async ({src,backend}) => {
    const {mountSurface,loadShader,GlassProfiles} = await import(src);
    const gl = backend === "WebGL 2";
    if (gl) Object.defineProperty(navigator,"gpu",{value:undefined,configurable:true});
    const shader = await loadShader();
    const canvas = () => document.createElement("canvas");
    const read = canvas().getContext("2d",{willReadFrequently:true});
    const icon = canvas(), symbol = icon.getContext("2d");
    symbol.fillStyle = "#fc09";
    symbol.fillRect(20,30,140,70);
    const proto = gl ? WebGL2RenderingContext.prototype : GPUQueue.prototype;
    const method = gl ? "texSubImage2D" : "copyExternalImageToTexture";
    const upload = proto[method];
    const draw = gl ? "drawArrays" : "submit", submit = proto[draw];
    let draws = 0;
    proto[draw] = function(...args) {
      draws++;
      return submit.apply(this,args);
    };
    const allocate = proto.texStorage2D, blit = proto.blitFramebuffer;
    let overlayCanvas, allocations = 0, blitPixels = 0;
    if (gl) {
      proto.texStorage2D = function(...args) {
        if (this.canvas === overlayCanvas) allocations++;
        return allocate.apply(this,args);
      };
      proto.blitFramebuffer = function(...args) {
        if (this.canvas === overlayCanvas) blitPixels += (args[2]-args[0])*Math.abs(args[3]-args[1]);
        return blit.apply(this,args);
      };
    }
    // Texture growth copies existing pixels on the GPU. Count it separately
    // from uploads, and compare WebGPU scissor work with the fresh render.
    const encoder = gl ? proto : GPUCommandEncoder.prototype;
    const copyName = gl ? "copyTexSubImage2D" : "copyTextureToTexture";
    const copy = encoder[copyName];
    let copied = 0, shaded = 0, fresh = 0;
    encoder[copyName] = function(...args) {
      copied += gl ? args[6]*args[7] : args[2].width*args[2].height;
      return copy.apply(this,args);
    };
    const pass = gl ? null : GPURenderPassEncoder.prototype;
    const scissor = pass?.setScissorRect;
    if (pass) pass.setScissorRect = function(x,y,w,h) {
      shaded += w*h;
      return scissor.call(this,x,y,w,h);
    };
    let pixels = 0, calls = 0, frames = 0, full, partial;
    proto[method] = function(...args) {
      calls++;
      if (!gl) pixels += args[2].width * args[2].height;
      else if (args.length === 7) pixels += args[6].width * args[6].height;
      else pixels += args[4]*args[5];
      return upload.apply(this,args);
    };
    const host = document.body.appendChild(document.createElement("div"));
    host.innerHTML = "<div></div><div></div><div></div><div></div>";
    const [first,second,third,fourth] = host.children;
    first.style.cssText = "position:fixed;left:97.5px;top:143px;width:90px;height:38px";
    second.style.cssText = "position:fixed;left:118px;top:160px;width:42px;height:32px";
    third.style.cssText = "position:fixed;left:8px;top:6px;width:32px;height:26px";
    fourth.style.cssText = "position:fixed;left:31px;top:22px;width:82px;height:35px";
    let strength = 0, pair = false, clip, foreground, revision = 0, enabled = true, keyed = true;
    let finish, upper, extra = false, stacked = false, splitInk = false;
    function mount(overlay) {
      const art = canvas(), lens = canvas();
      const scrollSource = new EventTarget();
      const scroll = () => scrollSource.dispatchEvent(new Event("scroll"));
      if (overlay) overlayCanvas = lens;
      host.append(art,lens);
      art.style.cssText = lens.style.cssText = "position:fixed;inset:0;width:333px;height:247px";
      let resolve, reject;
      const surface = mountSurface({art,canvas:lens,shader,overlay,scrollSource,preferStandalone:overlay,
        layers:[{target:third,enabled:() => extra,material:() => ({radius:13,strength:.5})},
          {target:first,enabled:() => enabled,material:() => ({radius:18,strength,clip,
            foreground:overlay && splitInk ? undefined : foreground,...finish})},
          {target:first,enabled:() => splitInk && (overlay || !enabled),
            material:() => ({radius:0,foregroundOnly:true,clip,foreground,...finish})},
          {target:second,enabled:() => pair,material:() => ({radius:16,strength:.7,...upper})},
          {target:fourth,enabled:() => stacked,material:() => ({radius:17,strength:.4})}],
        backdropKey:() => overlay && keyed ? revision : undefined,
        paintBackdrop(el) {
          const ctx = el.getContext("2d");
          ctx.fillStyle = revision%2 ? "#eef2fa" : "#071234";
          ctx.fillRect(0,0,el.width,el.height);
          ctx.fillStyle = "#25a68f";
          for (let x=revision;x<el.width;x+=13) ctx.fillRect(x,0,5,el.height);
          ctx.fillStyle = "#dc591ccc";
          for (let y=revision;y<el.height;y+=11) ctx.fillRect(0,y,el.width,5);
        },
        onState(state) {
          if (!resolve) return;
          if (state.reason) return reject(Error(state.detail));
          if (!state.backend) return;
          if (state.backend !== backend) return reject(Error(state.mode));
          read.canvas.width = art.width;
          read.canvas.height = art.height;
          read.drawImage(art,0,0);
          if (!lens.hidden) read.drawImage(lens,0,0);
          resolve(read.getImageData(0,0,art.width,art.height).data);
          resolve = null;
        }});
      return {art,surface,scroll,draw:(geometryOnly = false) => new Promise((ok,fail) => {
        const timer = setTimeout(() => fail(Error("No "+backend+" frame")),10000);
        resolve = data => { clearTimeout(timer); ok(data); };
        reject = fail;
        if (typeof geometryOnly === "function") geometryOnly();
        else if (geometryOnly === "layout") surface.invalidateLayout();
        else if (geometryOnly) scroll();
        else surface.invalidate();
      })};
    }
    const reference = mount(false), candidate = mount(true);
    async function compare(geometryOnly = false) {
      shaded = 0;
      const expected = await reference.draw();
      fresh = shaded;
      pixels = calls = copied = shaded = blitPixels = 0;
      const actual = await candidate.draw(geometryOnly);
      const mismatch = actual.findIndex((value,i) => value !== expected[i]);
      if (mismatch >= 0 || actual.length !== expected.length) {
        throw Error(backend+" frame "+frames+" differs at "+mismatch+": "+actual[mismatch]+" vs "+expected[mismatch]);
      }
      frames++;
      return pixels;
    }
    try {
      await compare();
      if (gl && allocations !== 1) throw Error("A single overlay needs only its snapshot texture");
      for (let i=0;i<6;i++) {
        revision++;
        partial = await compare(true);
        full = reference.art.width*reference.art.height;
        if (!partial || partial >= full/2) throw Error("Unexpected small-lens upload "+partial);
        if (blitPixels) throw Error("Independent overlay copied the frame for presentation");
      }
      if (await compare()) throw Error("Repeated a stationary upload");
      // Deepen the blur twice inside the Clear footprint. The second
      // replacement also needs the previous filtered levels on an odd grid.
      finish = {radius:19,strength:.5};
      if (await compare(true) || copied !== partial) throw Error("Excess copy on blur growth: "+copied);
      const regularCopy = copied;
      Object.assign(first.style,{left:"112px",top:"150px",width:"60px",height:"24px"});
      // A 10-point blur crosses the next mip threshold. The 8-point
      // regular material reuses the previous levels and never grows.
      finish = {standard:{thickness:"thick"}};
      if (await compare() || copied < partial || copied >= full) throw Error("Excess copy on material growth: "+copied);
      const deeperCopy = copied;
      Object.assign(first.style,{left:"97.5px",top:"143px",width:"90px",height:"38px"});
      finish = undefined;
      await compare();
      // Cross the uploaded edge once, then take seven more one-pixel
      // steps inside the new footprint without reading the photo again.
      let motionUploads = 0, motionPixels = 0;
      for (let step=1;step<=8;step++) {
        first.style.left = (97.5+step)+"px";
        const uploaded = await compare(true);
        if (uploaded) motionUploads++;
        motionPixels += uploaded;
      }
      if (motionUploads !== 1) throw Error("Small moves needed "+motionUploads+" uploads");
      if (motionPixels >= partial/4) throw Error("Reuploaded the covered area "+motionPixels);
      // Reverse once and repeat vertically. A photo change invalidates
      // every previously covered pixel, even after a diagonal step.
      for (const [axis,value] of [["left",94],["top",137],["top",146]]) {
        first.style[axis] = value+"px";
        const exposed = await compare();
        if (!exposed || exposed >= partial/4) throw Error("Expected a narrow "+axis+" update, got "+exposed);
      }
      first.style.left = "113px";
      first.style.top = "121px";
      await compare();
      revision++;
      first.style.top = "120px";
      if (await compare() < partial*.9) throw Error("Reused pixels across artwork revisions");
      first.style.top = "143px";
      clip = {x:0,y:0,width:0,height:0};
      if (await compare()) throw Error("Uploaded a fully clipped lens");
      clip = undefined;
      first.style.left = "97.5px";
      for (strength of [.5,1,0,.3]) await compare();
      // The snapshot already has all blur levels. Adding a second lens
      // must not allocate another full-size WebGL color texture.
      const beforeOverlap = allocations;
      pair = true;
      await compare();
      if (allocations !== beforeOverlap) throw Error("Allocated a second overlay texture");
      pair = false;
      // On odd-height buffers, joined contours must keep the original
      // fragment coordinates for both axes of their screen derivatives.
      finish = {group:{spacing:24}};
      await compare();
      finish = {radius:19,strength:.5};
      revision++;
      const capsule = await compare();
      if (!capsule || capsule >= full/4 || blitPixels) throw Error("Excess capsule work "+capsule);
      // Move a Regular capsule one pixel along each axis. Even on a corner
      // step, the blur should shade less area than the fresh render.
      let diagonalPixels = 0, diagonalUploads = 0;
      for (let step=1;step<=48;step++) {
        first.style.left = (97.5+step)+"px";
        first.style.top = (143-step)+"px";
        diagonalPixels += await compare();
        diagonalUploads += calls;
        if (calls > 2 || blitPixels || (!gl && shaded >= fresh)) throw Error("Excess diagonal work at "+step);
      }
      if (!diagonalPixels || diagonalPixels >= 2*capsule || diagonalUploads > 10)
        throw Error("Excess diagonal uploads: "+diagonalPixels+" pixels in "+diagonalUploads+" calls");
      for (const step of [46,48,45,47]) {
        first.style.left = (97.5+step)+"px";
        first.style.top = (143-step)+"px";
        if (await compare()) throw Error("Lost the trailing edge during a reversal");
      }
      // Clear changes the base without updating the blur. A Regular lens
      // inside those new strips must rebuild the missing levels from it.
      finish.strength = 0;
      Object.assign(first.style,{left:"161px",top:"72px"});
      await compare();
      if (calls !== 2) throw Error("Expected two newly exposed edges");
      finish.strength = .5;
      Object.assign(first.style,{left:"204px",top:"35px"});
      if (await compare()) throw Error("Reuploaded a covered blur footprint");
      first.style.left = "97.5px";
      first.style.top = "143px";
      await compare();
      finish = {standard:{thickness:"regular"}};
      revision++;
      const material = await compare();
      if (!material || material >= full/4 || blitPixels) throw Error("Excess material work "+material);
      finish = undefined;
      // Same key, new sample footprint, a foreground and real layer overlap.
      for (const x of [-12,208.25,270,97.5]) { first.style.left = x+"px"; await compare(); }
      foreground = icon; await compare();
      clip = {x:109,y:148,width:40,height:30}; await compare();
      pair = true; await compare();
      symbol.clearRect(0,0,icon.width,icon.height);
      await compare(true); // The unkeyed lower foreground changed in place.
      symbol.fillRect(20,30,140,70);
      finish = {foregroundKey:1};
      await compare();
      if (await compare()) throw Error("Reuploaded clipped keyed artwork");
      // A separately composited track under a moving thumb must look
      // exactly like the same pixels painted directly into the panel.
      splitInk = true;
      upper = {role:"slider",strength:0,lift:1};
      await compare();
      second.style.left = "127px";
      if (await compare()) throw Error("Moving the thumb reuploaded stationary artwork");
      // With no enclosing panel, a translucent rail must still blend
      // with the photograph before the thumb samples it. Compare the
      // overlay with a full composite, including a cache hit and a clip.
      enabled = false;
      clip = undefined;
      await compare();
      if (copied + blitPixels >= full) throw Error("A bare rail copied the full frame");
      second.style.left = "118px";
      if (await compare()) throw Error("Moving the bare thumb reuploaded the rail");
      clip = {x:112,y:156,width:56,height:14};
      await compare();
      clip = undefined;
      enabled = true;
      upper = undefined;
      splitInk = false;
      await compare();
      symbol.clearRect(0,0,icon.width,icon.height);
      finish.foregroundKey++;
      await compare(true);
      symbol.fillRect(20,30,140,70);
      finish = undefined;
      clip = foreground = undefined;
      // Removing the artwork invalidates the lower glass. Only its old
      // scissor needs the original photograph again. Compare that upload
      // with a cold draw of the same lenses over the next photo.
      const repairedUpload = await compare();
      if (calls !== 1) throw Error("Expected one lower layer repair");
      revision++;
      const overlapUpload = await compare();
      if (!overlapUpload || overlapUpload >= full || copied+blitPixels >= full)
        throw Error("Full-frame work for a small overlapping pair");
      if (await compare()) throw Error("Repeated overlap setup");
      const overlapCopy = copied+blitPixels;
      if (!overlapCopy || overlapCopy >= full/8) throw Error("Excess lower glass copy "+overlapCopy);
      if (repairedUpload !== overlapCopy || repairedUpload >= overlapUpload)
        throw Error("Lower repair, scissor, cold upload: "+[repairedUpload,overlapCopy,overlapUpload]);
      // Shrinking the lower clip must erase its entire previous write.
      // Expanding back out repairs only the smaller clipped area. The
      // reference redraws the full scene, including every filtered level.
      clip = {x:112,y:156,width:56,height:14};
      if (await compare("layout") !== overlapCopy) throw Error("Kept pixels outside a shrinking clip");
      clip = undefined;
      if (await compare() !== 56*14) throw Error("Missed the previous clip during expansion");
      // With a single batch the snapshot returns to pure artwork.
      pair = false;
      if (await compare() !== overlapCopy) throw Error("Did not clear the removed lower composite");
      pair = true;
      await compare();
      if (await compare()) throw Error("Reintroduced lens did not settle");
      // Both lenses are fixed while the document scrolls. A forced
      // capture in the same tick must still have a freshly drawn canvas.
      draws = 0;
      for (let i=0;i<4;i++) {
        candidate.scroll();
        await new Promise(requestAnimationFrame);
      }
      if (draws) throw Error("Redrew stationary glass during scroll");
      for (let i=0;i<8;i++) {
        candidate.surface.invalidateLayout();
        await new Promise(requestAnimationFrame);
      }
      const stationaryDraws = draws;
      if (stationaryDraws) throw Error("Redrew stationary glass during layout");
      candidate.scroll();
      await candidate.draw();
      if (!draws) throw Error("Scroll swallowed an explicit invalidation");
      draws = 0;
      const forced = candidate.draw();
      candidate.surface.invalidateLayout();
      await forced;
      if (!draws) throw Error("Layout swallowed a pending capture");
      // Leave and re-enter the cached region without disturbing the lower glass.
      for (const x of [141,169,196,174,118]) {
        second.style.left = x+"px";
        await compare("layout");
        if (pixels >= overlapUpload || copied+blitPixels !== overlapCopy)
          throw Error("Rebuilt lower glass during tracking at "+x);
      }
      // A distant lower lens must survive even when the upper lens never
      // samples it. Then overlap all three and switch the last to a group.
      extra = true;
      await compare(); await compare();
      Object.assign(third.style,{left:"96px",top:"149px"});
      await compare(); await compare();
      upper = {group:{spacing:24}};
      second.style.width = "88px";
      await compare(); await compare();
      upper = undefined;
      extra = false;
      second.style.width = "42px";
      await compare();
      // The controls no longer touch, but the second lens can still
      // sample the first. Move beyond its full filter footprint next.
      second.style.top = "8px"; await compare();
      first.style.top = "199px"; await compare();
      if (blitPixels) throw Error("Separated lenses kept copying the frame");
      enabled = pair = false;
      if (await compare()) throw Error("Uploaded artwork with all lenses hidden");
      enabled = true; await compare();
      keyed = false; revision++; await compare();
      for (const {art} of [reference,candidate]) art.style.width = "307px";
      await compare();
      for (const {art} of [reference,candidate]) art.style.height = "204px";
      first.style.top = "188.5px";
      foreground = icon;
      await compare();

      // A photo can change on every frame under a toolbar and bottom dock.
      // Verify the gap against a fresh paint before and after moving into it.
      for (const {art} of [reference,candidate]) {
        art.style.width = "390px";
        art.style.height = "740px";
      }
      Object.assign(first.style,{left:"12px",top:"16px",width:"366px",height:"48px"});
      Object.assign(second.style,{left:"90px",top:"670px",width:"210px",height:"50px"});
      foreground = undefined;
      finish = {radius:24,strength:.5};
      upper = {radius:25,strength:.5};
      pair = keyed = true;
      const separated = await compare();
      // Both renderers now skip the gap. Bound both sets of scissors
      // (glass and mip passes) independently against the full canvas.
      if (!separated || separated >= 390*740/4 || calls !== 2 ||
          (!gl && (!(shaded && fresh) || Math.max(shaded, fresh) >= 390*740/5)))
        throw Error("Excess work between the toolbar and dock "+[separated,calls,shaded,fresh]);
      if (await compare()) throw Error("Reuploaded stationary controls");
      revision++;
      if (await compare() !== separated || calls !== 2) throw Error("Unexpected upload after panning");
      second.style.top = "668px";
      const strip = await compare();
      if (!strip || strip >= separated/4 || calls !== 1) throw Error("Reuploaded a stationary toolbar");
      second.style.top = "670px";
      if (await compare()) throw Error("Lost the dock on a short reversal");

      // Both controls leave their sampling bounds on the same frame. Pan
      // towards the center, reverse, then change the underlying artwork.
      revision++;
      if (await compare() !== separated) throw Error("Stale separated artwork");
      const pairedMotion = [];
      for (const dy of [2,4,6,8,10,12,10,8,6,4,2,0]) {
        first.style.top = 16+dy+"px";
        second.style.top = 670-dy+"px";
        const changed = await compare();
        pairedMotion.push([calls, changed]);
      }
      const [[uploads, advanced], ...reversal] = pairedMotion;
      if (uploads !== 2 || !advanced || advanced >= separated/4 ||
          reversal.some(([n,area]) => n || area)) throw Error("Reuploaded both moving controls");
      revision++;
      if (await compare() !== separated || calls !== 2) throw Error("Missed moving backdrop change");
      extra = true;
      third.style.top = "358px";
      if (!await compare()) throw Error("Reused unpainted pixels between controls");

      // A lens over the toolbar puts all three lower controls into
      // the snapshot. Moving the middle one must erase its previous
      // pixels without uploading the clear space above and below it.
      stacked = true;
      await compare();
      third.style.left = "20px";
      const rows = await compare();
      if (calls !== (gl ? 3 : 1) || !rows || (gl && rows >= 390*740/4))
        throw Error("Unexpected "+backend+" backdrop repairs "+[calls,rows]);
      if (await compare()) throw Error("Repeated a sparse repair");

      // Two independent stacks must restore both lower lenses without
      // copying the gap. The last frame came from a single dense region.
      third.style.top = "661px";
      third.style.left = "100px";
      revision++;
      if (await compare() >= 390*740/2 || calls !== 2) throw Error("Merged distant stacks");
      if (await compare() || !(copied+blitPixels) || copied+blitPixels >= 390*740/5)
        throw Error("Restored the gap between lower lenses");
      // Move only the two lower plates. Both old scissors must be
      // repaired without reuploading the entire photograph or its gap.
      third.style.left = "110px";
      first.style.left = "10px";
      const bandRepair = await compare();
      const repairCalls = calls;
      revision++;
      const bandCold = await compare();
      if (calls !== 2 || repairCalls !== 2 || !bandRepair || bandRepair >= bandCold)
        throw Error("Reuploaded separated stacks "+[bandRepair,bandCold,repairCalls,calls]);
      first.style.left = "12px";
      third.style.left = "100px";
      await compare();
      upper.strength = 1;
      await compare();
      upper.strength = 0;
      await compare();
      stacked = extra = false;
      // Rotate to an odd grid. Regular fits inside the previous Clear
      // footprints but needs deeper blur. Copy only the valid base pixels.
      for (const {art} of [reference,candidate]) {
        art.style.width = "741px";
        art.style.height = "389px";
      }
      Object.assign(first.style,{left:"16px",top:"12px",height:"365px",width:"48px"});
      Object.assign(second.style,{left:"670px",top:"90px",height:"210px",width:"50px"});
      upper.strength = finish.strength = 0;
      const sidebars = await compare();
      if (!sidebars || sidebars >= 741*389/2 || calls !== 2) throw Error("Merged opposite sidebars");
      upper.strength = finish.strength = .5;
      if (await compare() || copied !== sidebars) throw Error("Copied the gap when growing the blur");
      // The same optimization applies on the other axis. Invalidate art
      // first to discard the wider clear footprints. Restore with a fresh
      // key so the next strength change exercises the original boundary.
      revision++;
      const narrow = await compare();
      first.style.left = "18px";
      second.style.left = "668px";
      const sideStrips = await compare();
      if (calls !== 2 || !sideStrips || sideStrips >= narrow/4)
        throw Error("Reuploaded both moving sidebars");
      first.style.left = "16px";
      second.style.left = "670px";
      if (await compare()) throw Error("Missed sidebar reversal");
      revision++;
      if (await compare() !== narrow || calls !== 2) throw Error("Stale sidebar sampling regions");
      // At full frost the two regions exceed half the viewport. Use a
      // single upload, then split again when fresh artwork needs less.
      upper.strength = finish.strength = 1;
      if (await compare() !== 741*389 || calls !== 1) throw Error("Unexpected full frost upload");
      keyed = false;
      revision++;
      upper.strength = finish.strength = .5;
      if (await compare() >= sidebars || calls !== 2) throw Error("Merged unkeyed sidebars");
      // Measure a 6 px calibration mark through the optical center. Matching
      // two renderers alone would miss a lens that shrank the mark on both.
      Object.assign(first.style,{left:"20px",top:"10px",width:"100px",height:"44px"});
      Object.assign(second.style,{left:"42px",top:"12px",width:"56px",height:"40px"});
      symbol.fillStyle = "#000";
      symbol.fillRect(0,0,icon.width,icon.height);
      symbol.fillStyle = "#fff";
      symbol.fillRect(141,0,18,icon.height);
      foreground = icon;
      keyed = true;
      finish = {foregroundKey:19};
      upper = {role:"slider",lift:1,strength:0};
      function lineWidth() {
        const row = read.getImageData(58,32,24,1).data;
        return row.reduce((sum,v,i)=>sum+Number(i%4===0 && v>127),0);
      }
      await compare();
      const normal = lineWidth();
      upper.magnification = 1.5;
      if (await compare()) throw Error("Changing magnification uploaded new artwork");
      const magnified = lineWidth();
      if (normal>6 || magnified<8 || magnified>10)
        throw Error(backend+" failed to magnify the center mark: "+normal+" → "+magnified);
      // An almost flat lens used to keep its full transfer until the last
      // frame. Sample the magnified mark against the actual bare artwork.
      const stripPixels = () => read.getImageData(58,32,24,1).data;
      const held = stripPixels();
      upper.lensOpacity = .5;
      if (await compare()) throw Error("Fading a lens uploaded new artwork");
      const half = stripPixels();
      upper.lensOpacity = 0;
      await compare();
      const flat = stripPixels();
      pair = false;
      await compare();
      const bare = stripPixels();
      if (!flat.every((v,i)=>v===bare[i]) ||
          !half.every((v,i)=>Math.abs(v-(held[i]+bare[i])/2)<=1))
        throw Error(backend+" did not fade the whole lens back to its source pixels");
      // One-pixel bars reveal undersampling along the steepest part of
      // the bevel. Keep the center detail and blend only the squeezed bars.
      const profiles = new GlassProfiles();
      profiles.set("frost.active.clear",0);
      pair = true;
      upper = {role:"switch",profiles,strength:0,lift:.14,magnification:1.5,dispersion:0};
      symbol.fillStyle = "#000";
      symbol.fillRect(0,0,icon.width,icon.height);
      symbol.fillStyle = "#fff";
      for (let x=0;x<icon.width;x+=6) symbol.fillRect(x,0,3,icon.height);
      finish = {foregroundKey:20};
      await compare();
      const row = read.getImageData(70,32,28,1).data.filter((_,i)=>i%4===0);
      const contrast = values => Math.max(...values)-Math.min(...values);
      // Exclude the outermost pixel, which also carries the glass outline.
      if (contrast(row.slice(0,20))<120 || contrast(row.slice(23,27))>65)
        throw Error(backend+" lost center detail or aliased the bevel: "+row.join(" "));
      // Move a clear lens across the edge of a neutral rail. Compare
      // against dispersion off to exclude the ordinary rim and highlight.
      const scan = () => read.getImageData(42,12,56,40).data;
      for (const dark of [true,false]) {
        symbol.fillStyle = dark ? "#000" : "#fff";
        symbol.fillRect(0,0,icon.width,icon.height);
        symbol.fillStyle = dark ? "#444" : "#bbb";
        symbol.fillRect(0,20,icon.width,110);
        finish.foregroundKey++;
        await compare();
        const neutral = scan();
        upper.dispersion = .2;
        if (await compare()) throw Error("Changing dispersion uploaded artwork");
        const split = scan(), peaks = [0,0,0,0];
        for (let i=0;i<split.length;i+=4) {
          const r = split[i]-neutral[i], b = split[i+2]-neutral[i+2];
          const x = i/4%56, y = Math.floor(i/224);
          const straight = (x>=16 && x<40) || (y>=16 && y<24);
          if ((straight && (r || b)) || Math.abs(r+b)>2 || Math.abs(r)>16 ||
              split[i+1]!==neutral[i+1] || split[i+3]!==neutral[i+3])
            throw Error(backend+" unexpected split at "+[x,y,r,b]);
          const corner = Number(x>=28)+2*Number(y>=20);
          const direction = (corner===0 || corner===3)===dark ? 1 : -1;
          peaks[corner] = Math.max(peaks[corner],direction*(r-b));
        }
        if (Math.min(...peaks)<3) throw Error(backend+" wrong shoulder response "+peaks);
        upper.dispersion = 0;
        if (await compare() || !scan().every((v,i)=>v===neutral[i]))
          throw Error("Disabling dispersion did not restore the full lens");
      }
      // A vertical edge under the tab has opposite colour order on its
      // two lips. Comparing the backends alone missed a reversed prism.
      upper = {role:"switch",profiles,strength:0,bend:-7,controlBevel:"tab",dispersion:0};
      symbol.fillStyle = "#444";
      symbol.fillRect(0,0,icon.width,icon.height);
      symbol.fillStyle = "#bbb";
      symbol.fillRect(icon.width/2,0,icon.width/2,icon.height);
      finish.foregroundKey++;
      await compare();
      const stripe = y => read.getImageData(69,y,2,1).data;
      const splitAt = y => {
        const p = stripe(y);
        return (p[2]+p[6]-p[0]-p[4])/2;
      };
      const middle = stripe(32);
      if ([15,48].some(y=>Math.abs(splitAt(y))>1))
        throw Error(backend+" tinted a neutral tab with dispersion off");
      upper.dispersion = .75;
      if (await compare()) throw Error("Changing tab dispersion uploaded artwork");
      const topSplit = splitAt(15), bottomSplit = splitAt(48), center = stripe(32);
      if (topSplit<20 || bottomSplit>-20 || !middle.every((v,i)=>v===center[i]))
        throw Error(backend+" lost tab lip separation or sharp center "+[topSplit,bottomSplit]);
      // Two colours meet directly under the playhead. The upper rim
      // should pick up each half locally, even when the fill reverses.
      // A switch at the same position must keep its own neutral bevel.
      upper = {role:"slider",profiles,strength:0,lift:1,controlBevel:"track"};
      for (const reverse of [false,true]) {
        symbol.fillStyle = "#ddd";
        symbol.fillRect(0,0,icon.width,icon.height);
        for (let side=0;side<2;side++) {
          symbol.fillStyle = Boolean(side)===reverse ? "#f00" : "#00f";
          symbol.fillRect(side*150,65,150,20);
        }
        finish.foregroundKey++;
        await compare();
        const tint = x => {
          const [r,,b] = read.getImageData(x,12,1,1).data;
          return (r-b)*(reverse ? -1 : 1);
        };
        if (tint(64)<24 || tint(75)>-24)
          throw Error(backend+" lost local rail reflections: "+[tint(64),tint(75)]);
        upper.role = "switch";
        if (await compare() || Math.max(Math.abs(tint(64)),Math.abs(tint(75)))>2)
          throw Error(backend+" applied slider reflections to a switch");
        upper.role = "slider";
      }
      // Pull a full-height sheet over the same source twice. Compare the
      // standalone overlay with fresh full renders, including a reversal.
      pair = false;
      foreground = clip = undefined;
      Object.assign(first.style,{left:"6px",top:"-148px",width:"320px",height:"240px"});
      finish = {role:"pull-sheet",strength:0,radius:48,dispersion:0};
      const edgeRows = () => read.getImageData(114,64,100,28).data;
      await compare();
      const achromatic = edgeRows();
      finish.dispersion = .8;
      await compare();
      const pulled = edgeRows();
      let peak = 0;
      for (let i=0;i<pulled.length;i++) {
        const delta = Math.abs(achromatic[i]-pulled[i]);
        if (delta && (i<23*400 || i%4===1 || i%4===3))
          throw Error(backend+" sheet split outside the edge or in green/alpha");
        peak = Math.max(peak,delta);
      }
      if (peak<20) throw Error(backend+" missing straight-edge dispersion");
      for (const top of [-140.5,-119,-119,-140.5,-148]) {
        first.style.top = top+"px";
        await compare();
      }
      if (!edgeRows().every((v,i)=>v===pulled[i])) throw Error("Sheet changed on reversal");
      if (gl) {
        // Reject the optimized pass once, after the driver has accepted
        // its commands. No frame from that rejected pass may be reused.
        Object.assign(first.style,{left:"20px",top:"10px",width:"100px",height:"44px"});
        finish = {strength:.5,foregroundKey:++revision};
        foreground = icon;
        pair = true;
        upper = {role:"slider",lift:1,strength:0};
        const getError = proto.getError;
        let reject = true;
        proto.getError = function() {
          const code = getError.call(this);
          if (!code && reject && this.canvas === overlayCanvas) {
            reject = false;
            return this.INVALID_OPERATION;
          }
          return code;
        };
        try {
          await compare();
          if (reject || !copied) throw Error("Overlay did not rebuild its lower layer after rejection");
          for (const x of [24, 36, 24]) {
            second.style.left = x+"px";
            if (await compare()) throw Error("Recovered overlay discarded its snapshot on drag");
          }
          revision++;
          if (await compare() !== 741*389) throw Error("Recovered overlay retried a cropped upload");
        } finally {
          proto.getError = getError;
        }
      }
      // Wait for real DOM notifications. A manual invalidation would
      // conceal a lens left behind when an inner pane scrolls or when
      // padding changes without changing the observed content size.
      const pane = host.appendChild(document.createElement("div"));
      pane.style.cssText = "position:fixed;inset:0;width:280px;height:140px;box-sizing:border-box;overflow:auto";
      pane.innerHTML = '<div style="height:400px;padding:52px 20px"><div style="box-sizing:content-box;width:80px;height:44px"></div></div>';
      const target = pane.firstChild.firstChild;
      const layers = [{target:pane,material:() => ({radius:18,strength:.3})},
        {target,material:() => ({radius:22,strength:.5})}];
      reference.surface.setLayout({layers});
      candidate.surface.setLayout({layers,scrollSource:host});
      // Drain the initial observations before changing the projection.
      for (let i=0;i<4;i++) await new Promise(requestAnimationFrame);
      let previous = await reference.draw();
      for (const change of [
        () => { pane.scrollTop = 30; },
        () => { target.style.paddingRight = "40px"; },
        () => { target.style.borderTop = "8px solid transparent"; },
        () => { pane.scrollTop = 0; },
        () => { pane.style.paddingLeft = "30px"; },
      ]) {
        const actual = await candidate.draw(change);
        const expected = await reference.draw();
        if (expected.every((v,i) => v === previous[i])) throw Error("No visible geometry change");
        if (!expected.every((v,i) => v === actual[i])) throw Error(backend+" missed a pane update");
        previous = expected;
      }
      // Scroll stays inside a shadow tree. A nested pane can move both
      // a private layer and a light-DOM control assigned to its slot.
      const shell = host.appendChild(document.createElement("section"));
      const root = shell.attachShadow({mode:"closed"});
      const inner = root.appendChild(document.createElement("section"));
      inner.attachShadow({mode:"open"}).append(pane);
      for (const slotted of [false,true]) {
        if (slotted) {
          target.replaceWith(document.createElement("slot"));
          inner.append(target);
        }
        // Only the moving layer participates. Do not rely on the pane
        // itself being a glass target to discover the scroll source.
        const moving = layers.slice(1);
        reference.surface.setLayout({layers:moving});
        candidate.surface.setLayout({layers:moving});
        for (let i=0;i<4;i++) await new Promise(requestAnimationFrame);
        const before = await reference.draw();
        const actual = await candidate.draw(() => { pane.scrollTop = slotted ? 0 : 30; });
        const expected = await reference.draw();
        if (expected.every((v,i) => v === before[i]) || !expected.every((v,i) => v === actual[i]))
          throw Error(backend+" missed a shadow scroll");
      }
      candidate.surface.setBackdrop(null);
      if (candidate.art.width !== 1 || candidate.art.height !== 1) throw Error("Retained revoked art");
      return {frames,full,partial,regularCopy,deeperCopy,motionUploads,motionPixels,diagonalUploads,diagonalPixels,
        overlapUpload,overlapCopy,repairedUpload,bandRepair,bandCold,capsule,material,separated,strip,pairedMotion,narrow,sideStrips,stationaryDraws};
    } finally {
      reference.surface.destroy();
      candidate.surface.destroy();
      host.remove();
      proto[method] = upload;
      proto[draw] = submit;
      encoder[copyName] = copy;
      if (pass) pass.setScissorRect = scissor;
      if (gl) {
        proto.texStorage2D = allocate;
        proto.blitFramebuffer = blit;
      }
    }
  },{src,backend});
  assert(result.partial < result.full/2);
  return result;
}
