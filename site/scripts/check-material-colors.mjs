// Measure the two actual DOM ink colors over the same GPU-painted swatch.
// Zero blur isolates the live finish from the adjacent background colors.
import assert from "node:assert/strict";
import sharp from "sharp";

async function paint({src,backend,stress}) {
  const {mountSurface,materialLayer,thicknesses,loadShader} = await import(src);
  document.body.innerHTML = `<style>
    body{margin:0;display:flex}canvas{position:absolute;inset:0;width:100%;height:100%}
    section{position:relative;width:512px;height:512px}
    span{position:absolute;inset:0;background:repeating-linear-gradient(to right,
      transparent 0 3px,currentColor 3px 5px,transparent 5px 8px)}
    span.gl-material-secondary{left:2px}
  </style><canvas></canvas><canvas hidden></canvas>`;
  const [art,canvas] = document.querySelectorAll("canvas");
  const profile = () => stress ? {blurScale:0,tintScale:0,saturation:2} : {blurScale:0};
  const layers = thicknesses.map(thickness=>{
    const el = document.body.appendChild(document.createElement("section"));
    el.className = "gl-material";
    el.innerHTML = '<span></span><span class="gl-material-secondary"></span>';
    const layer = materialLayer(el,thickness,profile);
    layer.protectText = true;
    return layer;
  });
  function paintBackdrop(el) {
    const ctx = el.getContext("2d");
    for (let i=0;i<4096;i++) {
      ctx.fillStyle = "#"+i.toString(16).padStart(3,"0");
      for (let j=0;j<5;j++) ctx.fillRect(j*512+i%64*8,Math.floor(i/64)*8,8,8);
    }
  }
  let state;
  mountSurface({art,canvas,layers,paintBackdrop,shader:loadShader,pixelRatio:1,
    webgpu:backend==="WebGPU",webgl:backend==="WebGL 2",onState:s=>state=s});
  const start = performance.now();
  while (state?.backend!==backend) {
    if (state?.reason || performance.now()-start>10000) throw Error(JSON.stringify(state));
    await new Promise(requestAnimationFrame);
  }
  return thicknesses;
}

const linear = Array.from({length:256},(_,i)=> i<=10 ? i/255/12.92 : ((i/255+.055)/1.055)**2.4);

export async function checkMaterialColors(page,src,backend,colorScheme,stress) {
  await page.addStyleTag({url:new URL("./layout.css",new URL(src,page.url())).href});
  const names = await page.evaluate(paint,{src,backend,stress});
  const {data,info} = await sharp(await page.screenshot()).removeAlpha().raw().toBuffer({resolveWithObject:true});
  assert.deepEqual([info.width,info.height,info.channels],[512*names.length,512,3]);
  const light = colorScheme==="light";
  const luma = i => .05+.2126*linear[data[i]]+.7152*linear[data[i+1]]+.0722*linear[data[i+2]];
  return names.map((name,j)=>{
    let primary=Infinity, secondary=Infinity, black;
    for (let i=0;i<4096;i++) {
      // Sample x=1 (bare), 4 (primary) and 6 (secondary) inside each
      // 8 px swatch, clear of the stripe edges and adjacent colors.
      const p = 3*((Math.floor(i/64)*8+4)*info.width+j*512+i%64*8);
      const face = luma(p+3), first = luma(p+12), second = luma(p+18);
      if (!i) black = face;
      if (i===4095) assert(face>black,name+" lost the live backdrop");
      primary = Math.min(primary,light ? face/first : first/face);
      secondary = Math.min(secondary,light ? face/second : second/face);
      if (!(primary>=4.5 && secondary>=4.5)) {
        const rgb = i.toString(16).padStart(3,"0");
        assert.fail(`${backend} ${colorScheme} ${name} stress=${stress} #${rgb} minima ${primary}, ${secondary}`);
      }
    }
    assert(primary>secondary,name+" lost the distinction between ink roles");
    return {name,primary,secondary};
  });
}
