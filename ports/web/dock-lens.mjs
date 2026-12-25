import {editorLayer} from "./surface.mjs";
import {GlassProfiles} from "./profiles.mjs";
import {spaciousDock} from "./editor-space.mjs";

// Keep text and the rail sharp. The raised lens samples a wider footprint
// only at the bevel. Respect any custom profile, including its frost.
export function controlProfile(role, custom) {
  if (custom) return custom;
  const profile = new GlassProfiles();
  profile.set("frost.active.clear",0);
  profile.set("rim.width.scale",role==="picker" ? .78 : .89);
  if (role==="switch") {
    profile.set("brightness",17,"light");
    profile.set("brightness",-4,"dark");
  } else {
    profile.set("brightness",role==="picker" ? -20 : -4,"dark");
    if (role==="picker") profile.set("brightness",12,"light");
  }
  return profile;
}

// Small keyed textures let the lens see the same artwork that the user
// sees. Never capture a page, upload a whole player per move or read pixels.
export function artwork(doc = document) {
  const foreground = doc.createElement("canvas");
  const ctx = foreground.getContext("2d");
  let previous, revision = 0, valid = false;
  return ({width,height},scale,key,paint) => {
    const w = Math.max(1,Math.round(width*scale)), h = Math.max(1,Math.round(height*scale));
    if (!valid || previous!==key || foreground.width!==w || foreground.height!==h) {
      valid = false;
      if (foreground.width!==w) foreground.width = w;
      if (foreground.height!==h) foreground.height = h;
      ctx.save();
      ctx.setTransform(w/width,0,0,h/height,0,0);
      ctx.clearRect(0,0,width,height);
      try {
        paint(ctx,width,height);
        ctx.restore();
      } catch (error) {
        // A custom icon may throw inside a nested save or clip. Reset
        // the stack and discard partial pixels before a same-key retry.
        foreground.width = w;
        throw error;
      }
      previous = key;
      valid = true;
      revision++;
    }
    return {foreground,foregroundKey:revision};
  };
}

export function capsule(ctx,w,h) {
  ctx.beginPath();
  ctx.roundRect(0,0,w,h,h/2);
}

// Keep the semantic tabs in place. The renderer owns their ink only while
// this pair is live. Draw both variants once per layout, never a DOM image.
export function tabDockLayers(dock, options = {}) {
  const {enabled = () => true, finish = () => ({}), paintIcon,
    zoom = 1.17, dispersion = .2, overhangX = .155, overhangY = .25, settleWidth = .16, spread = .05,
    elasticity = .10} = options;
  const marker = dock.indicator;
  if (!marker?.parentElement) throw new TypeError("Expected a mounted adaptive tab dock");
  if (![zoom,dispersion,overhangX,overhangY,settleWidth,spread,elasticity].every(Number.isFinite) ||
      dispersion<0 || dispersion>1 || elasticity<0 || elasticity>.25 ||
      zoom<1 || overhangX<0 || overhangY<0 || settleWidth<=0 || spread<0 || spread>1)
    throw new RangeError("Invalid tab lens geometry");
  const bar = marker.parentElement, face = marker.firstElementChild;
  const doc = bar.ownerDocument, win = doc.defaultView;
  const reduced = win.matchMedia("(prefers-reduced-motion: reduce)");
  const coarse = win.matchMedia("(any-pointer: coarse)");
  const ink = artwork(doc), plain = artwork(doc), tinted = artwork(doc);
  const reading = new GlassProfiles();
  reading.set("frost.active.clear",0);
  // The Mac pointer already gets the six-point expansion from the
  // press spring. A finger needs additional clearance around the grip.
  // Honor explicit dimensions on both input paths, including hybrids.
  const direct = {zoom,overhangX,overhangY,spread};
  const tablet = {...direct,overhangY:options.overhangY ?? .10,spread:options.spread ?? .066};
  const autoWidth = options.overhangX === undefined;
  const autoElasticity = options.elasticity === undefined;
  const pointer = {zoom:options.zoom ?? 1.14,overhangX:options.overhangX ?? 0,
    overhangY:options.overhangY ?? 0,spread:options.spread ?? 0};
  let lift = 0, moving = false, outset = 0, geometry = direct, focus = 1;
  let flight, previousCenter, launchCenter, launchLift = 0, caught = 0;
  function land() {
    flight = previousCenter = undefined;
    lift = caught = 0;
  }
  function reset() {
    land();
    bar.removeAttribute("data-gl-tab-ink");
    face.style.scale = "";
    face.style.translate = "";
    outset = 0;
    moving = false;
  }
  const layer = editorLayer(bar,(box,scale,dark)=>{
    const material = finish(box,scale,dark);
    moving = false;
    outset = 0;
    if (!enabled() || marker.hidden) {
      reset();
      return material;
    }
    const active = bar.querySelector("[data-gl-highlight]") ?? bar.querySelector('[aria-selected="true"]');
    if (!active) { reset(); return material; }
    const tabs = [...bar.querySelectorAll('[data-gl-section]:not([hidden]) > [role="tab"]:not([hidden])')];
    const font = win.getComputedStyle(active), style = win.getComputedStyle(bar);
    const color = style.color, accent = font.color;
    const mouse = face.hasAttribute("data-gl-mouse");
    const touch = !mouse && (coarse.matches || face.hasAttribute("data-gl-direct"));
    const wash = style.getPropertyValue("--gl-tab-wash").trim();
    // In SwiftUI's touch bar the resting selection is lighter than
    // its dark plate and darker than its light plate. As it lifts,
    // the plate itself brightens, including underneath unselected tabs.
    const fill = style.getPropertyValue("--gl-tab-selection").trim() ||
      (touch ? (dark ? "#ffffff24" : "#00000016") : (dark ? "#00000070" : "#ffffffa8"));
    const key = JSON.stringify([color,wash,fill,accent,dark,font.fontSize,font.fontFamily,font.fontWeight,
      style.direction,bar.dataset.glSpace,tabs.map(t=>[t.id,t.textContent,t.offsetLeft,t.offsetWidth,t.offsetTop,t.offsetHeight])]);
    const pressed = bar.hasAttribute("data-gl-pressed");
    const animation = !reduced.matches && !pressed && marker.getAnimations()[0];
    const lifted = !reduced.matches && (!!face.style.transform || animation || (pressed && lift>0));
    function plate(ctx,w,h) {
      capsule(ctx,w,h);
      if (wash || !touch) ctx.fillStyle = wash || (dark ? "#20242cc7" : "#f7f8fabd");
      else {
        const light = Math.round(lift*(dark ? 18 : 8));
        ctx.fillStyle = dark ? "rgba("+(22+light)+","+(31+light)+","+(40+light)+",.68)" :
          "rgba("+(231+light)+","+(241+light)+",251,.68)";
      }
      ctx.fill();
    }
    function selection(ctx,x,y,w,h,opacity) {
      ctx.save();
      ctx.translate(x,y);
      capsule(ctx,w,h);
      ctx.fillStyle = fill;
      ctx.globalAlpha = opacity;
      ctx.fill();
      ctx.restore();
    }
    // Both color variants need exactly the same label baseline and icon
    // position. Measure once, lazily, only when an ink texture needs paint.
    let layout, target;
    function measure() {
      const range = doc.createRange();
      return tabs.map(tab=>{
        const b = tab===active && target ? target : tab.getBoundingClientRect();
        range.selectNodeContents(tab.querySelector("span") ?? tab);
        const label = range.getBoundingClientRect();
        const graphic = paintIcon && tab.querySelector("svg")?.getBoundingClientRect();
        return {tab,b,label,graphic};
      });
    }
    function paint(ctx,w,h,all) {
      if (!lifted) plate(ctx,w,h);
      ctx.font = font.fontWeight+" "+font.fontSize+" "+font.fontFamily;
      ctx.textAlign = "center";
      ctx.textBaseline = "middle";
      ctx.direction = style.direction;
      layout ??= measure();
      for (const {tab,b,label,graphic} of layout) {
        if (!b.width || !b.height) continue;
        const selected = all ?? (tab===active);
        ctx.save();
        ctx.translate(b.x-box.x,b.y-box.y);
        if (selected && !lifted) selection(ctx,0,0,b.width,b.height,1);
        ctx.fillStyle = ctx.strokeStyle = selected ? accent : color;
        ctx.fillText(tab.textContent.trim(),label.x-b.x+label.width/2,label.y-b.y+label.height/2,b.width);
        if (paintIcon && graphic?.width) {
          ctx.translate(graphic.x-b.x,graphic.y-b.y);
          ctx.scale(graphic.width/24,graphic.height/24);
          ctx.lineCap = ctx.lineJoin = "round";
          paintIcon(ctx,tab,selected);
        }
        ctx.restore();
      }
    }
    if (!lifted) {
      land();
      if (face.style.scale) face.style.scale = "";
      if (face.style.translate) face.style.translate = "";
      return {...material,...ink(box,scale,key+active.id,paint)};
    }
    target = active.getBoundingClientRect();
    const grip = marker.getBoundingClientRect();
    const center = grip.x+grip.width/2;
    // Distance to the destination alone would give a tap full pressure
    // on frame one. Measure both ends of this particular glide, including
    // reversals, and catch a travelling lens at its displayed pressure.
    if (flight !== animation) {
      caught = pressed && flight ? lift : 0;
      flight = animation;
      launchCenter = previousCenter ?? center;
      launchLift = lift;
    }
    previousCenter = center;
    lift = Math.max(dock.lift,caught);
    if (animation) {
      const ramp = x => {
        const t = Math.min(1,Math.abs(center-x)/(Math.max(1,target.width)*settleWidth));
        return t*t*(3-2*t);
      };
      const rise = launchLift+(1-launchLift)*ramp(launchCenter);
      lift = Math.max(lift,Math.min(rise,ramp(target.x+target.width/2)));
    }
    geometry = mouse ? pointer : touch && spaciousDock(bar) ? tablet : direct;
    const margin = Math.min(box.width*geometry.spread/2,box.height*.2,
      Math.max(0,Math.min(box.left,win.innerWidth-box.right)-1));
    // Reserve the fully spread width for the entire gesture. The texture
    // stays the same size as pressure changes, and at full lift each ink
    // pixel maps to one texel even on labels outside the lens.
    const padding = Math.floor(margin*scale)/scale;
    outset = lift*padding;
    const plateBox = padding ? {width:box.width+2*padding,height:box.height} : box;
    // The tablet's end pull shifts the capsule without squeezing it.
    // An explicit elasticity still controls both directions on all sizes.
    const shape = dock.deformation ?? 0;
    const strain = geometry===pointer || (geometry===tablet && shape<0 && autoElasticity)
      ? 0 : elasticity*shape;
    // A short label still needs a finger-sized shoulder. The SwiftUI
    // three-tab bar lifts an 89 × 52 slot to about 116 × 73 points.
    let extra = geometry.overhangX;
    if (autoWidth && geometry===direct) extra = Math.max(overhangX,Math.min(.24,.38*grip.height/grip.width));
    if (autoWidth && geometry===tablet) extra = Math.min(.24,16/(grip.width+6));
    const sx = (1+extra*lift)*(1+strain);
    const sy = (1+geometry.overhangY*lift)*(1-strain*(strain>0 ? 1.6 : 1.2));
    face.style.scale = sx+" "+sy;
    // Follow the spread ink, leaving the hit targets and grip untouched.
    face.style.translate = geometry===tablet && outset ? (2*(center-box.x)/box.width-1)*outset+"px" : "";
    const lens = face.getBoundingClientRect();
    // Paint both sets of symbols once at full spread. Their centres
    // move with the glass, while the DOM stays in its original bounds.
    function variant(cache,selected) {
      return cache(plateBox,scale,key,(ctx,w,h)=>{
        ctx.scale(w/box.width,1);
        paint(ctx,w,h,selected);
      });
    }
    const base = variant(plain,false);
    const accentInk = variant(tinted,true);
    // Keep the neutral plate under the lettering throughout the handoff.
    const rect = [lens.x-box.x,lens.y-box.y,lens.width,lens.height];
    const opacity = 1-lift*lift*(3-2*lift);
    const resting = [grip.x-box.x,grip.y-box.y,grip.width,grip.height];
    // SwiftUI's Mac dock accents a whole destination. Use the moving
    // center (not the cursor) so an off-center grab keeps its offset.
    let region = rect;
    focus = 1;
    if (geometry===pointer) {
      focus = 0;
      region = null;
      for (let i=0;i<tabs.length;i++) {
        const tab = tabs[i];
        const b = layout?.[i].b ?? (tab===active ? target : tab.getBoundingClientRect());
        if (center<b.left || center>=b.right) continue;
        const d = Math.min(1,Math.abs(2*(center-b.left)/b.width-1));
        focus = 1-d*d*(3-2*d);
        region = [b.x-box.x,b.y-box.y,b.width,b.height];
        break;
      }
    }
    const frame = [geometry===pointer,lift,...rect,...resting,outset].join("/");
    moving = lift>0;
    return {...material,...ink(plateBox,scale,key+frame,(ctx,w,h)=>{
      plate(ctx,w,h);
      const width = box.width+2*outset;
      ctx.scale(w/width,1);
      ctx.translate(outset,0);
      if (opacity>0) selection(ctx,...resting,opacity);
      // Complementary clips let an outline become a filled symbol only
      // beneath the optical boundary. Keep the wash on a single layer.
      ctx.save();
      ctx.beginPath();
      ctx.rect(-outset,0,width,h);
      if (region) ctx.roundRect(...region,geometry===pointer ? 0 : region[3]/2);
      ctx.clip("evenodd");
      ctx.drawImage(base.foreground,-outset,0,width,h);
      ctx.restore();
      if (!region) return;
      ctx.beginPath();
      ctx.roundRect(...region,geometry===pointer ? 0 : region[3]/2);
      ctx.clip();
      ctx.drawImage(accentInk.foreground,-outset,0,width,h);
    })};
  });
  const lens = editorLayer(marker,(_box,_scale,dark)=>{
    // Keep the lettering on a single ray at full size. Cross-fade only
    // the last part of the landing, when the two sizes nearly coincide.
    const t = Math.min(1,2*lift);
    // At the crossover the label is full size and the rim passes over
    // it without pulling a second copy of the letters into the glass.
    // The dark Mac face adds about 10 levels on the measured dock.
    // Offset the stronger dark transfer of the shared switch shader.
    if (geometry===pointer) return {role:"switch",strength:0,profiles:reading,
      lensOpacity:t*t*(3-2*t),bend:-.12,brightness:dark ? -12/255 : 0,dispersion:dispersion*lift*focus,
      rim:.14*lift,highlight:.22*lift,halo:.1*lift,
      lift:.12*lift,magnification:1+(geometry.zoom-1)*lift*focus};
    return {role:"switch",strength:0,profiles:reading,lensOpacity:t*t*(3-2*t),
      brightness:(dark ? -11 : 32)/255, rim:.48*lift,highlight:(dark ? .42 : .84)*lift,
      lift:.14*lift,magnification:1+(geometry.zoom-1)*lift,dispersion:dispersion*lift};
  });
  return [{...layer,
    paintBounds(box) {
      return outset ? {x:box.x-outset,y:box.y,width:box.width+2*outset,height:box.height} : box;
    },
    present(state) {
      layer.present(state);
      if (!state.live || !enabled() || marker.hidden) reset();
      else bar.toggleAttribute("data-gl-tab-ink",true);
    },
    destroy() { reset(); layer.destroy(); },
  },{...lens,enabled:()=>moving,
    present({live}) { lens.present({live:live && enabled()}); },
  }];
}
