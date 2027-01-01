import {editorLayer,fallbackMotion,resizeSource,styledEditorLayer,usesArtwork} from "./surface.mjs";
import {tabTitle} from "./badge.mjs";
import {canShowFocus} from "./contact.mjs";
import {alternateInkWidth} from "./glass.mjs";
import {GlassProfiles} from "./profiles.mjs";
import {availableTab,dockScale,spaciousDock,tabAccessory,tabGlideLift,tabTransit} from "./editor-space.mjs";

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

// Keep Regular's tonal response on bright photos. A shorter blur radius
// carries detail through the narrow top bar without an extra backdrop pass.
function touchPlate() {
  const profile = new GlassProfiles();
  profile.set("frost.active.regular",1.35);
  profile.set("brightness",-62,"dark");
  profile.set("saturation",1.85,"dark");
  profile.set("saturation",1.10,"light");
  profile.set("halo.scale",.7);
  return profile;
}

// Match the DOM treatments when the optical foreground takes over.
export const disabledRadio = button => button.matches(':disabled,[aria-disabled="true" i]');

// Snapshot the computed values. CSSStyleDeclaration itself stays live and
// cannot key the texture when a host changes its type treatment.
export function labelFont(style) {
  const {fontStyle,fontWeight,fontSize,fontFamily,letterSpacing,wordSpacing} = style;
  return [fontStyle+" "+fontWeight+" "+fontSize+" "+fontFamily,
    letterSpacing==="normal" ? "0px" : letterSpacing,
    wordSpacing==="normal" ? "0px" : wordSpacing];
}

export function applyLabelFont(ctx,[font,tracking,spacing]) {
  ctx.font = font;
  ctx.letterSpacing = tracking;
  ctx.wordSpacing = spacing;
}

// Keep the semantic tabs in place. The renderer owns their ink only while
// this pair is live. Draw both variants once per layout, never a DOM image.
export function tabDockLayers(dock, options = {}, searchSlot) {
  const {enabled = () => true, finish = () => ({}), paintIcon,
    zoom = 1.17, dispersion = .2, overhangX = .155, overhangY = .25, settleWidth = .16, spread = .05,
    elasticity = .10, switchCompression = .035, plateTravel = 3, edgeDepth = 10, releaseHighlight = .2} = options;
  const marker = dock.indicator ?? dock.marker;
  if (!marker?.parentElement) throw new TypeError("Expected a mounted adaptive tab dock");
  if (!Number.isFinite(releaseHighlight) || releaseHighlight<0 || releaseHighlight>1)
    throw new RangeError("Expected a tab release highlight between zero and one");
  if (!Number.isFinite(switchCompression) || switchCompression<0 || switchCompression>.1)
    throw new RangeError("Expected tab switch compression from 0 to 0.1");
  if (![zoom,dispersion,overhangX,overhangY,settleWidth,spread,elasticity,plateTravel,edgeDepth].every(Number.isFinite) ||
      dispersion<0 || dispersion>1 || elasticity<0 || elasticity>.25 || plateTravel<0 ||
      zoom<1 || edgeDepth<0 || overhangX<0 || overhangY<0 || settleWidth<=0 || spread<0 || spread>1)
    throw new RangeError("Invalid tab lens geometry");
  const bar = marker.parentElement, face = marker.firstElementChild;
  const picker = bar.dataset.glDock==="picker";
  const selectedItem = picker ? '[aria-checked="true"]' : '[aria-selected="true"]';
  const items = picker ? '[role="radio"]' : '[role="tab"]';
  const doc = bar.ownerDocument, win = doc.defaultView;
  const reduced = win.matchMedia("(prefers-reduced-motion: reduce)");
  const contrast = win.matchMedia("(prefers-contrast: more), (forced-colors: active)");
  const coarse = win.matchMedia("(any-pointer: coarse)");
  const ink = artwork(doc), plain = artwork(doc), tinted = artwork(doc);
  const reading = new GlassProfiles();
  reading.set("frost.active.clear",0);
  // The Mac pointer already gets the six-point expansion from the
  // press spring. A finger needs additional clearance around the grip.
  // Honor explicit dimensions on both input paths, including hybrids.
  const direct = {zoom,overhangX,overhangY,spread,edgeDepth};
  const tablet = {...direct,zoom:options.zoom ?? 1.015,overhangY:options.overhangY ?? .115,
    spread:options.spread ?? .066,edgeDepth:options.edgeDepth ?? 7};
  const {plateInset = 4, selectionOutset = 4} = options;
  if (!Number.isFinite(plateInset) || plateInset<0 || !Number.isFinite(selectionOutset) || selectionOutset<0)
    throw new RangeError("Expected nonnegative tab plate inset and selection outset");
  const autoWidth = options.overhangX === undefined;
  const autoElasticity = options.elasticity === undefined;
  const pointer = {zoom:options.zoom ?? 1.14,overhangX:options.overhangX ?? 0,
    overhangY:options.overhangY ?? 0,spread:options.spread ?? 0};
  let lift = 0, moving = false, outset = 0, inset = 0, shift = 0, geometry = direct, focus = 1;
  let plateHeight, plateWidth, plateCenter, plateProfile, slots, reflection = 1;
  let inkFields, inkKey, layout, domLabels;
  // A late webfont or a narrower caption can change the glyphs or line
  // count inside a fixed-size tab without resizing the plate or the tab.
  let revision = 0, invalidate, captions;
  function reflow() {
    revision++;
    invalidate?.();
  }
  let lastScale, lastTranslate, cssScale, cssTranslate;
  let flight, previousCenter, launchCenter, launchLift = 0, caught = 0;
  function land() {
    flight = previousCenter = undefined;
    lift = caught = 0;
  }
  function clearMotion() {
    land();
    face.style.scale = "";
    face.style.translate = "";
    inset = outset = shift = 0;
    moving = false;
  }
  function reset() {
    clearMotion();
    bar.removeAttribute("data-gl-tab-ink");
  }
  // The surface can be asleep while the dock clears its springs. Drop
  // the optical stretch and cached motion before another grip or paint.
  reduced.addEventListener("change",clearMotion);
  function dimensions(box,style,top) {
    const {sx:px,sy:py} = dockScale(box,style);
    // The native 36 pt tab sits inside a 44 pt plate. Keep the Web hit
    // targets at least 44 px tall and trim just the optical bounds.
    const trim = top ? Math.min(plateInset*py,Math.max(0,(box.height-44*py)/2)) : 0;
    // A compact plate can already be 44 px high. Its semantic targets
    // reach the edge, while the glass face keeps a concentric gutter.
    const faceInset = Math.max(0,Number(style.getPropertyValue("--gl-tab-face-inset")) || 0);
    const gutter = height => Math.min(faceInset*py,height/4);
    return {px,py,trim,gutter,faceInset};
  }
  function approach(center,animation,pressed,contact,target) {
    // Distance to the destination alone would give a tap full pressure
    // on frame one. Measure both ends of this particular glide, including
    // reversals, and catch a travelling lens at its displayed pressure.
    if (flight !== animation) {
      caught = pressed && flight && !contact ? lift : 0;
      flight = animation;
      launchCenter = previousCenter ?? center;
      launchLift = lift;
    }
    previousCenter = center;
    lift = Math.max(dock.lift,caught);
    // A released drag already has a pressure trajectory. Reapplying the
    // distance ramp holds the lens up over wide labels and can lift it
    // again after a missed frame. Taps and keyboard glides still use it.
    const returning = contact && !pressed && (!animation || animation.id==="gl-tab-drag-return");
    if (animation && target && !returning) {
      const ramp = x => {
        const t = Math.min(1,Math.abs(center-x)/(Math.max(1,target.width)*settleWidth));
        return t*t*(3-2*t);
      };
      const rise = launchLift+(1-launchLift)*ramp(launchCenter);
      lift = Math.max(lift,Math.min(rise,ramp(target.x+target.width/2)));
      tabGlideLift.set(animation,lift);
    }
    return returning;
  }
  // The same raised outline drives the GPU sample and the CSS face.
  // Neither path changes the marker or the underlying hit regions.
  function project(box,scale,grip,{px,py,trim,gutter},touch,contact,pad) {
    const top = geometry===tablet;
    const clearance = Math.max(0,Math.min(box.left,win.innerWidth-box.right)-1);
    const margin = Math.min(box.width*geometry.spread/2,box.height*.2,clearance);
    // Split a narrow gutter between press and pull. Consuming the
    // whole margin on press used to lock both ends against the screen.
    // Allocate at the resulting full press width. The texture stays
    // fixed throughout the gesture and settled ink maps 1:1 to texels.
    const reach = touch ? Math.min(plateTravel*px,margin,clearance/2) : 0;
    const padding = Math.floor(Math.min(margin,clearance-reach)*scale)/scale;
    const spreadLift = contact ? dock.plateLift ?? dock.lift : lift;
    outset = spreadLift*padding;
    // Anchor the far shoulder as the pulled end yields. Project the ink
    // and lens together, without resizing the texture or the DOM targets.
    const flex = (dock.flex ?? 0)*reach;
    shift = flex*Math.max(-1,Math.min(1,2*(dock.tension ?? 0)))/2;
    outset += flex/2;
    // The plate rises by 1.5 px per side with a 4 px inset. Allocate
    // its largest texture once, including when motion reverses in flight.
    const cut = gutter(grip.height);
    const rise = top ? .375*Math.max(trim,cut) : touch ? Math.min(1.5*py,padding) : 0;
    inset = trim-rise*spreadLift+flex*.25;
    const height = box.height-2*inset;
    plateHeight = height;
    plateWidth = box.width+2*outset;
    plateCenter = box.x+box.width/2+shift;
    const plateBox = {width:box.width+2*padding,height:box.height-2*(trim-rise)};
    // The touch bar's end pull shifts the capsule without squeezing it.
    // An explicit elasticity still controls both directions on all sizes.
    const shape = dock.deformation ?? 0;
    const sweep = dock.strain ?? dock.sweep ?? Math.max(0,shape);
    const strain = geometry===pointer ? 0 : elasticity*(autoElasticity ? sweep : shape);
    // The phone loses a little area even as the stretch changes sign.
    // Its narrower shoulder yields more than the one being drawn out.
    const squeeze = geometry===direct && autoElasticity ? switchCompression*(dock.compression ?? 0) : 0;
    // A short label still needs a finger-sized shoulder. The SwiftUI
    // three-tab bar lifts to about 116 × 74 points across held drags.
    let extra = geometry.overhangX;
    if (autoWidth && geometry===direct) extra = Math.max(overhangX,Math.min(.26,.415*grip.height/grip.width));
    if (autoWidth && geometry===tablet) extra = Math.min(.21,16/(grip.width/px+6));
    let sx = (1+extra*lift+2*pad*(1-lift)/grip.width)*(1+strain-squeeze*(1-.5*sweep));
    // While a switch is moving quickly, reserve more of the expansion
    // for arrival. Ease the resistance to zero with the slot velocity.
    // No changes to explicit overhang, elasticity or vertical pressure.
    const transit = geometry===tablet && contact && tabTransit.get(face);
    let compensation = 0;
    if (transit?.rate) {
      const {rate,offset} = transit;
      const energy = rate*rate;
      const margin = autoWidth ? extra/(1+energy/(1+rate)) : extra;
      // Half the free stretch is available when the grip travels a
      // quarter radius per spring time constant. Filtering the raw
      // pulse here lets a held tab crest instead of flattening out.
      const stretch = autoElasticity && strain>0
        ? Math.max(strain,elasticity*transit.outline)/(1+16*energy) : strain;
      const projected = (1+margin*lift)*(1+stretch);
      // CSS scale multiplies the inner translateX as well. Keep its
      // center on the original path without a second layout read.
      compensation = (sx-projected)*offset*px;
      sx = projected;
    }
    const overY = geometry===direct && options.overhangY===undefined
      ? Math.min(overhangY,14/(grip.height/py+6)) : geometry.overhangY;
    // The free pulse trades width for height. The signed speed at
    // the stop adds compression on arrival and relieves it on return.
    // Scale only the visible pulse so a resting grip cannot jump.
    const pulse = autoElasticity && geometry!==pointer ? elasticity*(dock.releaseStrain ?? 0) : 0;
    const flatten = strain>0 ? (strain-pulse)*1.6+pulse*(1+(dock.edgeRate ?? 0)) : strain*1.2;
    const riseY = Math.max(lift,dock.verticalLift ?? 0);
    // The CSS face is shorter than its grip. Raise it to the same held
    // height and return to its own resting size without a snap on lift.
    const sy = (1+overY*riseY-2*Math.max(trim,cut)*(1-riseY)/grip.height)*
      (1-flatten-squeeze)/(1-2*cut/grip.height);
    // A moving grip can carry an unchanged face for many frames. CSSOM
    // rounds the numbers it returns, so remember both forms. A host edit
    // or a reset must still force the projection back onto the face.
    const size = sx+" "+sy;
    if (size!==lastScale || face.style.scale!==cssScale) {
      face.style.scale = lastScale = size;
      cssScale = face.style.scale;
    }
    // Follow the spread ink, leaving the hit targets and grip untouched.
    const translation = touch && (outset || shift || compensation)
      ? (shift+compensation+((2*(grip.x-box.x)+grip.width)/box.width-1)*outset)/px+"px" : "";
    if (translation!==lastTranslate || face.style.translate!==cssTranslate) {
      face.style.translate = lastTranslate = translation;
      cssTranslate = face.style.translate;
    }
    return {height,plateBox,flex,transit,cut};
  }
  // The phone's resting selection overlaps neighbouring slots. Keep a
  // four-point gutter on the outer tabs, even in a tightly fitted dock.
  function shoulder(box,b,px) {
    return Math.max(0,Math.min(selectionOutset*px,b.left-box.left-4*px,box.right-b.right-4*px));
  }
  function fallback(scale) {
    // Tabs and dock pickers share a grip. Preserve its projection while
    // the renderer is starting or unavailable, without hiding DOM labels.
    if (!face.style.transform || reduced.matches ||
        !face.hasAttribute("data-gl-direct")) return false;
    const box = bar.getBoundingClientRect(), grip = marker.getBoundingClientRect();
    if (!box.width || !box.height || !grip.width || !grip.height) return false;
    bar.removeAttribute("data-gl-tab-ink");
    const pressed = bar.hasAttribute("data-gl-pressed");
    const animation = !pressed && marker.getAnimations()[0];
    const target = animation && animation.id!=="gl-tab-drag-return" && (bar.querySelector("[data-gl-highlight]") ?? bar.querySelector(selectedItem));
    approach(grip.x+grip.width/2,animation,pressed,true,target && target.getBoundingClientRect());
    const top = spaciousDock(bar);
    const metrics = dimensions(box,win.getComputedStyle(bar),top);
    geometry = top ? tablet : direct;
    project(box,scale,grip,metrics,true,true,top ? 0 : shoulder(box,grip,metrics.px));
    return true;
  }
  const layer = styledEditorLayer(bar,(box,scale,dark,style)=>{
    const material = finish(box,scale,dark);
    moving = false;
    inset = outset = shift = 0;
    if (!enabled() || marker.hidden) {
      reset();
      return material;
    }
    const highlight = bar.querySelector("[data-gl-highlight]");
    const active = highlight ?? bar.querySelector(selectedItem);
    if (!active) { reset(); return material; }
    // A responsive layout can reserve a slot with visibility:hidden.
    // Its box still measures at full size, but it has no ink to sample.
    const tabs = [...bar.querySelectorAll('[data-gl-section]:not([hidden]) > '+items+':not([hidden])')].filter(canShowFocus);
    // Pickers bind by index. Their radio buttons don't need DOM IDs.
    const activeIndex = tabs.indexOf(active);
    const activeKey = picker ? activeIndex : active.id;
    const font = win.getComputedStyle(active);
    // The texture covers the transformed viewport rectangle. Keep local
    // font metrics, gaps and spring offsets on the same grid as its icons.
    const color = style.color, accent = font.color;
    const mouse = face.hasAttribute("data-gl-mouse");
    const touch = !mouse && (coarse.matches || face.hasAttribute("data-gl-direct"));
    const wash = style.getPropertyValue("--gl-tab-wash").trim();
    const raisedWash = touch && wash && !reduced.matches
      ? style.getPropertyValue("--gl-tab-pressed-wash").trim() : "";
    const top = touch && spaciousDock(bar);
    const metrics = dimensions(box,style,top);
    const {px,py,trim,gutter,faceInset} = metrics;
    const padFor = b => touch && !top ? shoulder(box,b,px) : 0;
    if (touch && !wash && !options.finish) material.defaultProfiles = plateProfile ??= touchPlate();
    // In SwiftUI's touch bar the resting selection is lighter than
    // its dark plate and darker than its light plate. As it lifts,
    // the plate itself brightens, including underneath unselected tabs.
    const fill = style.getPropertyValue("--gl-tab-selection").trim() ||
      (touch ? (dark ? "#ffffff1e" : "#00000016") : (dark ? "#00000070" : "#ffffffa8"));
    const slot = searchSlot?.();
    // With Reduce Motion the resting plate paints the entire preview.
    // Keep Search selected, but put the wash and ink under the finger.
    const transfer = slot && reduced.matches && highlight ? 0 : slot?.progress ?? 0;
    const {fontStyle,fontWeight,fontSize,fontFamily,letterSpacing,wordSpacing} = font;
    const type = labelFont({fontStyle,fontWeight,fontSize,fontFamily,letterSpacing,wordSpacing});
    const direction = style.direction;
    // Take one viewport measurement per slot for this draw. Integer
    // offsets miss fractional motion within the plate. Keep translations
    // of the entire dock out of the key and paint at full precision.
    const boxes = [], titles = [], muted = [], symbols = [];
    const grid = x=>Math.round(x*64);
    const fields = [revision,color,wash,raisedWash,fill,accent,dark,touch,trim,faceInset,px,py,!!slot,contrast.matches,...type,direction,bar.dataset.glSpace];
    for (const tab of tabs) {
      const b = tab.getBoundingClientRect(), title = tabTitle(tab), disabled = !availableTab(tab);
      boxes.push(b);
      titles.push(title);
      muted.push(disabled);
      const symbol = tab.firstElementChild && tab.querySelector("svg");
      symbols.push(symbol);
      fields.push(disabled,tab.id,title,!!symbol,grid(b.x-box.x),grid(b.y-box.y),grid(b.width),grid(b.height));
    }
    // A moving backdrop can leave every slot unchanged. Serialize only
    // new ink, keeping the same key when a previous layout returns.
    if (!inkFields || fields.length!==inkFields.length || fields.some((v,i)=>v!==inkFields[i])) {
      // A single-line texture would squeeze wrapped text or lose a
      // symbol without a painter. Keep the DOM ink on the live glass
      // until the entire row fits again, including during a drag.
      layout = measure();
      // Increased contrast also needs the original, unrefracted text.
      domLabels = contrast.matches || layout.some(({wrapped,graphic})=>wrapped || (!paintIcon && graphic?.width));
      inkKey = JSON.stringify(fields);
      inkFields = fields;
    }
    const key = inkKey;
    const pressed = bar.hasAttribute("data-gl-pressed");
    const animation = !reduced.matches && !pressed && marker.getAnimations()[0];
    const contact = touch && face.hasAttribute("data-gl-direct");
    // Contact highlights the destination synchronously. The first paint
    // can precede the pressure spring, so follow the composited grip from
    // touch-down instead of painting a resting capsule at that highlight.
    const lifted = !reduced.matches && (!!face.style.transform || animation || (pressed && (contact || lift>0)) ||
      (touch && dock.flex) || (contact && dock.plateLift));
    function plate(ctx,w,h) {
      capsule(ctx,w,h);
      if (wash || !touch) {
        ctx.fillStyle = wash || (dark ? "#20242cc7" : "#f7f8fabd");
        // Reuse the lens pressure through pickup, reversal and release.
        // Mixing before the fill preserves a single translucent surface.
        if (raisedWash && lift>0) ctx.fillStyle = lift>=1 ? raisedWash :
          "color-mix(in srgb,"+wash+","+raisedWash+" "+(lift*100)+"%)";
      } else {
        const light = Math.round(lift*(dark ? 20 : 14));
        ctx.fillStyle = dark ? "rgba("+(27+light)+","+(32+light)+","+(39+light)+",.82)" :
          "rgba("+(233+light)+","+(243+light)+","+(252+light)+",.82)";
      }
      ctx.fill();
    }
    function selection(ctx,x,y,w,h,opacity) {
      ctx.save();
      // The wash belongs to the plate even while the bevel overhangs it.
      if (touch && lifted) ctx.clip();
      ctx.translate(x,y);
      capsule(ctx,w,h);
      ctx.fillStyle = fill;
      ctx.globalAlpha = opacity;
      ctx.fill();
      ctx.restore();
    }
    // Store positions relative to the slot. A scrolling page or a moving
    // highlight can reuse both label baselines without measuring text.
    function measure() {
      const range = doc.createRange();
      return tabs.map((tab,i)=>{
        const b = boxes[i];
        const graphic = symbols[i]?.getBoundingClientRect();
        // An unwrapped label is an anonymous flex item. Measuring the
        // button's contents would include the symbol in its baseline.
        const text = tab.querySelector("span") ?? ((graphic || tab.lastElementChild?.classList.contains("gl-badge")) &&
          [...tab.childNodes].find(node=>node.nodeType===3 && node.textContent.trim()));
        range.selectNodeContents(text || tab);
        const runs = range.getClientRects();
        const label = runs.length===1 ? runs[0] : range.getBoundingClientRect();
        // A bidi label can have several runs on a single line.
        const wrapped = runs.length>1 && runs[runs.length-1].top>runs[0].top+runs[0].height/2;
        return {x:(label.x-b.x+label.width/2)/px,y:(label.y-b.y+label.height/2)/py,
          graphic:graphic && {x:graphic.x-b.x,y:graphic.y-b.y,width:graphic.width,height:graphic.height},
          wrapped,disabled:muted[i],text:titles[i].trim()};
      });
    }
    function paint(ctx,w,h,all) {
      if (!lifted) plate(ctx,w,h);
      applyLabelFont(ctx,type);
      ctx.textAlign = "center";
      ctx.textBaseline = top ? "alphabetic" : "middle";
      // Center the cap height rather than the font's ascender box. Reuse
      // one baseline for all labels, including those with descenders.
      const baseline = top ? ctx.measureText("H").actualBoundingBoxAscent/2 : 0;
      ctx.direction = direction;
      for (let i=0;i<layout.length;i++) {
        const tab = tabs[i], b = boxes[i];
        if (!b.width || !b.height) continue;
        const {x,y:mid,graphic,disabled,text} = layout[i];
        const selected = !disabled && (all ?? (tab===active && transfer<.5));
        ctx.save();
        ctx.translate(b.x-box.x,b.y-box.y-(box.height-h)/2);
        if (tab===active && !lifted) {
          const pad = padFor(b);
          // Keep the tablet hit region at 44 px as the ink narrows to
          // 36 px. Use the measured destination for RTL and split panes.
          const insetY = Math.max(slot ? 4*py : trim,gutter(b.height));
          const end = transfer ? slot.button.getBoundingClientRect() : b;
          selection(ctx,(end.x-b.x)*transfer-pad,insetY,
            b.width+(end.width-b.width)*transfer+2*pad,b.height-2*insetY,1);
        }
        if (disabled) ctx.globalAlpha = .45;
        ctx.fillStyle = ctx.strokeStyle = selected ? accent : color;
        if (px!==1 || py!==1) {
          ctx.save();
          ctx.scale(px,py);
        }
        // Leave a little more room under a stacked symbol. Apply the
        // offset to both ink textures so crossing the rim keeps the
        // baseline steady, even with an app's own font size.
        const stacked = touch && !top && graphic?.height;
        const y = top ? b.height/(2*py)+baseline : mid+
          (stacked ? .12*parseFloat(fontSize) : 0);
        // Give the active title a little more weight without changing
        // advance widths at the handoff or emboldening an already bold face.
        if ((top || stacked) && selected && Number(fontWeight)<=500) {
          ctx.lineWidth = parseFloat(fontSize)*.019;
          ctx.strokeText(text,x,y,b.width/px);
        }
        ctx.fillText(text,x,y,b.width/px);
        if (px!==1 || py!==1) ctx.restore();
        if (paintIcon && graphic?.width) {
          ctx.translate(graphic.x,graphic.y);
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
      inset = trim;
      if (domLabels) return material;
      const rest = trim ? {width:box.width,height:box.height-2*trim} : box;
      return {...material,...ink(rest,scale,key+"rest:"+transfer+":"+activeKey,paint)};
    }
    const grip = marker.getBoundingClientRect();
    const center = grip.x+grip.width/2;
    const returning = approach(center,animation,pressed,contact,
      animation && (boxes[activeIndex] ?? active.getBoundingClientRect()));
    geometry = mouse ? pointer : top ? tablet : direct;
    // The dark phone loses the bright contact line on the first release
    // frame. The wider glow recedes more slowly with the shrinking lens.
    reflection = dark && geometry===direct && returning ? releaseHighlight : 1;
    const {height,plateBox,flex,transit,cut} = project(box,scale,grip,metrics,touch,contact,padFor(grip));
    moving = lift>0;
    if (domLabels) return material;
    const opacity = 1-lift*lift*(3-2*lift);
    // Fade into the same silhouette the shader is leaving. Keep the
    // fully raised tablet path free of a second layout read. A mouse
    // accents a complete slot, so only the shader needs the face bounds.
    const lens = !mouse && (!top || opacity) ? face.getBoundingClientRect() : null;
    const rect = lens && [lens.x-box.x-shift,lens.y-box.y-inset,lens.width,lens.height];
    const resting = touch ? rect : [grip.x-box.x,grip.y-box.y+cut,grip.width,grip.height-2*cut];
    // In the top bar the whole destination changes tint at the crossing.
    // Once raised, the texture only changes on a new destination. The GPU
    // moves the optical boundary over this ink without another upload.
    if (top) {
      const frame = opacity ? [lift,...resting,outset,inset].join("/") : "held";
      // The plate crosses its resting width twice. On the final approach
      // put labels on their native grid as soon as the projected width
      // rounds to that grid. Keep the exact geometry and signed spring.
      const returningGrid = transit?.recovering && !flex && outset<0 &&
        Math.round((box.width+2*outset)*scale)===Math.round(box.width*scale);
      const bounds = !pressed && !lift && (!outset || returningGrid) && !shift && inset===trim
        ? {width:box.width,height} : plateBox;
      const alternate = Math.round((bounds===plateBox ? box.width : plateBox.width)*scale);
      return {...material,[alternateInkWidth]:alternate,...ink(bounds,scale,key+"top:"+activeKey+"/"+frame,(ctx,w,h)=>{
        plate(ctx,w,h);
        if (opacity>0) {
          ctx.save();
          ctx.scale(w/(box.width+2*outset),h/height);
          ctx.translate(outset,0);
          selection(ctx,...resting,opacity);
          ctx.restore();
        }
        ctx.scale(w/box.width,1);
        paint(ctx,w,h);
      })};
    }
    // Paint both sets of symbols once at full spread. Their centres
    // move with the glass, while the DOM stays in its original bounds.
    function variant(cache,selected) {
      return cache(plateBox,scale,key,(ctx,w,h)=>{
        ctx.scale(w/box.width,1);
        paint(ctx,w,h,selected);
        // Cache the source intervals with the artwork. They follow the
        // measured layout, including unequal widths, gaps and RTL.
        if (selected) slots = boxes.map(b=>[(b.x-box.x)/box.width,b.width/box.width]);
      });
    }
    const base = variant(plain,false);
    const accentInk = variant(tinted,true);
    // Keep the neutral plate under the lettering throughout the handoff.
    // SwiftUI's Mac dock accents a whole destination. Use the moving
    // center (not the cursor) so an off-center grab keeps its offset.
    let region = rect;
    focus = 1;
    if (geometry===pointer) {
      focus = 0;
      region = null;
      for (const b of boxes) {
        if (center<b.left || center>=b.right) continue;
        const d = Math.min(1,Math.abs(2*(center-b.left)/b.width-1));
        focus = 1-d*d*(3-2*d);
        region = [b.x-box.x,b.y-box.y,b.width,b.height];
        break;
      }
    }
    // At full pressure the resting wash disappears. The mouse lens can
    // then move and magnify continuously over the same slot texture.
    // Keep gaps, fractional slot edges and the landing wash in the key.
    const frame = mouse
      ? ["mouse",box.width,height,outset,...(region ?? ["gap"]),opacity,...(opacity ? resting : [])].join("/")
      : ["direct",lift,...rect,...resting,outset].join("/");
    return {...material,...ink(plateBox,scale,key+frame,(ctx,w,h)=>{
      plate(ctx,w,h);
      const width = box.width+2*outset;
      ctx.scale(w/width,h/height);
      ctx.translate(outset,0);
      if (opacity>0) selection(ctx,...resting,opacity);
      // Complementary clips let an outline become a filled symbol only
      // beneath the optical boundary. Keep the wash on a single layer.
      ctx.save();
      ctx.beginPath();
      ctx.rect(-outset,0,width,height);
      if (region) ctx.roundRect(...region,geometry===pointer ? 0 : region[3]/2);
      ctx.clip("evenodd");
      ctx.drawImage(base.foreground,-outset,0,width,height);
      ctx.restore();
      if (!region) return;
      ctx.beginPath();
      ctx.roundRect(...region,geometry===pointer ? 0 : region[3]/2);
      ctx.clip();
      const image = accentInk.foreground;
      if (geometry!==direct || zoom===1 || !edgeDepth || !lift) {
        ctx.drawImage(image,-outset,0,width,height);
        return;
      }
      // The shader magnifies around the moving lens. Inverse-project each
      // symbol's centre to keep it over its own tab as the rim crosses it.
      // Copy only the visible slots, at 1:1 scale at full lift. A shared
      // crop boundary keeps neighbouring labels from painting twice.
      const inverse = 1/(1+(zoom-1)*lift);
      const pivot = rect[0]+rect[2]/2;
      for (const [start,span] of slots) {
        const left = start*width-outset;
        if (left>=rect[0]+rect[2] || left+span*width<=rect[0] || !span) continue;
        const crop = span*inverse;
        const source = start+(span-crop)/2;
        const dest = pivot+(left-pivot)*inverse;
        ctx.drawImage(image,source*image.width,0,crop*image.width,image.height,
          dest,0,crop*width,height);
      }
    })};
  });
  const lens = editorLayer(marker,(box,_scale,dark)=>{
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
    return {role:"switch",strength:0,profiles:reading,controlBevel:"tab",plateHeight,plateWidth,
      plateOffsetX:plateCenter-box.x-box.width/2,
      lensOpacity:t*t*(3-2*t),brightness:(dark ? -5 : 19)/255,rim:dark ? .8 : 1,
      highlight:lift*reflection,halo:Math.sqrt(reflection),
      bend:-geometry.edgeDepth*lift,magnification:1+(geometry.zoom-1)*lift,
      dispersion:(options.dispersion ?? .75)*lift};
  });
  return [{...layer,[usesArtwork]:true,
    observeGeometry(schedule) {
      invalidate = schedule;
      if (captions) return;
      captions = new win.ResizeObserver(reflow);
      for (const node of bar.querySelectorAll(items+" > :is(span,svg)")) captions.observe(node);
      doc.fonts.addEventListener("loadingdone",reflow);
    },
    needsFrame:()=>enabled() && (dock.pressurePending ?? dock.pending),
    paintBounds(box) {
      return outset || inset || shift ? {x:box.x-outset+shift,y:box.y+inset,width:box.width+2*outset,height:box.height-2*inset} : box;
    },
    [fallbackMotion](scale) {
      if (!scale) return reset();
      layer.present({live:false});
      if (!enabled() || marker.hidden || !fallback(scale)) reset();
    },
    present(state) {
      layer.present(state);
      if (!state.live || !enabled() || marker.hidden) reset();
      else bar.toggleAttribute("data-gl-tab-ink",!domLabels);
    },
    destroy() {
      captions?.disconnect();
      doc.fonts.removeEventListener("loadingdone",reflow);
      reduced.removeEventListener("change",clearMotion);
      reset();
      layer.destroy();
    },
  // The dock sizes its face inside its own ResizeObserver. Watching that
  // output again can cause a same-depth delivery loop at fractional zoom.
  // Share the plate watcher when the dock already invalidates on placement.
  },{...lens,[resizeSource]:tabAccessory.get(marker)?.resizeSource,toneSource:bar,enabled:()=>moving,
    present({live}) { lens.present({live:live && enabled()}); },
  }];
}
