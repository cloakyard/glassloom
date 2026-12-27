// A form reset doesn't emit input or change. Even if the default and
// preview agree, the completed edit must not overwrite the reset.
export async function checkSliderReset(page,src) {
  await page.evaluate(async src=>{
    const {mountTouchSlider,mountMediaSlider} = await import(src);
    for (const [name,mount] of [["range",mountTouchSlider],["media",mountMediaSlider]]) {
      for (const mode of ["before","end","different","prevent","queued","vetoQueued"]) {
        const queued = mode==="queued" || mode==="vetoQueued";
        const veto = mode==="prevent" || mode==="vetoQueued";
        for (const finish of queued ? ["key"] : ["pointerup","pointercancel","key"]) {
          const form = document.body.appendChild(document.createElement("form"));
          form.style.cssText = "position:fixed;top:0;left:0;width:240px;direction:ltr";
          const initial = mode==="different" ? 30 : 100;
          form.innerHTML = '<div><input type="range" value="'+initial+'" style="width:240px"></div>';
          const field = form.querySelector("input"), events = [];
          field.value = 50;
          field.oninput = ()=>events.push("input"+field.value);
          field.onchange = ()=>events.push("change"+field.value);
          function reset() {
            // Register late so the reset observer sees the event before its veto.
            if (veto) form.onreset = event=>event.preventDefault();
            form.reset();
          }
          let first = true;
          const slider = mount(field,{onCancel:()=>events.push("cancel"),onEnd() {
            events.push("end");
            if (first && !queued && mode!=="before") reset();
            first = false;
          }});
          function send(type,at) {
            const b = field.getBoundingClientRect();
            field.dispatchEvent(new PointerEvent(type,{bubbles:true,cancelable:true,
              pointerType:"touch",pointerId:23,isPrimary:true,
              clientX:b.left+b.width*at,clientY:b.top+b.height/2}));
          }
          function check(value,expected) {
            if (field.valueAsNumber!==value || events.join(" ")!==expected)
              throw Error(name+" "+mode+" "+finish+": "+field.value+" "+events.join(" "));
            events.length = 0;
          }
          try {
            send("pointerdown",.5);
            send("pointermove",.99);
            if (mode==="before") reset();
            if (finish==="key") {
              // At the limit no native change is due. Let the fallback task run.
              const key = new KeyboardEvent("keydown",{key:"End",bubbles:true,cancelable:true});
              field.dispatchEvent(key);
              if (key.defaultPrevented!==(mode==="end" || mode==="different"))
                throw Error(name+" "+mode+" keyboard handoff");
              if (queued) reset();
              await new Promise(resolve=>setTimeout(resolve,0));
              send("pointerup",.99);
            } else send(finish,.99);
            if (!veto) check(initial,"input100 end");
            else if (finish==="pointercancel") check(50,"input100 end input50 cancel");
            else check(100,"input100 end change100");

            // A new grip, including reuse of the pointer ID, commits normally.
            slider.setValue(50);
            send("pointerdown",.5);
            send("pointermove",.01);
            send("pointerup",.01);
            check(0,"input0 end change0");
          } finally {
            slider.destroy();
            form.remove();
          }
        }
      }
    }
  },src);
}
