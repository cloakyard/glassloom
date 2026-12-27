use std::ffi::{CStr, c_void};

unsafe extern "C" {
    fn CFStringCreateWithCString(
        allocator: *const c_void,
        data: *const i8,
        encoding: u32,
    ) -> *const c_void;
    fn CFRelease(value: *const c_void);
    fn GLControlContact(phase: *const c_void, x: f64, y: f64, finger: i32);
}

pub fn contact(phase: &CStr, x: f64, y: f64) {
    // Core Foundation UTF-8 strings bridge to NSString in the synchronous
    // AppKit responder. The foreground executor owns the active window.
    unsafe {
        let name = CFStringCreateWithCString(std::ptr::null(), phase.as_ptr(), 0x08000100);
        assert!(!name.is_null());
        GLControlContact(name, x, y, 1);
        CFRelease(name);
    }
}

pub fn tap(x: f64, y: f64) {
    contact(c"down", x, y);
    contact(c"up", x, y);
}
