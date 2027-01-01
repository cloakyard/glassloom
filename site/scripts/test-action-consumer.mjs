import assert from "node:assert/strict";

export async function checkTouchMenus(page,src) {
  await page.evaluate(async src => {
    const {mountToolbar,mountToolbarTitleMenu} = await import(src);
    const root = document.body.appendChild(document.createElement("div"));
    root.className = "gl-toolbar";
    root.style.cssText = "position:fixed;left:10px;top:10px;width:200px";
    root.innerHTML = '<button data-toolbar-title></button><div class="gl-control-group">'+
      '<button>A</button><button>B</button></div><button data-more hidden>More</button>';
    const [title,a,,more] = root.querySelectorAll("button");
    const log = [];
    a.onclick = () => log.push("A");
    const bar = mountToolbar(root,{titleWidth:80});
    const touch = matchMedia("(any-pointer: coarse)").matches;
    if ((touch && (more.offsetWidth!==44 || !a.parentElement.hidden)) ||
        (!touch && (a.offsetWidth!==36 || !more.hidden))) throw Error("Toolbar overflow disagrees with target size");
    const picker = mountToolbarTitleMenu(title,{label:"View",value:"One",onChange:id=>log.push(id),
      items:["One","Two","Three"].map(id=>({id,label:id}))});
    window.toolbarTest = {log,dispose() {
      picker.destroy();
      bar.destroy();
      const custom = mountToolbar(root,{titleWidth:80,metrics:{diameter:32}});
      if (a.offsetWidth!==32 || !more.hidden) throw Error("Explicit action diameter ignored");
      custom.destroy();
      root.remove();
      delete window.toolbarTest;
    }};
  },src);
  const title = page.locator(".gl-toolbar [data-toolbar-title]");
  const menu = page.locator(".gl-title-menu[open]");
  // Software compositing can stall a frame during a captured touch.
  // Check the actual state at each step without a fixed sleep.
  const visible = {timeout:6000};
  const closed = {...visible,state:"detached"};
  const center = async locator => {
    const {x,y,width,height} = await locator.boundingBox();
    return {x:x+width/2,y:y+height/2};
  };
  if (page.context().browser().browserType().name()==="chromium") {
    const session = await page.context().newCDPSession(page);
    const send = (type,...touchPoints) => session.send("Input.dispatchTouchEvent",{type,touchPoints});
    for (const outcome of ["cancel","outside","remount","choose"]) {
      const point = await center(title);
      await send("touchStart",point);
      if (outcome==="cancel") await send("touchMove",{...point,y:point.y+25});
      await menu.waitFor(visible);
      const row = menu.getByText("Two",{exact:true});
      // Slide ahead of the opening mask, then hold completely still.
      // No further move should be needed when the row becomes visible.
      if (outcome!=="cancel") await menu.evaluate(panel => Promise.all(panel.getAnimations().map(a => a.finished)));
      await send("touchMove",await center(row));
      await menu.locator("[data-gl-preview]").waitFor(visible);
      assert.equal(await title.textContent(),"One");
      if (outcome==="outside") {
        const box = await menu.boundingBox();
        await send("touchMove",{x:point.x,y:box.y+box.height+30});
      }
      if (outcome==="remount") await row.evaluate(button => {
        const parent = button.parentNode, next = button.nextSibling;
        button.remove();
        parent.insertBefore(button,next);
      });
      await send(outcome==="cancel" ? "touchCancel" : "touchEnd");
      if (outcome==="outside") {
        await page.evaluate(() => new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve))));
        assert.equal(await title.getAttribute("aria-expanded"),"true","An outside lift dismissed the menu");
        assert.equal(await menu.locator("[data-gl-preview]").count(),0);
        const box = await menu.boundingBox();
        const tap = {x:point.x,y:box.y+box.height+30};
        // Chromium may omit the click immediately after a slide. A
        // backdrop tap must still dismiss without hitting the page.
        const behind = await page.evaluateHandle(({x,y}) => {
          const button = document.body.appendChild(document.createElement("button"));
          button.style.cssText = "position:fixed;width:44px;height:44px;left:"+(x-22)+"px;top:"+(y-22)+"px";
          button.onclick = () => toolbarTest.log.push("behind");
          return button;
        },tap);
        await page.touchscreen.tap(tap.x,tap.y);
        await menu.waitFor(closed);
        await behind.evaluate(button => button.remove());
      } else await menu.waitFor(closed);
      assert.deepEqual(await page.evaluate(()=>toolbarTest.log),outcome==="choose" ? ["Two"] : []);
    }
    await session.detach();
  }
  // Touch selection must not leave a synthetic click that reopens the
  // menu or breaks subsequent keyboard or assistive activation.
  await title.tap();
  await menu.waitFor(visible);
  await menu.evaluate(panel => Promise.all(panel.getAnimations().map(a => a.finished)));
  const [anchor,panel] = await Promise.all([title.boundingBox(),menu.boundingBox()]);
  assert.ok(Math.abs(anchor.x-panel.x)<=1 && Math.abs(anchor.y-panel.y)<=1,
    "The touch title menu should replace its trigger at the leading corner");
  const focusedFill = () => menu.evaluate(panel => {
    const row = panel.querySelector(":focus");
    return row && getComputedStyle(row).backgroundColor;
  });
  const touchFill = await focusedFill();
  await page.keyboard.press("ArrowDown");
  assert.notEqual(await focusedFill(),touchFill,"The keyboard should restore a visible row highlight");
  await menu.getByText("Three",{exact:true}).tap();
  assert.equal(await title.textContent(),"Three");
  await title.press("ArrowDown");
  await page.keyboard.press("Escape");
  assert.equal(await title.getAttribute("aria-expanded"),"false");
  await page.evaluate(()=>toolbarTest.dispose());
}

// A slide owns just its release row. Replay events on the original button
// as with implicit touch capture, even while the finger travels past it.
async function checkMenuSlides(page,src) {
  const style = await page.addStyleTag({url:src.replace("index.mjs","commands.css")});
  try {
    const actions = await page.evaluate(async src => {
      const {mountCommands} = await import(src);
      const root = document.body.appendChild(document.createElement("div"));
      const bar = root.appendChild(document.createElement("div"));
      bar.style.cssText = "position:fixed;left:10px;top:10px";
      const log = [];
      const items = ["Copy","Locked","Move","Share"].map(id => ({
        id,label:id,enabled:() => id!=="Locked",run:() => log.push(id),
      }));
      const menu = mountCommands(root,{bar,menus:[{label:"File",groups:[{id:"edits",items}]}]});
      const popup = root.querySelector(".gl-command-popup");
      const opener = menu.triggers[0];
      const send = (el,type,at,pointerType="touch",id=1) => {
        const rect = at?.getBoundingClientRect();
        el.dispatchEvent(new PointerEvent(type,{bubbles:true,isPrimary:id===1,pointerType,
          pointerId:id,clientX:rect ? rect.left+rect.width/2 : 0,clientY:rect ? rect.top+rect.height/2 : 0}));
      };
      const click = el => el.dispatchEvent(new MouseEvent("click",{bubbles:true,detail:1,cancelable:true}));
      const reveal = () => {
        send(opener,"pointerdown",opener);
        click(opener);
        return popup.getAnimations()[0];
      };
      const open = () => {
        reveal();
        for (const anim of popup.getAnimations()) anim.finish();
        return [...popup.querySelectorAll("button")];
      };
      const check = expected => {
        if (popup.querySelector("[data-gl-preview]")!==(expected??null) ||
            document.activeElement!==popup) throw Error("Incorrect slide preview or menu focus");
      };
      // A slide can interrupt the held button at maximum pressure.
      // The menu must replace the original, unscaled target.
      opener.style.cssText = "width:119px;height:51px;box-sizing:border-box";
      const rest = opener.getBoundingClientRect();
      const press = () => opener.dispatchEvent(new PointerEvent("pointerdown",{bubbles:true,
        pointerId:1,pointerType:"touch",isPrimary:true,buttons:1,clientX:rest.x+60,clientY:rest.y+25}));
      const pressure = () => opener.getAnimations().find(a=>a.effect.getKeyframes().some(f=>f.scale));
      for (const path of ["cancel","blur","move","slide"]) {
        press();
        const lift = pressure();
        if (matchMedia("(prefers-reduced-motion: reduce)").matches) {
          if (lift) throw Error("Reduced motion animated a menu press");
        } else {
          lift.pause();
          lift.currentTime = .7*lift.effect.getTiming().duration;
          const held = opener.getBoundingClientRect();
          // Median peak at the 119 pt trigger across 16 SwiftUI holds
          // in menu/{lift.json,dark/samples.json} on iPhone and iPad.
          if (Math.abs(held.width-133.5)>1 || Math.abs(held.height-58)>1 || opener.offsetWidth!==119)
            throw Error("Incorrect menu press footprint "+held.width+" × "+held.height);
        }
        if (path==="move") bar.style.translate = "4px";
        if (path==="move" || path==="slide") {
          send(opener,"pointermove",null);
          if (popup.matches(":popover-open")!==(path==="slide")) throw Error("Lost menu press anchor");
          const box = popup.getBoundingClientRect();
          if (path==="slide" && (Math.abs(box.x-rest.x)>1 || Math.abs(box.y-rest.y)>1))
            throw Error("Opening used the enlarged button");
        }
        const before = opener.getBoundingClientRect().width;
        const contraction = path==="slide" && pressure();
        if (path==="blur") window.dispatchEvent(new Event("blur"));
        else send(opener,"pointercancel",null);
        bar.style.translate = "";
        if (opener.hasAttribute("data-gl-menu-pressed") || popup.matches(":popover-open") || log.length)
          throw Error("Press survived cancellation");
        // A cancelled pointer unwinds from its visible size. Losing the
        // window or anchor clears the effect synchronously instead.
        if ((path==="cancel" || path==="slide") && lift) {
          const release = pressure();
          // A slide starts contracting at reveal. Cancellation must
          // finish that same animation without restarting the clock.
          if (!release || release===lift || (path==="slide" && release!==contraction) ||
              release.effect.getTiming().duration!==40 ||
              Math.abs(opener.getBoundingClientRect().width-before)>.1)
            throw Error("Cancelled press lost its contraction");
          await release.finished;
        }
        if (pressure() || opener.getBoundingClientRect().width!==rest.width)
          throw Error("Menu press did not return to rest");
      }
      opener.style.cssText = "";
      const opening = reveal();
      if (getComputedStyle(popup).outlineStyle!=="none") throw Error("Touch drew a focus ring around the panel");
      if (CSS.supports("backdrop-filter","blur(1px)") &&
          !matchMedia("(prefers-reduced-transparency: reduce), (prefers-contrast: more), (forced-colors: active)").matches &&
          getComputedStyle(popup).backdropFilter==="none") throw Error("Touch menu lost the backdrop");
      if (opening) {
        const opacity = i => Number(getComputedStyle(popup.children[i]).opacity);
        opening.pause();
        opening.currentTime = 130;
        if (opacity(0)!==0 || opacity(1)!==0) throw Error("Menu clipped visible command text");
        // The mask already contains Move. Releasing here before its
        // label appears must not run it or accept a compatibility click.
        const [copy,,move] = popup.children;
        const rect = move.getBoundingClientRect();
        if (document.elementFromPoint(rect.left+rect.width/2,rect.top+rect.height/2)!==move)
          throw Error("Missing early release target");
        send(copy,"pointerdown",copy);
        send(copy,"pointerup",move);
        click(copy);
        check();
        if (log.length) throw Error("Early release ran an invisible command");
        // A mouse or native tap on an overflowing panel has no slide
        // preview. Delay its compatibility click until the ink appears.
        for (const type of ["touch","pen","mouse"]) {
          const overflow = type!=="mouse";
          popup.style.maxHeight = overflow ? "132px" : "";
          opening.currentTime = 130;
          const box = copy.getBoundingClientRect();
          if (opacity(0)!==0 || (popup.scrollHeight>popup.clientHeight)!==overflow ||
              document.elementFromPoint(box.left+box.width/2,box.top+box.height/2)!==copy)
            throw Error("Missing transparent command target for "+type);
          send(copy,"pointerdown",copy,type);
          send(copy,"pointerup",copy,type);
          opening.currentTime = 280;
          if (opacity(0)!==1) throw Error("Delayed click preceded the reveal");
          if (click(copy) || log.length || !popup.matches(":popover-open"))
            throw Error("Failed to suppress "+type+" click after a press on invisible ink");
        }
        opening.currentTime = 223.5;
        const outline = getComputedStyle(popup).clipPath;
        if (!(opacity(0)>0 && opacity(0)<1 && Math.abs(opacity(1)-.52*opacity(0))<.01))
          throw Error("The reveal lost disabled command contrast");
        menu.close();
        const shell = root.querySelector(".gl-menu-return");
        const [closing] = shell.getAnimations();
        closing.pause();
        closing.currentTime = 0;
        if (getComputedStyle(shell).clipPath!==outline || Number(getComputedStyle(opener).opacity)!==0)
          throw Error("Menu dismissal jumped or exposed the opener");
        closing.currentTime = 32;
        const expected = 223.5*(1-closing.effect.getComputedTiming().progress);
        const resumed = reveal();
        if (!(expected>0 && expected<223.5) || Math.abs(resumed.currentTime-expected)>.5 || shell.isConnected)
          throw Error("Touch reopen restarted at the trigger");
        resumed.currentTime = 100;
        popup.dispatchEvent(new KeyboardEvent("keydown",{key:"ArrowDown",bubbles:true}));
        if (document.activeElement!==popup.firstElementChild) throw Error("Keyboard lost the first command");
        popup.focus();
        if (opacity(0)!==1 || Math.abs(opacity(1)-.52)>.01) throw Error("Commands stayed dim");
      }
      let [first,disabled,middle,last] = popup.querySelectorAll("button");
      if (getComputedStyle(popup).touchAction!=="pinch-zoom" || first.offsetHeight<44)
        throw Error("Missing direct touch menu geometry");
      const compact = matchMedia("(max-width: 520px)").matches;
      const rem = parseFloat(getComputedStyle(document.documentElement).fontSize);
      const width = Math.min(innerWidth-12,(compact ? 15.625 : 14)*rem);
      if (Math.abs(popup.getBoundingClientRect().width-width)>1 ||
          getComputedStyle(popup).borderTopLeftRadius!==(compact ? "32px" : "24px"))
        throw Error("Menu lost its compact or regular outline");
      for (const reason of ["outside","disabled","second","cancel","resize","translate","remount","restore"]) {
        send(first,"pointerdown",first);
        check(first);
        send(first,"pointermove",disabled);
        check();
        send(first,"pointermove",last);
        check(last);
        if (!popup.style.getPropertyValue("--gl-menu-contact")) throw Error("Contact light missed the row");
        if (reason==="second") send(last,"pointerdown",last,"touch",2);
        if (reason==="cancel") send(first,"pointercancel",last);
        if (reason==="resize") window.dispatchEvent(new Event("resize"));
        if (reason==="translate") popup.style.translate = "1px";
        if (reason==="remount") { last.remove(); popup.append(last); }
        if (reason==="restore") { last.disabled = true; last.disabled = false; await Promise.resolve(); }
        send(first,"pointerup",reason==="outside" ? null : reason==="disabled" ? disabled : last);
        popup.style.translate = "";
        click(first);
        check();
        if (log.length || popup.hasAttribute("data-gl-sliding") || popup.style.getPropertyValue("--gl-menu-contact"))
          throw Error("Failed menu cancellation "+reason);
      }
      // The ink stays put as a single pill moves. Reversing mid-flight
      // must not jump to the previous destination or delay activation.
      const centers = [middle,last].map(el=>el.getBoundingClientRect().top);
      send(middle,"pointerdown",middle);
      send(middle,"pointermove",last);
      check(last);
      if (!matchMedia("(prefers-reduced-motion: reduce)").matches) {
        const pill = getComputedStyle(popup,"::before");
        const shift = parseFloat(popup.style.getPropertyValue("--gl-menu-shift"));
        if (pill.content==="none" || pill.pointerEvents!=="none" || !(shift < -10) ||
            [middle,last].some((el,i)=>el.getBoundingClientRect().top!==centers[i]))
          throw Error("The moving menu pill jumped, intercepted input or moved its labels");
      }
      send(middle,"pointermove",middle);
      check(middle);
      send(middle,"pointermove",last);
      send(middle,"pointercancel",last);
      if (popup.hasAttribute("data-gl-glide") || popup.style.getPropertyValue("--gl-menu-shift") ||
          popup.style.getPropertyValue("--gl-menu-radius"))
        throw Error("The moving menu pill survived cancellation");
      send(first,"pointerdown",first);
      send(first,"pointermove",last);
      send(first,"pointermove",middle);
      check(middle);
      send(first,"pointerup",middle);
      [first,disabled,middle,last] = open();
      send(first,"pointerdown",first,"pen");
      send(first,"pointerup",last,"pen");
      // A keyboard activation followed by a pen drag keeps compact rows.
      opener.click();
      for (const anim of popup.getAnimations()) anim.finish();
      [first,disabled,middle,last] = popup.querySelectorAll("button");
      send(first,"pointerdown",first,"pen");
      send(first,"pointermove",middle,"pen");
      if (!matchMedia("(prefers-reduced-motion: reduce), (forced-colors: active)").matches &&
          getComputedStyle(popup,"::before").borderTopLeftRadius!==getComputedStyle(middle).borderTopLeftRadius)
        throw Error("Keyboard to pen handoff changed the menu highlight radius");
      send(first,"pointercancel",middle,"pen");
      menu.close();
      [first] = open();
      popup.style.maxHeight = "68px";
      for (let i=0;i<4;i++) await new Promise(requestAnimationFrame);
      if (popup.offsetHeight!==68 || popup.scrollHeight<=popup.clientHeight ||
          popup.hasAttribute("data-gl-slide") || getComputedStyle(popup).touchAction!=="auto")
        throw Error("A long menu cannot scroll");
      send(first,"pointerdown",first);
      check();
      send(first,"pointerup",first);
      click(first);
      menu.destroy();
      root.remove();
      return log;
    },src);
    assert.deepEqual(actions,["Move","Share","Copy"]);
  } finally {
    await style.evaluate(el => el.remove());
  }
}

// A toolbar or keyboard invocation must validate and run the same target,
// even if the host would return a different selection on its next read.
async function checkCommandContext(page,src) {
  await page.evaluate(async src => {
    const {mountCommands} = await import(src);
    const root = document.body.appendChild(document.createElement("div"));
    const bar = root.appendChild(document.createElement("div"));
    let reads = 0, approved, runs = 0;
    const item = {
      id:"pin",label:"Pin",shortcut:"Ctrl+P",
      enabled:value => { approved = value; return value.id === 1; },
      run:value => {
        if (value !== approved || value.id !== 1) throw Error("A command ran with an unchecked target");
        runs++;
      },
    };
    const commands = mountCommands(root,{bar,apple:false,context:() => ({id:++reads}),
      menus:[{label:"Edit",groups:[{id:"selection",items:[item]}]}]});
    const shortcut = (repeat = false) => !root.dispatchEvent(new KeyboardEvent("keydown",
      {key:"p",ctrlKey:true,repeat,bubbles:true,cancelable:true}));
    try {
      if (!commands.invoke("pin") || reads !== 1 || runs !== 1) throw Error("Invalid toolbar invocation");
      if (commands.invoke("pin") || reads !== 2 || runs !== 1) throw Error("Stale toolbar selection");
      reads = 0;
      if (!shortcut() || reads !== 1 || runs !== 2) throw Error("Invalid shortcut invocation");
      if (shortcut() || reads !== 2 || runs !== 2) throw Error("Disabled shortcut was consumed");
      reads = 0;
      if (!shortcut(true) || reads !== 1 || runs !== 2) throw Error("Shortcut repeat fired");
    } finally {
      commands.destroy();
      root.remove();
    }
    reads = 0;
    if (commands.enabled("pin") || commands.invoke("pin") || reads) throw Error("Unmounted command queried its host");
  },src);
}

// Install two independent command contexts. Detaching one must not steal
// shortcuts, select a stale provider or dismiss another host's presentation.
export async function checkActionConsumer(page,src) {
  await checkMenuSlides(page,src);
  await checkCommandContext(page,src);
  const result = await page.evaluate(async src => {
    const api = await import(src);
    // Direct module imports can expose a removed helper even if the
    // package entry no longer re-exports it.
    const extra = await import(new URL("./extra.mjs",new URL(src, document.baseURI)));
    if ("importFromDevices" in api || "importFromDevices" in extra) throw Error("Capture policy leaked into Web controls");
    if (api.mountMenuExtra !== extra.mountMenuExtra || api.toolbarDefault !== extra.toolbarDefault)
      throw Error("Direct and packaged toolbar controls diverged");
    const {mountCommands,placeCommandGroup,mountShareLink,mountSwipeActions} = api;
    const root = document.body.appendChild(document.createElement("div"));
    const bar = root.appendChild(document.createElement("div"));
    const target = root.appendChild(document.createElement("button"));
    const other = document.body.appendChild(document.createElement("button"));
    const actions = [];
    let source = {export:() => actions.push("stale")};
    const group = {id:"document",items:[
      {id:"export",label:"Export",enabled:() => !!source?.export,run:() => source.export()},
      {id:"archive",label:"Archive",enabled:() => false,run:() => actions.push("disabled")},
    ]};
    const before = {id:"before",items:[{id:"mark",label:"Mark",shortcut:"Ctrl+M",run:() => actions.push("mark")}]};
    const groups = placeCommandGroup([group],"document","before",before);
    const commands = mountCommands(root,{bar,menus:[{label:"File",groups}],apple:false,context:() => ({element:target})});
    const press = el => el.dispatchEvent(new KeyboardEvent("keydown",{key:"m",ctrlKey:true,bubbles:true,cancelable:true}));
    const scoped = [press(other),press(target)];
    // A desktop command list is fully available on the first paint.
    // Switch the same trigger to touch and check the flipped reveal.
    bar.style.cssText = "position:fixed;bottom:6px;right:6px";
    const popup = root.querySelector(".gl-command-popup");
    popup.style.cssText = "position:fixed;inset:auto;margin:0;width:220px;height:160px";
    commands.triggers[0].click();
    const desktop = popup.getBoundingClientRect();
    if (popup.getAnimations().length || document.activeElement !== popup ||
        !popup.contains(document.elementFromPoint(desktop.left+18,desktop.top+18)))
      throw Error("Desktop commands were masked on opening");
    commands.close();
    commands.triggers[0].dispatchEvent(new PointerEvent("pointerdown",
      {pointerType:"touch",isPrimary:true,bubbles:true}));
    commands.triggers[0].dispatchEvent(new MouseEvent("click",{detail:1,bubbles:true}));
    const [reveal] = popup.getAnimations();
    if (!matchMedia("(prefers-reduced-motion: reduce)").matches) {
      reveal.pause();
      reveal.currentTime = 0;
      const box = popup.getBoundingClientRect();
      const trigger = commands.triggers[0].getBoundingClientRect();
      if (Math.abs(box.bottom-trigger.bottom)>1 || Math.abs(box.right-trigger.right)>1)
        throw Error("The flipped menu lost its trigger corner");
      const hit = (x,y) => popup.contains(document.elementFromPoint(x,y));
      if (document.activeElement !== popup || !hit(box.right-12,box.bottom-10) ||
          hit(box.left+18,box.top+18)) throw new Error("Menu missed its opener after flipping");
      reveal.currentTime = 130;
      const soft = getComputedStyle(popup).filter;
      reveal.currentTime = 360;
      if (soft === getComputedStyle(popup).filter || !hit(box.left+18,box.top+18))
        throw new Error("Menu did not sharpen and expand to its far edge");
      commands.close();
      const shell = root.querySelector(".gl-menu-return");
      if (!shell?.inert || shell.childNodes.length || getComputedStyle(shell).pointerEvents!=="none" ||
          popup.childElementCount || popup.matches(":popover-open") ||
          commands.triggers[0].getAttribute("aria-expanded")!=="false")
        throw Error("Menu dismissal retained live commands");
      commands.triggers[0].click();
      if (shell.isConnected || popup.getAnimations().length)
        throw Error("Reopening by keyboard left a touch animation behind");
    } else if (reveal || !commands.triggers[0].hasAttribute("data-gl-menu-covered") ||
        !popup.matches(":popover-open") || getComputedStyle(popup).clipPath!=="none") {
      throw Error("Reduced motion must immediately replace the trigger with the open menu");
    }
    const rows = [...root.querySelectorAll('[role="menuitem"]')];
    const order = rows.map(el => el.getAttribute("aria-label"));
    if (!rows[2].disabled || commands.invoke("archive")) throw Error("Disabled command invoked");
    source = null;
    const stale = commands.invoke("export");
    // Replacing a provider must use the new handler. A provider lost as
    // focus returns to the owner must never run, even from a live row.
    source = {export:() => actions.push("export")};
    rows[1].click();
    commands.triggers[0].click();
    target.addEventListener("focus",() => { source = null; },{once:true});
    const revoked = commands.invoke("export");
    if (source || document.activeElement !== target) throw Error("Command did not restore its owner");
    commands.destroy();
    if (reveal && reveal.playState !== "idle") throw new Error("Detached menu kept animating");
    scoped.push(press(target));

    const swipe = mountSwipeActions(root,{button:target,activate:() => actions.push("tap"),
      leading:[{label:"Pin",color:"green",run:() => actions.push("pin")}]});
    swipe.reveal("leading");
    target.dispatchEvent(new KeyboardEvent("keydown",{key:"Enter",bubbles:true,cancelable:true}));
    swipe.destroy();

    const dialog = root.appendChild(document.createElement("dialog"));
    const results = [];
    let release;
    const request = new Promise(resolve => { release = resolve; });
    const link = mountShareLink(target,{dialog,item:() => ({text:"Keep & retry"}),
      share:() => { actions.push("choose"); return request; },
      copy:async () => { throw new DOMException("Denied","NotAllowedError"); },
      onResult:value => results.push(value)});
    target.click();
    dialog.querySelector("button:last-child").click();
    target.click();
    const locked = link.busy && !dialog.open;
    release();
    await request;
    target.click();
    dialog.querySelector("button:nth-child(2)").click();
    await Promise.resolve();
    const returned = document.activeElement === target;
    link.destroy();
    root.remove();
    other.remove();
    return {scoped,order,stale,revoked,actions,results,locked,returned};
  },src);
  assert.deepEqual(result,{scoped:[true,false,true],order:["Mark","Export","Archive"],
    stale:false,revoked:false,actions:["mark","export","pin","choose"],results:["HandedOff","Failed"],locked:true,returned:true});
  return result;
}
