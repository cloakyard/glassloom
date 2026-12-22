// Two original companion tracks. Render once at build time so playback,
// seeking, interruptions and output routing all use one native audio element.
export function arrangement(name,samples) {
  const rate = 32000, night = name === "hour", bar = night ? 3 : 2;
  const chords = night
    ? [[38,54,57,61,64],[35,54,57,62,66],[31,55,59,62,69],[33,52,59,61,64]]
    : [[36,55,59,62,64],[33,57,60,64,67],[29,53,57,60,64],[31,55,57,62,67]];
  const mix = new Float32Array(rate*2*(bar*12+4));
  function note(instrument,root,key,time,level,pan,length) {
    const source = samples[instrument], step = 2**((key-root)/12);
    const offset = Math.round(time*rate)*2;
    const frames = Math.min(Math.floor((source.length-1)/step),Math.round(length*rate),(mix.length-offset)/2);
    for (let i=0;i<frames;i++) {
      const pos = i*step, j = Math.floor(pos);
      const amp = Math.min(1,i/80,(frames-i)/5200)*level;
      const value = (source[j]+(source[j+1]-source[j])*(pos-j))*amp;
      mix[offset+i*2] += value*(1-pan);
      mix[offset+i*2+1] += value*(1+pan);
    }
  }
  for (let i=0;i<=12;i++) {
    const [bass,...chord] = chords[i%4], start = i*bar;
    const piano = (n,t,level) => note("piano-f4",65,n,start+t,level,(n-63)/65,3);
    note("bass-d1",26,bass,start,.38,-.08,bar);
    chord.forEach((n,j)=>piano(n,j*(night?.14:.028),.20));
    if (i === 12) break;
    if (night) {
      piano(chord[(i+2)%4]+12,1.5,.22);
      if (i%2) piano(chord[(i+1)%4]+12,2.25,.12);
    } else {
      for (const j of [1,3,4,6,7]) {
        const key = chord[(i+j)%4]+(j === 4 ? 0 : 12);
        note("marimba-c4",72,key,start+j/4,.18,j%2?.32:-.3,.62);
      }
      piano(chord[(i+1)%4]+12,1,.19);
    }
  }
  let peak = 0;
  for (const v of mix) peak = Math.max(peak,Math.abs(v));
  if (!(peak > 0)) throw Error("Empty arrangement");
  const gain = .78/peak;
  for (let i=0;i<mix.length;i++) mix[i] *= gain;
  return mix;
}
