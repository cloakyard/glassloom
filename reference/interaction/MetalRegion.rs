// Feed production planning the same lens records as MetalReplay.m.
#[path = "../../.deps/gpui/src/platform/mac/glass_region.rs"]
mod glass_region;

// Previous implementation, used for the single-copy-per-quad control.
#[unsafe(no_mangle)]
pub extern "C" fn plan_region(w: u32, h: u32, p: &[f32; 28], result: &mut [u32; 4]) {
    let q = glass_region::Lens::from(p);
    *result = if q.flags & 3 == 3 {
        [0, 0, w, h]
    } else {
        glass_region::region([w, h], q.bounds, q.scale, q.bend, q.frost)
    };
}

/// # Safety
/// Supply count packed lens records and space for count output records.
/// Each record gives the lens index, pass size, texture, blit and level count.
#[unsafe(no_mangle)]
pub unsafe extern "C" fn plan_passes(
    w: u32,
    h: u32,
    input: *const [f32; 28],
    count: usize,
    output: *mut [u32; 11],
) {
    let lenses = unsafe { std::slice::from_raw_parts(input, count) };
    let mut records = unsafe { std::slice::from_raw_parts_mut(output, count) }.iter_mut();
    for (window, chunk) in lenses.chunks(glass_region::WINDOW).enumerate() {
        for pass in glass_region::plan([w, h], chunk.iter().map(glass_region::Lens::from)) {
            let [x, y, width, height] = pass.copy;
            let [left, top, cols, rows] = pass.blit;
            for i in pass.indices() {
                let index = (window * glass_region::WINDOW + i) as u32;
                *records.next().unwrap() = [
                    index,
                    pass.mask.count_ones(),
                    x,
                    y,
                    width,
                    height,
                    left,
                    top,
                    cols,
                    rows,
                    pass.mip_levels,
                ];
            }
        }
    }
}
