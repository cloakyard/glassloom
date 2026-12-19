import assert from "node:assert/strict";

export async function checkAnimationConsumer(page, moduleURL) {
  return await page.evaluate(async src => {
    const {createAsyncImage, createKeyframes, createMeshGradient, createTimeline} = await import(src);
    const check = (condition, message) => { if (!condition) throw new Error(message); };

    // A producer can ignore AbortSignal and resolve after a replacement.
    // Neither that completion nor a failed refresh may replace the good image.
    const phases = [];
    const loader = createAsyncImage(state => phases.push(state.phase));
    const canvas = document.createElement("canvas");
    canvas.width = canvas.height = 1;
    const good = await new Promise(resolve => canvas.toBlob(resolve));
    let resolveSlow;
    const slow = loader.load("late", () => new Promise(resolve => { resolveSlow = resolve; }));
    check(!await loader.refresh("blocked", good), "Two refreshes started");
    check(await loader.load("winner", good), "The new request failed");
    const retained = loader.state.image;
    resolveSlow(good);
    check(!await slow, "Old completion was accepted");
    check(!await loader.refresh("broken", new Blob(["invalid"])), "Invalid image decoded");
    check(loader.state.key === "winner" && loader.state.image === retained, "Current image was lost");
    // Revoking a file must forget the last good image even inside the
    // abort listener. A late producer cannot replace the next document.
    let atAbort, finish;
    const old = loader.load("private", signal => new Promise(resolve => {
      finish = resolve;
      signal.addEventListener("abort", () => atAbort = loader.state, {once:true});
    }));
    loader.clear();
    loader.clear();
    check(atAbort?.phase === "empty" && !atAbort.image && !atAbort.key && !atAbort.error,
      "The aborted request could still see the old file");
    check(await loader.load("next", good), "The next file failed");
    finish(good);
    check(!await old && loader.state.key === "next" && loader.state.image !== retained,
      "A late decode replaced the new file");
    loader.destroy();
    check(!loader.state.image && !await loader.load("late", good), "Destroyed loader retained an image");

    const track = createKeyframes([0,10], [
      {to: [10,0], duration: 100, curve: "linear"}, {to: [20,30], duration: 50, curve: "hold"},
    ]);
    const back = track.retarget(45, {to: [0,10], duration: 100});
    const frames = [];
    const clock = createTimeline({duration: track.duration, render: frame => frames.push(frame.elapsed)});
    clock.seek(45);
    clock.setReduced(true);
    clock.play();
    clock.seek(125);
    clock.destroy();

    const mesh = createMeshGradient(2, 2, [[0xff0000,0],0x0000ff,0x0000ff,0x0000ff]);
    const fragment = mesh(11,13,[[0,0],[1,0],[0,1],[1,1]]);
    for (let i = 0; i < fragment.data.length; i += 4) {
      const [r,g,b,a] = fragment.data.subarray(i, i+4);
      check(!r && !g && b === 255 && a > 0, "Transparent corner contaminated a blue patch");
    }
    return {phases, reversedFrom: back.sample(0), automaticEnd: frames.at(-2), manual: track.sample(frames.at(-1))};
  }, moduleURL).then(result => {
    assert.deepEqual(result.phases, ["loading", "loading", "ready", "loading", "failed", "loading", "empty", "loading", "ready"]);
    assert.deepEqual(result.reversedFrom, [4.5,5.5]);
    assert.equal(result.automaticEnd, 150);
    assert.deepEqual(result.manual, [10,0]);
    return result;
  });
}
