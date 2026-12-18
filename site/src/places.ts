// The sidebar and the live backdrop use the same scene at different resolutions.
export const places = [
  {name: "Lake", preview: "Still water", colors: ["#619fde", "#ffe6c6", "#658abc", "#16466e", "#2a89b2"]},
  {name: "Lagoon", preview: "Sheltered coast", colors: ["#70c4ce", "#fff1bc", "#72adac", "#19555e", "#10b5a9"]},
  {name: "Larch", preview: "Deciduous conifer", colors: ["#b4868d", "#ffdeae", "#c37851", "#7f362d", "#a45f45"]},
  {name: "Pine", preview: "Evergreen conifer", colors: ["#557b93", "#e2ecdc", "#548485", "#194348", "#376866"]},
];

export function landscape(canvas: HTMLCanvasElement, index: number, dark: boolean) {
  const ctx = canvas.getContext("2d")!;
  const {width, height} = canvas;
  ctx.save();
  const scale = Math.max(width / 900, height / 520);
  ctx.translate((width - 900 * scale) / 2, (height - 520 * scale) / 2);
  ctx.scale(scale, scale);
  const [sky, horizon, far, near, water] = places[index < 0 ? 0 : index].colors;
  let seed = 215 + index;
  function random() {
    seed = (Math.imul(seed, 1664525) + 1013904223) >>> 0;
    return seed / 4294967296;
  }
  const gradient = (y: number, end: number, from: string, to: string) => {
    const paint = ctx.createLinearGradient(0, y, 0, end);
    paint.addColorStop(0, from);
    paint.addColorStop(1, to);
    ctx.fillStyle = paint;
    ctx.fillRect(0, y, 900, end - y);
  };
  gradient(0, 300, dark ? "#111d40" : sky, dark ? far : horizon);
  const sun = [535, 346, 470, 398][index] ?? 448;
  ctx.fillStyle = dark ? "#e9f4ff" : "#fff9da";
  ctx.beginPath();
  ctx.arc(sun, 142, 43, 0, Math.PI * 2);
  ctx.fill();
  if (dark) {
    for (let i = 0; i < 110; i++) ctx.fillRect(random()*900, random()*178, 1.6, 1.6);
  }

  // Build successive ridgelines from the same seeded profile in each thumbnail.
  function ridge(base: number, amplitude: number, color: string, trees: number) {
    ctx.fillStyle = color;
    const points: [number, number][] = [];
    let noise = 0;
    for (let x = 0; x <= 904; x += 4) {
      noise = noise * 0.91 + 6 * (random() - 0.5);
      const phase = x / 120 + index * 1.9 + base / 48;
      const y = base + amplitude * (Math.sin(phase) + Math.cos(phase * 2.6) * .32) + noise;
      points.push([x, y]);
    }
    ctx.beginPath();
    ctx.moveTo(0, 520);
    for (const [x,y] of points) ctx.lineTo(x, y);
    ctx.lineTo(904, 520);
    ctx.fill();
    if (!trees) return;
    for (const [x,y] of points) {
      const h = trees * (0.2 + random() ** 3);
      ctx.beginPath();
      ctx.moveTo(x, y - h);
      for (const side of [1,-1]) {
        for (let i = 1; i <= 6; i++) {
          ctx.lineTo(x + side * h * i * .031, y - h + i * h / 6);
          ctx.lineTo(x + side * h * i * .017, y - h + i * h / 6);
        }
        ctx.lineTo(x, y + 4);
        ctx.lineTo(x, y - h);
      }
      ctx.fill();
    }
  }
  ridge(179, index === 1 ? 22 : 58, far, 0);
  ridge(232, 40, near, index === 1 ? 0 : 18);
  if (index < 2) {
    gradient(277, 520, horizon, water);
    ctx.fillStyle = water + "94";
    ctx.fillRect(0, 277, 900, 243);
    for (let i = 0; i < 380; i++) {
      const x = random() * 900, y = random() * 225;
      ctx.fillStyle = Math.abs(sun - x) < 20 + y / 3 ? "#fff8db9e" : "#efffff36";
      ctx.fillRect(x, 280 + y, (random() + 0.1) * (8 + y / 4), 0.6 + y / 110);
    }
  } else {
    ridge(332, 48, index === 2 ? "#dd9039" : "#297069", 100);
  }
  ridge(469, 65, index === 2 ? "#582f37" : "#102f45", index < 2 ? 0 : 168);
  if (dark || index < 0) {
    ctx.fillStyle = index < 0 ? "#273144bb" : "#0513314d";
    ctx.fillRect(0, 0, 900, 520);
  }
  gradient(302, 520, "#06132c00", "#06132ce6");
  ctx.restore();
}
