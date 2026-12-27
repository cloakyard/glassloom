// Browser-routed touch is required for scroll arbitration and implicit
// capture. Never dispatch a synthetic pointercancel to simulate a real pan.
export async function withTouch(page,run) {
  const session = await page.context().newCDPSession(page);
  let down = false;
  const send = async (type,x,y) => {
    const touchPoints = x === undefined ? [] : [{x,y}];
    await session.send("Input.dispatchTouchEvent",{type,touchPoints});
    down = touchPoints.length>0;
  };
  try {
    await run({start:(x,y)=>send("touchStart",x,y),move:(x,y)=>send("touchMove",x,y),
      lift:()=>send("touchEnd"),cancel:()=>send("touchCancel")});
  } finally {
    if (down) await send("touchCancel").catch(()=>{});
    await session.detach().catch(()=>{});
  }
}

// Wait for an unchanged observation through several *browser* frames. A
// missing expected state still reaches grading, with its actual values.
export async function quiet(page,read,settled=()=>true) {
  let previous, repeats = 0;
  const end = performance.now()+2200;
  do {
    await page.evaluate(() => new Promise(resolve => requestAnimationFrame(()=>resolve())));
    const value = await read();
    const key = JSON.stringify(value);
    repeats = previous===key ? repeats+1 : 0;
    if (repeats>=3 && settled(value)) return value;
    previous = key;
  } while (performance.now()<end);
  return read();
}
