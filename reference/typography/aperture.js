document.getElementById("adjust").click();

function measure() {
  const panel = document.getElementById("panel");
  const box = panel.getBoundingClientRect();
  const overflow = [], short = [];
  if (!panel.open || box.width < 1 || box.left < -1 || box.right > innerWidth + 1 ||
      box.top < -1 || box.bottom > innerHeight + 1) overflow.push("settings");
  // The close target extends 8px into the panel padding. Its row's
  // scrollWidth includes that inset. Test the actual target and text.
  for (const el of [panel,...panel.querySelectorAll("h2,output,p,label,#engine,#close")]) {
    const rect = el.getBoundingClientRect();
    if (rect.left < box.left - 1 || rect.right > box.right + 1 ||
        (el.clientWidth && el.scrollWidth > el.clientWidth + 1)) overflow.push(el.id || el.tagName);
  }
  for (const el of panel.querySelectorAll("label.row,#close")) {
    const rect = el.getBoundingClientRect();
    if (rect.height < 44 || rect.width < 44) short.push(el.id || el.tagName);
  }
  if (panel.scrollHeight > panel.clientHeight + 1) {
    panel.scrollTop = panel.scrollHeight;
    if (!["auto","scroll"].includes(getComputedStyle(panel).overflowY) ||
        panel.querySelector("#engine").getBoundingClientRect().bottom > box.bottom + 1)
      overflow.push("unreachable footer");
  }
  const size = selector => parseFloat(getComputedStyle(panel.querySelector(selector)).fontSize);
  const sizes = {body:size("label"), heading:size("h2"), value:size("output"), hint:size("p"), engine:size("#engine")};
  return {width:innerWidth, panelWidth:box.width, panelHeight:box.height, contentHeight:panel.scrollHeight,
    sizes, overflow, short, mismatch:[]};
}
