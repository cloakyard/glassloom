// Only named, synthetic scenes are eligible for input and capture.
function rangeScene(path, name) {
  return {path, name, source:"ports/web/example/index.html#volume",
    implementation:"ports/web/slider.mjs", scenarios:["step-right","drag-return","touch-cancel"]};
}

export const scenes = {
  "audio/volume":rangeScene("/index.html", "Volume"),
  "material/strength":rangeScene("/index.html?glass", "Glass strength"),
};

// Keep the recorder on a handle owned by one replay. No fixture globals or
// persistent listeners should affect the next edit in a warm page.
function record(field) {
  const controller = new AbortController();
  const events = {input:0,change:0,pointerdown:0,pointerup:0,pointercancel:0};
  for (const type of Object.keys(events)) {
    field.addEventListener(type, () => events[type]++, {signal:controller.signal});
  }
  return {events,controller};
}

function read(field) {
  const outputs = field.labels?.[0]?.querySelectorAll('output[for="volume"]');
  const output = outputs?.length === 1 ? outputs[0] : null;
  const visible = el => el?.checkVisibility({opacityProperty:true,visibilityProperty:true}) ?? false;
  // Unexpected text is a failed check. Do not export arbitrary page content.
  const percent = text => /^(?:100|[0-9]{1,2})%(?: (?:Clear|Regular|Frosted))?$/.test(text) ? text : null;
  const {x,y,width,height} = field.getBoundingClientRect();
  const cx = x+width/2, cy = y+height/2;
  const hit = (x,y) => document.elementFromPoint(x,y) === field;
  const edges = {center:hit(cx,cy),left:hit(x+1,cy),right:hit(x+width-1,cy),
    top:hit(cx,y+1),bottom:hit(cx,y+height-1)};
  return {
    bounds:{x,y,width,height}, edges, visible:visible(field), outputVisible:visible(output),
    enabled:!field.matches(":disabled") && !field.closest('[aria-disabled="true"], [inert]'),
    focused:document.activeElement === field, value:field.valueAsNumber,
    readout:percent(output?.value), ariaText:percent(field.getAttribute("aria-valuetext")),
    ariaValueMatches:!field.hasAttribute("aria-valuenow") || field.getAttribute("aria-valuenow") === field.value,
  };
}

const nextFrames = page => page.evaluate(() => new Promise(resolve =>
  requestAnimationFrame(() => requestAnimationFrame(resolve))));

async function drag(page, move, sample) {
  await page.mouse.move(...move(0));
  await page.mouse.down();
  try {
    await nextFrames(page);
    await sample("hold",50);
    await page.mouse.move(...move(1.06), {steps:4});
    await nextFrames(page);
    await sample("beyond",100);
    await page.mouse.move(...move(0), {steps:4});
    await nextFrames(page);
    await sample("return",50);
  } finally {
    await page.mouse.up();
  }
}

async function cancelTouch(page, move, sample, trace) {
  const session = await page.context().newCDPSession(page);
  const touch = (type, fraction) => {
    const [x,y] = move(fraction);
    return session.send("Input.dispatchTouchEvent", {type,touchPoints:[{x,y}]});
  };
  try {
    await touch("touchStart",0);
    await touch("touchMove",.5);
    await touch("touchMove",1.06);
    await nextFrames(page);
    await sample("preview",100);
    await session.send("Input.dispatchTouchEvent", {type:"touchCancel",touchPoints:[]});
    // CDP may acknowledge a cancel before the page actually receives it.
    const receipt = await page.waitForFunction(t => t.events.pointercancel > 0, trace, {timeout:1500})
      .catch(error => { if (error.name !== "TimeoutError") throw error; });
    await receipt?.dispose();
  } finally {
    await session.detach();
  }
}

export async function replay(page, scene, scenario, onCheckpoint) {
  if (!scene.scenarios.includes(scenario)) throw new Error("Unsupported scene action");
  const checks = [], observations = {checkpoints:[]};
  const result = {checks,observations};
  const check = (name,actual,expected,pass = actual === expected) =>
    checks.push({name,actual,expected,pass});
  const field = page.locator('[id="volume"]');
  const slider = page.getByRole("slider", {name:scene.name, exact:true});
  check("target.id",await field.count(),1);
  check("target.role",await slider.count(),1);
  check("target.match",await field.and(slider).and(page.locator("input[type=range]")).count(),1);
  if (checks.some(c => !c.pass)) return result;

  const vertical = scene.path.endsWith("?glass");
  const trace = await field.evaluateHandle(record);
  const canAct = state => state.enabled && state.visible && state.edges.center && state.value === 50;
  const layout = (state,prefix) => {
    const {width,height} = state.bounds;
    check(prefix+"layout.height",height,">=44",height>=44);
    check(prefix+"layout.width",width,">=44",width>=44);
    check(prefix+"layout.vertical",height>width,vertical);
    check(prefix+"layout.visible",state.visible,true);
    check(prefix+"readout.visible",state.outputVisible,true);
    check(prefix+"hit.edges",Object.values(state.edges).every(Boolean),true);
    check(prefix+"enabled",state.enabled,true);
  };
  const sample = async (phase,expected) => {
    const snapshot = () => field.evaluate(read);
    const state = await snapshot();
    const {value,focused,readout,ariaText} = state;
    const stop = vertical && ({0:"Clear",50:"Regular",100:"Frosted"})[value];
    const label = value+"%"+(stop ? " "+stop : "");
    observations.checkpoints.push({phase,value,focused,readout,ariaText});
    check(phase+".value",value,expected);
    check(phase+".readout",readout,value+"%");
    check(phase+".ariaText",ariaText,label);
    check(phase+".ariaValueMatches",state.ariaValueMatches,true);
    if (phase !== "initial") check(phase+".focused",focused,true);
    if (phase === "initial") layout(state,canAct(state) ? "initial." : "");
    if (phase === "final") layout(state,"");
    await onCheckpoint?.(phase,state,snapshot);
    return state;
  };
  try {
    const start = await sample("initial",50);
    Object.assign(observations,start);
    if (!canAct(start)) return result;
    const {x,y,width,height} = start.bounds;
    const move = f => [x+width/2*(vertical ? 1 : 1+f), y+height/2*(vertical ? 1-f : 1)];
    if (scenario === "step-right") await field.press("ArrowRight");
    if (scenario === "drag-return") await drag(page,move,sample);
    if (scenario === "touch-cancel") await cancelTouch(page,move,sample,trace);
    await nextFrames(page);
    const final = await sample("final",scenario === "step-right" ? 51 : 50);
    Object.assign(observations,final);
    const events = observations.events = await trace.evaluate(t => t.events);
    if (scenario === "step-right") {
      check("events.input",events.input,1);
      check("events.change",events.change,1);
    } else {
      check("events.pointerdown",events.pointerdown,1);
      check("events.pointerup",events.pointerup,scenario === "drag-return" ? 1 : 0);
      check("events.pointercancel",events.pointercancel,scenario === "touch-cancel" ? 1 : 0);
      check("events.change",events.change,0);
    }
    return result;
  } finally {
    await trace.evaluate(t => t.controller.abort());
    await trace.dispose();
  }
}
