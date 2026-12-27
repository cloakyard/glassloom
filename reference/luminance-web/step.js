// WKWebView executes this function body after the unmodified demo loads.
const byID = id => document.getElementById(id);
const slider = byID("volume");
const labels = document.querySelectorAll("#name, output, #stops span");
const status = document.querySelector("[role=status]");
const frame = () => new Promise(requestAnimationFrame);
const start = performance.now();
while (byID("lens").hidden && performance.now() - start < 15000) await frame();
if (byID("lens").hidden) throw Error(status.textContent + " " + byID("diagnostic").textContent);
if (step === "enable" || step === "disable") byID("auto").click();
if (step === "reverse" || step === "return" || step === "dark") byID("swap").click();
const amount = {clear:0, reset:0, regular:50, frosted:100}[step];
if (amount !== undefined) {
  slider.valueAsNumber = amount;
  slider.dispatchEvent(new Event("input", {bubbles:true}));
}
for (let n = 0; n < 5; n++) await frame();
await new Promise(done => setTimeout(done, 500));
const art = byID("art");
const rgb = Array.from(art.getContext("2d").getImageData(4,4,1,1).data);
return {
  step, mode:status.textContent, enabled:byID("auto").getAttribute("aria-pressed"),
  value:slider.valueAsNumber, rgb, scale:devicePixelRatio, width:innerWidth, height:innerHeight,
  agent:navigator.userAgent, labels:Array.from(labels, label => {
    const {x,y,width,height} = label.getBoundingClientRect();
    return {text:label.textContent, inline:label.style.color, color:getComputedStyle(label).color,
      backing:label.dataset.glContrastBacking ?? null, box:[x,y,width,height]};
  }),
};
