import {motionReport,validateMotion} from "./motion.mjs";

// One browser task takes the geometry and hit stack from the same layout.
// Only fixture names, opted-in handles, enums, numbers and flags cross the page boundary.
// Anonymous IDs describe DOM order in this snapshot. Query again after edits.
function snapshot({mode,id,point,targets,edges}) {
  const body = document.body;
  // A named target only needs the alias candidates. Anonymous IDs and
  // full snapshots still use body order. Never carry IDs across edits.
  const single = mode==="hit" || mode==="preflight";
  const partial = mode==="handle" || mode==="handles" || mode==="state" || single;
  let order;
  const ordered = ()=>order ??= body?.querySelectorAll("*") ?? [];
  const search = "button[data-gl-search-back],button[data-gl-search-close],[data-gl-search-field] button";
  const validAlias = name=>/^[A-Za-z][\w.-]{0,63}$/.test(name) && !/^n\d+$/.test(name);
  let selector = "[data-gl-inspect],"+search;
  const names = new Set(("art lens volume name stops contrast auto swap diagnostic retry " +
    "track play position loop repeat water moving fixed dock edit preview panel page title note type " +
    "solid photo background remove notice undo copy coast coast-guide coast-saved coast-route coast-query guide route saved").split(" "));
  if (mode==="handle" && validAlias(id)) {
    // A single handle has no hit stack or ancestor IDs to resolve. Match
    // every possible source of this exact name, including duplicates.
    // The alias grammar excludes quotes and escapes in the attribute value.
    selector = '[data-gl-inspect="'+id+'"]';
    if (names.has(id)) selector += ",#"+id;
    if (id.startsWith("search-")) selector += ","+search;
  } else if (partial) {
    // Avoid copying every private list ID into JS for a point query. Use
    // the document index only as a presence test for fixed, trusted names.
    // The selector still returns *all* duplicates in body order.
    for (const name of names) {
      if (Document.prototype.getElementById.call(document,name)) selector += ",#"+name;
    }
  }
  const elements = body ? [body,...(partial ? body.querySelectorAll(selector) : ordered())] : [];
  const counts = new Map();
  const aliases = elements.map(el=>{
    const chosen = el.getAttribute("data-gl-inspect");
    const alias = chosen!==null ? (validAlias(chosen) ? chosen : null) :
      names.has(el.id) ? el.id : el.localName!=="button" ? null :
      el.matches("button[data-gl-search-back]") ? "search-back" :
      el.matches("button[data-gl-search-close]") ? "search-close" :
      el.matches("[data-gl-search-field] button") ? "search-open" : null;
    if (alias) counts.set(alias,(counts.get(alias) ?? 0)+1);
    return alias;
  });
  const ids = new Map(), byId = new Map();
  elements.forEach((el,i)=>{
    const alias = aliases[i];
    if (counts.get(alias)===1) {
      ids.set(el,alias);
      byId.set(alias,el);
    } else if (!partial) {
      const key = "n"+i;
      ids.set(el,key);
      byId.set(key,el);
    }
  });
  // Resolve only the anonymous positions requested. A uniquely named
  // element cannot be addressed by its position in a full snapshot.
  if (partial) {
    for (const key of targets ?? [id]) if (/^n(?:0|[1-9]\d*)$/.test(key)) {
      const index = Number(key.slice(1));
      const el = index===0 ? body : ordered()[index-1];
      if (el && !ids.has(el)) {
        ids.set(el,key);
        byId.set(key,el);
      }
    }
  }
  if (mode==="handles") return targets.map(name=>byId.get(name) ?? null);
  if (mode==="handle") return byId.get(id) ?? null;

  const tags = new Set(("body header footer main nav aside section article h1 h2 h3 h4 h5 h6 p div span small " +
    "details summary dialog form fieldset legend label button input select option textarea output progress meter " +
    "strong em b i code pre a img figure figcaption canvas picture video audio br hr " +
    "ol ul li dl dt dd menu table thead tbody tfoot tr th td svg g path line polygon polyline rect circle ellipse use " +
    "script style noscript template").split(" "));
  const roles = new Set(("none presentation generic main banner complementary navigation region article document " +
    "group form heading link img button switch slider checkbox radio radiogroup spinbutton searchbox textbox search " +
    "combobox option listbox list listitem tab tablist tabpanel toolbar separator dialog alertdialog menu menubar " +
    "menuitem menuitemcheckbox menuitemradio status alert progressbar meter table row rowgroup columnheader rowheader " +
    "cell grid gridcell tooltip tree treeitem application").split(" "));
  const implicit = new Map(Object.entries({button:"button",summary:"button",main:"main",article:"article",
    nav:"navigation",aside:"complementary",fieldset:"group",textarea:"textbox",option:"option",output:"status",
    progress:"progressbar",meter:"meter",dialog:"dialog",ol:"list",ul:"list",li:"listitem",img:"img",
    table:"table",tr:"row",td:"cell",hr:"separator"}));
  function roleOf(el,tag) {
    const explicit = el.getAttribute("role")?.toLowerCase().split(/\s+/).find(value=>roles.has(value));
    if (explicit) return explicit;
    if (tag==="input") {
      if (["checkbox","radio"].includes(el.type)) return el.type;
      if (["submit","reset","button","image"].includes(el.type)) return "button";
      if (el.type==="range") return "slider";
      if (el.type==="number") return "spinbutton";
      if (el.type==="search") return "searchbox";
      if (["text","tel","url","email"].includes(el.type)) return "textbox";
    }
    if (tag==="select") return el.multiple || el.size>1 ? "listbox" : "combobox";
    if (tag==="a" && el.hasAttribute("href")) return "link";
    if (tag==="section" && el.matches("[aria-label],[aria-labelledby]")) return "region";
    if (/^h[1-6]$/.test(tag)) return "heading";
    return implicit.get(tag) ?? "generic";
  }

  const viewport = {width:innerWidth,height:innerHeight};
  const screen = {x:0,y:0,...viewport};
  function intersect(a,b,horizontal=true,vertical=true) {
    const x = horizontal ? Math.max(a.x,b.x) : a.x;
    const y = vertical ? Math.max(a.y,b.y) : a.y;
    return {x,y,width:horizontal ? Math.max(0,Math.min(a.x+a.width,b.x+b.width)-x) : a.width,
      height:vertical ? Math.max(0,Math.min(a.y+a.height,b.y+b.height)-y) : a.height};
  }
  const inside = (p,r)=>p.x>=r.x && p.y>=r.y && p.x<r.x+r.width && p.y<r.y+r.height;
  const state = (el,key)=>{
    const value = el.getAttribute("aria-"+key)?.toLowerCase();
    return value==="true" ? true : value==="false" ? false : value==="mixed" ? "mixed" : null;
  };
  // A live surface marks its DOM owner. Custom renderers can identify the
  // corresponding element without exposing CSS, class names or content.
  const composition = {surfaces:[],nested:[],feedback:[],corners:[]};
  function measureCorners(style,rect) {
    if (style.transform!=="none" || style.scale && style.scale!=="none" ||
        style.rotate && style.rotate!=="none") return null;
    const r = [style.borderTopLeftRadius,style.borderTopRightRadius,
      style.borderBottomRightRadius,style.borderBottomLeftRadius];
    // Measure circular CSS corners only. Scale adjacent radii together as
    // the browser does when a capsule's declared radius exceeds its height.
    if (r.some(s=>!/^\d+(?:\.\d+)?px$/.test(s))) return null;
    const [a,b,c,d] = r.map(parseFloat);
    const scale = Math.min(1,rect.width/(a+b),rect.height/(b+c),rect.width/(c+d),rect.height/(d+a));
    return [a,b,c,d].map(v=>v*scale);
  }
  function compareCorners(outer,inner) {
    const a = outer.rect, b = inner.rect;
    const gaps = [b.y-a.y,a.x+a.width-b.x-b.width,a.y+a.height-b.y-b.height,b.x-a.x];
    if (!outer.radii || !inner.radii || gaps.some(g=>g < 0)) return;
    const names = ["topLeft","topRight","bottomRight","bottomLeft"];
    for (const [i,actual] of inner.radii.entries()) {
      const first = gaps[i], second = gaps[(i+3)%4];
      if (Math.abs(first-second)>0.5) continue;
      const inset = (first+second)/2;
      if (inset>=outer.radii[i]) continue;
      const expected = Math.min(outer.radii[i]-inset,b.width/2,b.height/2);
      if (Math.abs(actual-expected)>1) composition.corners.push({
        outer:outer.id,inner:inner.id,corner:names[i],inset,expected,actual
      });
    }
  }
  // An open, non-modal dialog stays in its ordinary layout. showModal()
  // promotes the dialog and blocks the rest of the document without
  // writing [inert]. Multiple dialogs can match :modal at once. Consult
  // the browser's frontmost hit (including a backdrop) and focus, never
  // source order. If neither identifies a dialog, offer no actions.
  const modal = "dialog:modal";
  const dialogs = globalThis.CSS?.supports?.("selector(dialog:modal)")
    ? document.querySelectorAll(modal) : [];
  const canInspectPopovers = globalThis.CSS?.supports?.("selector(:popover-open)");
  const active = dialogs.length>1
    ? document.elementFromPoint(innerWidth/2,innerHeight/2)?.closest(modal) ??
      document.activeElement?.closest(modal)
    : dialogs[0];
  const parents = new Map();
  function describe(el) {
    // Top-layer boxes start a fresh clip, opacity and glass context.
    // Keep their DOM parent ID. Only a modal can escape an inert parent.
    const promoted = (dialogs.length && el.localName==="dialog" && el.matches(modal)) ||
      (canInspectPopovers && el.hasAttribute("popover") && el.matches(":popover-open"));
    const ancestor = promoted ? undefined : parents.get(el.parentElement);
    const style = getComputedStyle(el);
    const {x,y,width,height} = el.getBoundingClientRect();
    const rect = {x,y,width,height};
    // A display:contents wrapper owns no box to fade or clip. Descendants
    // still inherit the nearest painted ancestor's opacity and overflow.
    const boxless = !width && !height && style.display==="contents";
    const opacity = (boxless ? 1 : Number(style.opacity))*(ancestor?.opacity ?? 1);
    const clip = ancestor?.clip ?? screen;
    const clipRect = intersect(rect,clip);
    const clipped = clipRect.width<width || clipRect.height<height;
    // Estimate rectangular overflow in CSS pixels. The browser's hit test
    // remains authoritative for shapes and positioned descendants.
    let next = clip;
    if (!boxless && (style.overflowX!=="visible" || style.overflowY!=="visible")) {
      const sx = el.offsetWidth ? width/el.offsetWidth : 1, sy = el.offsetHeight ? height/el.offsetHeight : 1;
      const area = {x:x+el.clientLeft*sx,y:y+el.clientTop*sy,width:el.clientWidth*sx,height:el.clientHeight*sy};
      next = intersect(clip,area,style.overflowX!=="visible",style.overflowY!=="visible");
    }

    const hidden = !width || !height || !el.checkVisibility({visibilityProperty:true,contentVisibilityAuto:true});
    const visible = !hidden && opacity>0 && clipRect.width>0 && clipRect.height>0;
    let surface = ancestor?.surface;
    if (!partial && visible) {
      const live = el.hasAttribute("data-gl-live") || el.hasAttribute("data-gl-inspect-surface");
      if (live || (surface && el.hasAttribute("data-gl-inspect-inset"))) {
        const layer = {id:ids.get(el),rect,radii:measureCorners(style,rect)};
        if (surface) {
          const overlap = intersect(surface.clip,clipRect);
          if (live && overlap.width>0 && overlap.height>0) {
            // An independently moving selection or thumb is part of its
            // host control. Keep it visible in the audit, in a separate list.
            const pairs = el.matches(".gl-selection,.gl-switch-thumb,.gl-media-thumb")
              ? composition.feedback : composition.nested;
            pairs.push({outer:surface.id,inner:layer.id});
          }
          compareCorners(surface,layer);
        }
        if (live) {
          composition.surfaces.push(layer.id);
          surface = {...layer,clip:clipRect};
        }
      }
    }
    parents.set(el,{clip:next,opacity,surface});
    const tag = tags.has(el.localName) ? el.localName : "other";
    const role = roleOf(el,tag);
    const disabled = el.matches(":disabled") || !!el.closest('[aria-disabled="true" i]');
    // Native modal content escapes an inert wrapper. Explicit inertness
    // on the active dialog itself or within it still takes precedence.
    const explicit = el.closest("[inert]");
    const inert = dialogs.length
      ? !active?.contains(el) || (explicit!==null && active.contains(explicit))
      : explicit!==null;
    const readOnly = el.matches("input[readonly],textarea[readonly]") || state(el,"readonly")===true;
    const actions = [];
    if (!hidden && !disabled && !inert) {
      if (el.tabIndex>=0 || el.hasAttribute("tabindex") || el.isContentEditable) actions.push("focus");
      if (el.matches("button,input:not([type=file]),a[href],label,summary,select,textarea") ||
          ["button","switch","checkbox","tab","radio","option","menuitem","link"].includes(role)) actions.push("click");
      if (!readOnly && (el.isContentEditable || ["textbox","searchbox","spinbutton"].includes(role))) actions.push("fill");
      if (!readOnly && role==="slider") actions.push("drag");
    }
    return {id:ids.get(el),parent:ids.get(el.parentElement) ?? null,tag,role,rect,clipRect,clipped,
      hidden,visible,opacity,pointerEvents:style.pointerEvents==="none" ? "none" : "auto",
      zIndex:style.zIndex==="auto" ? null : Number(style.zIndex),
      transparentBackground:style.backgroundColor==="rgba(0, 0, 0, 0)" && style.backgroundImage==="none",
      ariaHidden:!!el.closest('[aria-hidden="true" i]'),inert,disabled,readOnly,focused:document.activeElement===el,
      checked:el.matches("input[type=checkbox],input[type=radio]") ? (el.indeterminate ? "mixed" : el.checked) : state(el,"checked"),
      selected:tag==="option" ? el.selected : state(el,"selected"),pressed:state(el,"pressed"),expanded:state(el,"expanded"),actions};
  }
  // Playwright would otherwise encode each property of every node as
  // a separate protocol value. Only pack the redacted snapshot, never DOM
  // objects. Use the original transfer if JSON could change the result.
  function transfer(result) {
    if ("toJSON" in Object.prototype || "toJSON" in Array.prototype) return result;
    let exact = true;
    const packed = JSON.stringify(result,(_,value)=>{
      if (value===undefined || typeof value==="number" && (!Number.isFinite(value) || Object.is(value,-0)))
        exact = false;
      return value;
    });
    return exact ? packed : result;
  }

  // A state check follows the current aliases, including replacements.
  // Visit only their ancestor paths, but retain the same anonymous IDs,
  // layout context and body order as a full snapshot.
  if (mode==="state") {
    const paths = new Set();
    for (const name of targets) {
      for (let el=byId.get(name);el && !paths.has(el);el=el.parentElement) {
        paths.add(el);
        if (el===body) break;
      }
    }
    const nodes = [];
    function include(el,index) {
      if (!paths.delete(el)) return;
      if (!ids.has(el)) ids.set(el,"n"+index);
      nodes.push(describe(el));
    }
    include(body,0);
    if (paths.size) {
      const all = ordered();
      for (let i=0;i<all.length && paths.size;i++) include(all[i],i+1);
    }
    return transfer({viewport,nodes,ambiguous:targets.filter(name=>counts.get(name)>1)});
  }
  // Geometry and every requested hit are collected in one browser task.
  const nodes = single ? null : elements.map(describe);
  const tree = {viewport,nodes};
  if (composition.surfaces.length) tree.composition = composition;
  if (mode==="tree") return transfer(tree);
  if (mode==="diagnostic") return tree;
  const lookup = new Map(nodes?.map(n=>[n.id,n]));
  if (single) {
    const probe = hit(id);
    if (mode==="hit") return probe;
    // Drive will collect the resulting tree after input. A blocked action
    // still needs the complete diagnostic snapshot in this same page task.
    if (probe.reachable) return {passed:true,hits:[probe]};
    // Keep the original rejection, even if the layout changes on a read.
    return transfer({tree:snapshot({mode:"diagnostic"}),hits:[probe],passed:false});
  }
  const hits = edges ? targets.flatMap(edgeHits) : targets.map(name=>hit(name));
  return transfer({tree,hits,passed:hits.every(h=>h.reachable)});

  function edgeHits(id) {
    const center = hit(id);
    if (!center.point || center.reason==="hidden") return [center];
    // Use the full bounds, not the surviving clip. Stay inside the box
    // to avoid rounded-off boundaries and skip curved capsule corners.
    const {width,height} = lookup.get(id).rect;
    const {x,y} = center.point;
    const dx = width/2-Math.min(2,width/4), dy = height/2-Math.min(2,height/4);
    return [
      {...center,sample:"center"},
      {...hit(id,{x,y:y-dy}),sample:"top"},
      {...hit(id,{x:x+dx,y}),sample:"right"},
      {...hit(id,{x,y:y+dy}),sample:"bottom"},
      {...hit(id,{x:x-dx,y}),sample:"left"}
    ];
  }

  function hit(id,p=point) {
    const target = byId.get(id);
    if (!target) return {target:mode==="hit" ? null : id,point:null,actual:null,stack:[],
      reachable:false,reason:"unknown-target",interceptedBy:null};
    let node = lookup.get(id);
    if (!node) {
      const path = [];
      for (let el=target;body.contains(el);el=el.parentElement) path.push(el);
      node = path.reverse().map(describe).at(-1);
    }
    const {rect,clipRect} = node;
    p ??= {x:rect.x+rect.width/2,y:rect.y+rect.height/2};
    const hits = inside(p,screen) ? document.elementsFromPoint(p.x,p.y) : [];
    // The browser can return anonymous descendants, ancestors and
    // interceptors. Number just those nodes, in the same order as tree().
    if (partial) {
      const missing = new Set(hits.filter(el=>!ids.has(el) && body.contains(el)));
      if (missing.delete(body)) ids.set(body,"n0");
      if (missing.size) {
        const all = ordered();
        for (let i=0;i<all.length && missing.size;i++) {
          if (missing.delete(all[i])) ids.set(all[i],"n"+(i+1));
        }
      }
    }
    const stack = [...new Set(hits.filter(el=>ids.has(el)).map(el=>ids.get(el)))];
    const actual = stack[0] ?? null;
    const own = target.contains(hits[0] ?? null);
    let reason;
    if (node.hidden) reason = "hidden";
    else if (node.inert) reason = "inert";
    else if (node.disabled) reason = "disabled";
    else if (!inside(p,screen)) reason = "outside-viewport";
    else if (!inside(p,rect)) reason = "outside-target";
    else if (own) reason = "hit";
    else if (node.pointerEvents==="none") reason = "pointer-events-none";
    else if (!inside(p,clipRect) && !stack.includes(id)) reason = "clipped";
    else if (!stack.includes(id)) reason = "no-hit";
    else reason = "intercepted";
    return {target:id,point:p,actual,stack,reachable:reason==="hit",reason,
      interceptedBy:reason==="intercepted" ? actual : null};
  }
}

async function readSnapshot(page,request) {
  const result = await page.evaluate(snapshot,request);
  return typeof result==="string" ? JSON.parse(result) : result;
}

export async function inspectTree(page) {
  return readSnapshot(page,{mode:"tree"});
}

const flags = new Set(["present","visible","hidden","clipped","disabled","inert","ariaHidden","readOnly","focused"]);
const states = new Set(["pressed","checked","selected","expanded"]);
const dimensions = new Map([["minWidth","width"],["maxWidth","width"],["minHeight","height"],["maxHeight","height"]]);

// Validate *before* dispatching input. Limit requests to stable handles and
// numeric/enum data from the existing redacted tree. Never pass expected
// values to fixture code or allow arbitrary DOM property access.
export function validateExpect(expect) {
  const record = value=>value!==null && typeof value==="object" &&
    [null,Object.prototype].includes(Object.getPrototypeOf(value));
  const invalid = ()=>{ throw new TypeError("Invalid inspection expectations"); };
  if (!record(expect)) invalid();
  const entries = Object.entries(expect);
  if (!entries.length || entries.length>16) invalid();
  for (const [id,fields] of entries) {
    if (!/^[A-Za-z][\w.-]{0,63}$/.test(id) || /^n\d+$/.test(id) || !record(fields)) invalid();
    if (fields.present===false && Object.keys(fields).length!==1) invalid();
    for (const [field,value] of Object.entries(fields)) {
      if (flags.has(field) && typeof value==="boolean") continue;
      if (states.has(field) && (typeof value==="boolean" || value==="mixed" || value===null)) continue;
      if (dimensions.has(field) && Number.isFinite(value) && value>=0) continue;
      invalid();
    }
    if (fields.minWidth>fields.maxWidth || fields.minHeight>fields.maxHeight) invalid();
  }
}

export async function checkState(page,expect) {
  validateExpect(expect);
  const entries = Object.entries(expect).map(([id,fields])=>[id,Object.entries(fields)]);
  const observed = await readSnapshot(page,{mode:"state",targets:entries.map(([id])=>id)});
  const nodes = new Map(observed.nodes.map(node=>[node.id,node]));
  const failures = [];
  for (const [target,fields] of entries) {
    const node = nodes.get(target);
    const present = fields.find(([key])=>key==="present")?.[1] ?? true;
    const actual = observed.ambiguous.includes(target) ? "ambiguous" : !!node;
    if (present!==actual) failures.push({target,field:"present",expected:present,actual});
    if (!node || !present) continue;
    for (const [field,expected] of fields) {
      if (field==="present") continue;
      const dimension = dimensions.get(field);
      const actual = dimension ? node.rect[dimension] : node[field];
      const match = dimension ? (field.startsWith("min") ? actual>=expected : actual<=expected) : actual===expected;
      if (!match) failures.push({target,field,expected,actual});
    }
  }
  return {observed,failures,passed:failures.length===0};
}

function pointRequest(mode,id,point) {
  if (typeof id!=="string") throw new TypeError("Expected a node ID");
  if (point!==undefined && (!Number.isFinite(point?.x) || !Number.isFinite(point?.y)))
    throw new TypeError("Expected a finite viewport point");
  return {mode,id,point:point && {x:point.x,y:point.y}};
}

export async function diagnoseHit(page,id,point) {
  return page.evaluate(snapshot,pointRequest("hit",id,point));
}

// For the drive command only. Explicit verification always returns a tree.
export async function preflightInput(page,id,point) {
  if (typeof id!=="string" || !/^[A-Za-z][\w.-]{0,63}$/.test(id)) throw new TypeError("Expected a target ID");
  return readSnapshot(page,pointRequest("preflight",id,point));
}

export async function targetHandle(page,id) {
  if (typeof id!=="string") throw new TypeError("Expected a node ID");
  const handle = await page.evaluateHandle(snapshot,{mode:"handle",id});
  const element = handle.asElement();
  if (!element) await handle.dispose();
  return element;
}

// Use from a Playwright test on a trusted synthetic page. No input is sent.
export async function verifyTargets(page,targets,point,{edges=false}={}) {
  if (!Array.isArray(targets) || !targets.length ||
      !targets.every(id=>typeof id==="string" && /^[A-Za-z][\w.-]{0,63}$/.test(id)))
    throw new TypeError("Provide one or more target IDs");
  if (typeof edges!=="boolean" || (edges && point!==undefined))
    throw new TypeError("Edge checks require a boolean flag and no explicit point");
  if (point!==undefined && (targets.length!==1 || !Number.isFinite(point?.x) || !Number.isFinite(point?.y)))
    throw new TypeError("A viewport point requires a single ID and two finite coordinates");
  return readSnapshot(page,{mode:"verify",targets:[...new Set(targets)],edges,point:point && {x:point.x,y:point.y}});
}

// Follow the same nodes through an action, even if a rerender assigns
// their IDs to replacements. Sampling never dispatches an event itself.
export async function traceBounds(page,targets,act,ms=500,motion) {
  if (!Array.isArray(targets) || !targets.length || targets.length>16 ||
      !targets.every(id=>typeof id==="string" && /^[A-Za-z][\w.-]{0,63}$/.test(id)) ||
      new Set(targets).size!==targets.length || !Number.isInteger(ms) || ms<1 || ms>5000)
    throw new TypeError("Provide 1–16 distinct target IDs and 1–5000 ms");
  if (motion!==undefined) validateMotion(targets,motion);
  const nodes = await page.evaluateHandle(snapshot,{mode:"handles",targets});
  let sampler;
  try {
    sampler = await nodes.evaluateHandle((elements,recordInput)=>{
      if (elements.some(el=>!el)) return null;
      const start = performance.now(), rows = [];
      const round = value=>Math.round(value*1000)/1000;
      const sample = ()=>{
        const bounds = elements.map(el=>{
          if (!el.isConnected) return null;
          const {x,y,width,height} = el.getBoundingClientRect();
          return [x,y,width,height].map(round);
        });
        rows.push({ms:round(performance.now()-start),bounds});
      };
      sample();
      let timer, controller, eventsTruncated = false;
      const events = [];
      if (recordInput) {
        // Mark the next sample at dispatch without forcing extra layout.
        // A lift and another grip can both precede that same sample.
        controller = new AbortController();
        const observe = event=>{
          if (!event.isTrusted || (event.type==="pointermove" && !event.buttons)) return;
          if (events.length>=256 || rows.length>=1800) { eventsTruncated=true; return; }
          events.push({type:event.type,pointer:event.pointerType,pointerId:event.pointerId,primary:event.isPrimary,
            ms:round(event.timeStamp-start),observedMs:round(performance.now()-start),nextRow:rows.length});
        };
        for (const type of ["pointerdown","pointermove","pointerup","pointercancel"])
          window.addEventListener(type,observe,{capture:true,passive:true,signal:controller.signal});
      }
      const tick = ()=>{
        sample();
        if (rows.length<1800) timer = requestAnimationFrame(tick);
      };
      timer = requestAnimationFrame(tick);
      const cancel = ()=>{
        cancelAnimationFrame(timer);
        controller?.abort();
      };
      return {
        end:async ms=>{
          const actionMs = round(performance.now()-start);
          await new Promise(resolve=>setTimeout(resolve,ms));
          cancel();
          sample();
          return {clockStart:start,actionMs,rows,events,eventsTruncated};
        },
        cancel
      };
    },motion!==undefined);
    if (!await sampler.evaluate(rec=>!!rec)) throw new RangeError("Unknown trace target");
    const result = await act();
    const {clockStart,actionMs,rows,events,eventsTruncated} = await sampler.evaluate((rec,ms)=>rec.end(ms),ms);
    const frames = rows.slice(1,-1);
    const gaps = frames.slice(1).map((r,i)=>r.ms-frames[i].ms).sort((a,b)=>a-b);
    const round = value=>Math.round(value*1000)/1000;
    const percentile = p=>gaps.length ? round(gaps[Math.ceil(p*gaps.length)-1]) : null;
    const summary = targets.map((target,i)=>{
      const rects = rows.map(row=>row.bounds[i]).filter(Boolean);
      const [x,y,width,height] = rects[0];
      const widths = rects.map(r=>r[2]);
      return {target,detachedAtMs:rows.find(row=>!row.bounds[i])?.ms ?? null,
        stretchPx:round(Math.max(...widths)-width),compressionPx:round(width-Math.min(...widths)),
        maxTravelPx:round(Math.max(...rects.map(([a,b,w,h])=>Math.hypot(a-x+(w-width)/2,b-y+(h-height)/2))))};
    });
    const trace = {targets,actionMs,frames:frames.length,truncated:frames.length>=1799,
      p50Ms:percentile(.5),p95Ms:percentile(.95),summary,rows};
    if (motion) trace.motion = motionReport(trace,motion,events,eventsTruncated);
    return {result,clockStart,trace};
  } finally {
    if (sampler) {
      await sampler.evaluate(rec=>rec?.cancel()).catch(()=>{});
      await sampler.dispose();
    }
    await nodes.dispose();
  }
}
