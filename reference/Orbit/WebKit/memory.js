// Only for explicit fault probes in the disposable WKWebView. Always
// submit the real high-density draw. Never hide a genuine driver error.
// Limit instrumentation to initial startup and its one recovery draw.
(() => {
  Object.defineProperty(navigator,"gpu",{value:undefined});
  const attempts = window.orbitMemory = [];
  window.orbitFault = fault;
  const proto = WebGL2RenderingContext.prototype;
  const {texStorage2D,texImage2D,drawArrays,getError,blitFramebuffer} = proto;
  const starting = gl => gl.canvas.id==="glass" && !document.querySelector("#player[data-gl-live]");
  function attempt(gl) {
    const {width,height} = gl.canvas;
    let row = attempts.at(-1);
    if (!row || row.width!==width || row.height!==height) {
      row = {width,height,viewport:[innerWidth,innerHeight],draws:0,textures:[]};
      attempts.push(row);
    }
    return row;
  }
  proto.texStorage2D = function(target,levels,format,width,height) {
    if (starting(this)) attempt(this).textures.push({width,height,levels,rgba8:format===this.RGBA8});
    return texStorage2D.apply(this,arguments);
  };
  proto.texImage2D = function(target,level,format,layout,type,image) {
    if (starting(this)) attempt(this).textures.push({width:image.width,height:image.height,levels:1,
      rgba8:level===0 && format===this.RGBA && layout===this.RGBA && type===this.UNSIGNED_BYTE});
    return texImage2D.apply(this,arguments);
  };
  proto.drawArrays = function() {
    const result = drawArrays.apply(this,arguments);
    if (starting(this)) attempt(this).draws++;
    return result;
  };
  if (fault==="RejectedCopy") proto.blitFramebuffer = function(x0,y0,x1,y1) {
    const result = blitFramebuffer.apply(this,arguments);
    if (starting(this) && attempts.length===2 && y1<y0 && !this.getParameter(this.READ_FRAMEBUFFER_BINDING)) {
      attempts[1].flipped = performance.now();
      proto.blitFramebuffer = blitFramebuffer;
    }
    return result;
  };
  proto.getError = function() {
    const real = getError.call(this);
    if (real!==this.NO_ERROR || !starting(this)) return real;
    if (attempts.length===1 && attempts[0].draws && !("injected" in attempts[0]) &&
        this.canvas.width>innerWidth && this.canvas.height>innerHeight) {
      if (fault!=="RejectedCopy") proto.getError = getError;
      attempts[0].injected = performance.now();
      if (fault!=="LostContext") return this.OUT_OF_MEMORY;
      const ext = this.getExtension("WEBGL_lose_context");
      this.canvas.addEventListener("webglcontextlost",()=>{
        setTimeout(()=>ext.restoreContext(),50);
      },{once:true});
      window.orbitRestore?.(this, attempts[0]);
      ext.loseContext();
    }
    if (attempts[1]?.flipped!==undefined) {
      proto.getError = getError;
      attempts[1].rejected = performance.now();
      return this.INVALID_OPERATION;
    }
    return real;
  };
})();
