// Diagnostic only. This records when JS first learns that the commands
// finished. It includes scheduling and IPC and cannot time the GPU alone.
function observeCompletion(cycle, context) {
  const done = () => { cycle.observed = performance.now(); };
  if (cycle.backend === "WebGPU") {
    context.onSubmittedWorkDone().then(done, () => { cycle.fault = "device"; });
    return;
  }
  // Insert one fence per contact edge after the synchronous pass. Let
  // WebKit submit naturally. Never flush or block the page for a result.
  const fence = context.fenceSync(context.SYNC_GPU_COMMANDS_COMPLETE, 0);
  if (!fence) { cycle.fault = "fence"; return; }
  cycle.polls = 0;
  setTimeout(function poll() {
    cycle.polls++;
    const state = context.clientWaitSync(fence, 0, 0);
    if (state === context.TIMEOUT_EXPIRED && performance.now() - cycle.last < 500) {
      setTimeout(poll, 1);
      return;
    }
    if (state === context.ALREADY_SIGNALED || state === context.CONDITION_SATISFIED) done();
    else cycle.fault = state === context.TIMEOUT_EXPIRED ? "timeout" : "wait";
    context.deleteSync(fence);
  }, 0);
}
