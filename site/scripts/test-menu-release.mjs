// Replay a WKWebView touchend delivered after signal abort. Save just the
// registered function so delivery order is deterministic on every engine.
import assert from "node:assert/strict";
import {readdir} from "node:fs/promises";
import {join,resolve} from "node:path";
import {pathToFileURL} from "node:url";

let moduleURL=new URL("../../ports/web/contact.mjs",import.meta.url);
if (process.env.GLASSLOOM_WEB_PACKAGE) {
  const folder=resolve(process.env.GLASSLOOM_WEB_PACKAGE);
  const modules=(await readdir(folder)).filter(name=>/^glassloom-[a-f0-9]{16}$/.test(name));
  assert.equal(modules.length,1,"Expected a single packaged Web module");
  moduleURL=pathToFileURL(join(folder,modules[0],"contact.mjs"));
}
const {claimTouch}=await import(moduleURL);

function contact(detached=false) {
  const lifetime=new AbortController(), menu=new AbortController();
  const target=new EventTarget();
  let release;
  target.addEventListener=(type,fn,options)=>{
    if (type==="touchend") release=fn;
    EventTarget.prototype.addEventListener.call(target,type,fn,options);
  };
  const guard=claimTouch({pointerType:"touch",target},lifetime.signal,detached?undefined:menu.signal);
  function send(type="touchend",id=71,late=false) {
    const event=new Event(type,{cancelable:true});
    event.changedTouches=[{identifier:id}];
    if (late) release.call(target,event);
    else target.dispatchEvent(event);
    return event.defaultPrevented;
  }
  send("touchstart");
  assert.equal(typeof release,"function");
  // Pointerup ends this lifetime before a matching touchend, even on drags.
  lifetime.abort();
  return {guard,menu,send,late:()=>send("touchend",71,true)};
}

const tap=contact();
tap.guard.abort();
assert.equal(tap.late(),false,"a disarmed tap must retain the browser click path");
const removed=contact();
removed.menu.abort();
assert.equal(removed.late(),false,"a destroyed menu cannot consume the next touch");
const cancel=contact();
assert.equal(cancel.send("touchcancel"),false);
assert.equal(cancel.guard.signal.aborted,true);
assert.equal(cancel.late(),false,"a cancelled contact cannot claim a late release");
for (const detached of [false,true]) {
  const drag=contact(detached);
  assert.equal(drag.send("touchend",72),false,"ignore a different finger");
  assert.equal(drag.send(),true,"a drag still consumes the owning finger's release");
  assert.equal(drag.late(),false,"consume that release only once");
}
console.log("Verified late tap, menu teardown, touch cancellation and owned drag releases");
