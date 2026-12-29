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

// The replay uses one renderer on the calling thread. Preserve its last
// plan across images so poisoned-background tests also exercise cache hits.
thread_local! {
    static PLANS: std::cell::RefCell<glass_region::PlanCache> = Default::default();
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
    trim_groups: bool,
) {
    let lenses = unsafe { std::slice::from_raw_parts(input, count) };
    let mut records = unsafe { std::slice::from_raw_parts_mut(output, count) }.iter_mut();
    PLANS.with_borrow_mut(|plans| {
        for (window, chunk) in lenses.chunks(glass_region::WINDOW).enumerate() {
            let lenses = chunk.iter().map(|p| {
                let circular = (trim_groups || p[15] == 1.)
                    && glass_region::circular_profile(
                        p[19] as u8,
                        p[15] as u8,
                        p[14],
                        p[13],
                        [p[16], p[17], p[18]],
                    );
                (glass_region::Lens::from(p), circular)
            });
            for pass in plans.prepare([w, h], lenses) {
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
    });
}

#[path = "../../.deps/gpui/src/platform/mac/glass_upload.rs"]
mod glass_upload;

type Quad = [std::mem::MaybeUninit<u8>; 224];

/// # Safety
/// Supply a window of 32 scene.h quads and a disjoint, writable Metal
/// buffer of capacity bytes. Padding inside Quad need not be initialized.
#[unsafe(no_mangle)]
pub unsafe extern "C" fn upload_quads(
    source: *const Quad,
    mask: u32,
    buffer: *mut u8,
    offset: usize,
    capacity: usize,
) -> usize {
    let window = unsafe { std::slice::from_raw_parts(source, 32) };
    glass_upload::upload(window, Some(mask), offset, capacity, |at, run| unsafe {
        std::ptr::copy_nonoverlapping(
            run.as_ptr().cast::<u8>(),
            buffer.add(at),
            std::mem::size_of_val(run),
        );
    })
    .map_or(0, |(_, end)| end)
}
