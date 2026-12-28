(() => {
  const root = document.querySelector("#coast"), bar = root.querySelector(".bar");
  let edges;
  for (const type of ["pointerdown","pointerup","pointercancel","focusin","focusout","click"]) {
    document.addEventListener(type,e=>{
      if (type==="pointerdown" && Math.abs(e.clientY-540)<2) edges=[];
      if (!edges) return;
      edges.push([type,e.timeStamp,e.clientX,e.clientY,e.target.id||e.target.tagName,bar.dataset.glTabSearch]);
      if (type==="pointerup" && edges.filter(row=>row[0]==="pointerup").length===2) {
        setTimeout(()=>{
          window.webkit.messageHandlers.turn.postMessage(JSON.stringify({
            edges,stage:bar.dataset.glTabSearch,focus:document.activeElement.id,
            tab:root.querySelector('[role=tab][aria-selected=true]')?.id,renderer:root.dataset.renderer
          }));
          edges=undefined;
        },750);
      }
    },{capture:true,passive:true});
  }
})();
