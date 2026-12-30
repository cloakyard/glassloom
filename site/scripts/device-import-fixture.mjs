// A host-owned camera command group. The application supplies a source with
// open(): Promise<MediaStream>. Only the test runner can connect a source.
export function mountImport(root, {mountCommands}) {
  const bar=root.querySelector("nav"), video=root.querySelector("video");
  const picture=root.querySelector("canvas"), status=root.querySelector("output");
  let source, pending, imports=0;
  const stop=stream=>stream?.getTracks().forEach(track=>track.stop());
  function finish(message,restore=true) {
    const request=pending;
    pending=null;
    if (request?.frame!=null) video.cancelVideoFrameCallback(request.frame);
    video.srcObject=null;
    stop(request?.stream);
    status.textContent=message;
    commands.close(restore);
  }
  function leave() {
    // A cached document can outlive the visible app. Drop the stream
    // and invalidate any permission result before navigation completes.
    if (pending) finish("Cancelled",false);
    else commands.close(false);
  }
  function cancel() {
    if (pending) finish("Cancelled");
  }
  async function start() {
    const request=pending={};
    status.textContent="Opening";
    try {
      const stream=await source.open();
      // The command may have been cancelled, replaced or unmounted while
      // the camera was waiting for the permission result.
      if (pending!==request) return stop(stream);
      request.stream=stream;
      const [track]=stream.getVideoTracks();
      if (track?.readyState!=="live") return finish("Unavailable");
      track.addEventListener("ended",()=>{
        if (pending===request) finish("Unavailable");
      },{once:true});
      video.srcObject=stream;
      await video.play();
      if (pending!==request) return;
      request.frame=video.requestVideoFrameCallback(()=>{
        if (pending!==request) return;
        request.ready=true;
        status.textContent="Preview";
        commands.close();
      });
    } catch(error) {
      if (pending!==request) return;
      finish(error.name==="NotAllowedError"?"Denied":"Unavailable");
    }
  }
  function save() {
    let result="Unavailable";
    try {
      picture.width=video.videoWidth;
      picture.height=video.videoHeight;
      picture.getContext("2d").drawImage(video,0,0);
      imports++;
      result="Imported";
    } finally {finish(result)}
  }
  const items=[
    {id:"photo",label:"Take Photo",enabled:()=>!!source && !pending,run:start},
    {id:"save",label:"Use Photo",enabled:()=>!!pending?.ready &&
      pending.stream.getVideoTracks()[0]?.readyState==="live",run:save},
    {id:"cancel",label:"Cancel",enabled:()=>!!pending,run:cancel},
  ];
  const commands=mountCommands(root,{bar,menus:[{label:"Capture",groups:[{id:"devices",items}]}],
    context:()=>({element:commands.triggers[0]})});
  const view=root.ownerDocument.defaultView;
  view.addEventListener("pagehide",leave);
  return {
    commands,
    get imports() { return imports; },
    connect(next) {
      if (source===next) return;
      source=next;
      if (pending) finish("Unavailable");
      else commands.close();
    },
    destroy() {
      view.removeEventListener("pagehide",leave);
      source=null;
      cancel();
      commands.destroy();
    },
  };
}
