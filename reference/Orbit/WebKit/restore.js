// Only the optional iPhone resize diagnostic installs this callback. The
// ordinary loss replay does not wrap driver calls or resize the native view.
window.orbitRestore = (gl, first) => {
  const report = first.restore = {trace};
  const viewport = () => [innerWidth,innerHeight];
  function countLinks() {
    report.relinked = 0;
    report.attemptsBeforeLink = window.orbitMemory.length;
    const link = gl.linkProgram;
    gl.linkProgram = function() {
      report.relinked++;
      return link.apply(this,arguments);
    };
  }
  // Observe the exact failure signal. Only an explicit control run may
  // click the existing button, and never after a texture or draw failure.
  const warn = console.warn;
  console.warn = function(message,reason,error) {
    if (reason==="webgl-pipeline") {
      if (message==="Glassloom rebuilding restored WebGL pipeline" &&
          error?.message==="WebGL pipeline setup failed (0x501)") {
        countLinks();
      } else if (manual && message==="Glassloom switched to an opaque surface" &&
                 error?.message==="WebGL glass pass failed (0x501)" && !("retry" in report)) {
        const button = document.getElementById("retry");
        const retry = new MutationObserver(()=>{
          if (button.hidden) return;
          retry.disconnect();
          report.retry = performance.now();
          countLinks();
          button.click();
        });
        retry.observe(button,{attributes:true,attributeFilter:["hidden"]});
      }
    }
    return warn.apply(this,arguments);
  };
  window.webkit.messageHandlers.contact.postMessage({resize:"loss"});
  gl.canvas.addEventListener("webglcontextlost",()=>{
    report.lost = viewport();
  },{once:true,capture:true});
  gl.canvas.addEventListener("webglcontextrestored",()=>{
    report.restored = viewport();
    if (!trace) return;
    // Inspect this particular context from restoration until the original
    // renderer's first getError. Preserve every observed error for that
    // renderer, in order, including an error already pending at restoration.
    const calls = report.calls = [], pending = [], methods = [];
    const read = gl.getError.bind(gl);
    function sample(name) {
      const code = read();
      if (code!==gl.NO_ERROR) pending.push(code);
      calls.push([name,performance.now(),code]);
    }
    sample("restored");
    const timer = setInterval(()=>sample("idle"),4);
    for (let p=Object.getPrototypeOf(gl); p && p!==Object.prototype; p=Object.getPrototypeOf(p)) {
      for (const [name,descriptor] of Object.entries(Object.getOwnPropertyDescriptors(p))) {
        if (name==="constructor" || name==="getError" || Object.hasOwn(gl,name) ||
            typeof descriptor.value!=="function") continue;
        methods.push(name);
        gl[name] = function(...args) {
          sample("before " + name);
          const result = descriptor.value.apply(this,args);
          sample(name);
          return result;
        };
      }
    }
    gl.getError = function() {
      clearInterval(timer);
      const code = pending.shift() ?? read();
      calls.push(["driverCheck",performance.now(),code]);
      for (const name of methods) delete gl[name];
      if (!pending.length) delete gl.getError;
      return code;
    };
  },{once:true,capture:true});
};
