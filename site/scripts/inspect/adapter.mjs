import {chromium} from "playwright";

export function launch(adapter = "software", interactiveRenderer) {
  if (!["software","hardware"].includes(adapter)) throw new Error("Unknown GPU adapter");
  const args = adapter === "hardware" ? ["--enable-gpu"] : interactiveRenderer==="webgl" ? [
    "--use-angle=swiftshader-webgl","--enable-unsafe-swiftshader"
  ] : [
    "--enable-unsafe-webgpu","--use-angle=swiftshader","--enable-features=Vulkan","--use-vulkan=swiftshader"
  ];
  // Keep first-use page raster and 2D canvas work off the software glass
  // queue. Leave hardware and recorded virtual-clock runs unchanged.
  if (interactiveRenderer && adapter==="software")
    args.push("--disable-gpu-rasterization","--disable-accelerated-2d-canvas");
  return chromium.launch({headless:true,args});
}

// A second adapter request might pick a different GPU. Record the application's
// request, then follow its device to the currently configured glass canvas.
export async function installAdapterProbe(page, adapter = "software") {
  if (adapter !== "hardware") return;
  await page.addInitScript(() => {
    const gpu = navigator.gpu;
    if (!gpu) return;
    const devices = new WeakMap();
    const request = gpu.requestAdapter.bind(gpu);
    gpu.requestAdapter = async (...args) => {
      const selected = await request(...args);
      if (!selected) return selected;
      const requestDevice = selected.requestDevice.bind(selected);
      selected.requestDevice = async (...options) => {
        const device = await requestDevice(...options);
        devices.set(device,selected.info);
        return device;
      };
      return selected;
    };
    Object.defineProperty(window,"__glassloomAdapter", {value() {
      const surfaces = document.querySelectorAll("canvas#lens, canvas#glass, #coast > canvas + canvas");
      if (surfaces.length !== 1) return;
      const device = surfaces[0].getContext("webgpu")?.getConfiguration?.()?.device;
      const info = devices.get(device);
      if (!info) return;
      const {vendor,architecture,isFallbackAdapter} = info;
      return {vendor,architecture,isFallbackAdapter};
    }});
  });
}

export async function verifyAdapter(page, adapter = "software") {
  if (adapter !== "hardware") return;
  const info = await page.evaluate(() => window.__glassloomAdapter?.());
  if (info?.isFallbackAdapter !== false || !info.vendor || !info.architecture ||
      /swiftshader|llvmpipe|lavapipe|warp|software/i.test(info.vendor+" "+info.architecture))
    throw new Error("hardware-adapter-unconfirmed");
  return info;
}
