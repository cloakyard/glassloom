// Loaded only in the disposable diagnostic page. Keep signal IDs, never
// references to the signals or option dictionaries, in the captured log.
export function watchReleases() {
  const log=[], ids=new WeakMap(), wrappers=new WeakMap();
  let next=0;
  const stamp=()=>Math.round(performance.now());
  function id(signal) {
    if (!signal) return null;
    if (!ids.has(signal)) ids.set(signal,++next);
    return ids.get(signal);
  }
  const describe=node=>node===window?"window":node===document?"document":
    node?.closest?.("button")?.textContent || node?.localName || "root";
  const combine=AbortSignal.any;
  AbortSignal.any=function(signals) {
    const value=combine.call(this,signals);
    log.push(["any",stamp(),id(value),...signals.map(id)]);
    return value;
  };
  const abort=AbortController.prototype.abort;
  AbortController.prototype.abort=function(...args) {
    const key=ids.get(this.signal);
    if (key) log.push(["abort",stamp(),key]);
    return abort.apply(this,args);
  };
  const prevent=Event.prototype.preventDefault;
  Event.prototype.preventDefault=function() {
    if (this.type!=="touchend") return prevent.call(this);
    const before=this.defaultPrevented;
    prevent.call(this);
    const stack=new Error().stack.replaceAll(location.origin,"");
    log.push(["prevent",stamp(),describe(this.currentTarget),before,this.defaultPrevented,stack]);
  };
  const add=EventTarget.prototype.addEventListener;
  const remove=EventTarget.prototype.removeEventListener;
  function wrap(listener,key) {
    return function(event) {
      log.push(["dispatch",stamp(),key,event.defaultPrevented,event.eventPhase]);
      return listener.call(this,event);
    };
  }
  EventTarget.prototype.addEventListener=function(type,listener,options) {
    if ((type==="touchstart" || type==="touchend") && typeof listener==="function") {
      const capture=typeof options==="boolean" ? options : !!options?.capture;
      const key=++next;
      log.push(["listen",stamp(),key,type,describe(this),capture,options?.passive??null,id(options?.signal)]);
      const wrapped=wrap(listener,key);
      wrappers.set(listener,wrapped);
      listener=wrapped;
    }
    return add.call(this,type,listener,options);
  };
  EventTarget.prototype.removeEventListener=function(type,listener,options) {
    if (type==="touchstart" || type==="touchend") listener=wrappers.get(listener)??listener;
    return remove.call(this,type,listener,options);
  };
  for (const capture of [true,false]) add.call(window,"touchend",event=>{
    log.push([capture?"capture":"bubble",stamp(),Math.round(event.timeStamp),event.defaultPrevented,
      event.cancelable,event.changedTouches[0]?.identifier]);
  },{capture,passive:true});
  return log;
}
