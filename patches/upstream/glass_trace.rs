/// Probe-only hook. The drawable and command buffer are borrowed until the
/// callback returns. The final arguments are transaction mode and image X in pixels.
#[doc(hidden)]
pub static GLASS_PRESENTATION_TRACE: std::sync::OnceLock<
    unsafe extern "C" fn(*mut std::ffi::c_void, *mut std::ffi::c_void, bool, f32),
> = std::sync::OnceLock::new();

/// Probe-only reporting of drawable acquisition time and pacing configuration.
#[doc(hidden)]
pub static GLASS_DRAWABLE_WAIT_TRACE: std::sync::OnceLock<unsafe extern "C" fn(f64, bool)> =
    std::sync::OnceLock::new();

/// Single-window probe. Null marks opening, empty clears the synchronous draw scope.
/// The static branch name, exact scheduler elapsed nanoseconds and input flag
/// describe the decision, independent of how long drawable acquisition takes.
#[doc(hidden)]
pub static GLASS_SCHEDULE_TRACE: std::sync::OnceLock<
    unsafe extern "C" fn(*const std::ffi::c_char, u64, bool),
> = std::sync::OnceLock::new();

/// Probe-only report of a presentation handler requested by the scheduler.
#[doc(hidden)]
pub static GLASS_RECEIPT_TRACE: std::sync::OnceLock<unsafe extern "C" fn(bool)> =
    std::sync::OnceLock::new();

/// Snapshot statistics for the probe, delivered on the rendering thread
/// before its presentation callback. Counts lenses, copies and source pixels.
#[doc(hidden)]
pub static GLASS_BACKDROP_TRACE: std::sync::OnceLock<unsafe extern "C" fn(u32, u32, u64)> =
    std::sync::OnceLock::new();

/// Optional decision for speculative repeats in the single-window measurement probe.
#[doc(hidden)]
pub static GLASS_REPEAT_FILTER: std::sync::OnceLock<unsafe extern "C" fn() -> bool> =
    std::sync::OnceLock::new();

/// Native CADisplayLink lifecycle events. Replacing a link retires it before creating the next.
pub static GLASS_DISPLAY_LINK_TRACE: std::sync::OnceLock<unsafe extern "C" fn(u8)> =
    std::sync::OnceLock::new();
