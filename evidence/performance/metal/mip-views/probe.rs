#![allow(dead_code, unexpected_cfgs)]
use metal::{
    MTLPixelFormat, NSRange,
    foreign_types::{ForeignType, ForeignTypeRef},
};
use objc::{msg_send, sel, sel_impl};
use std::{cell::RefCell, ffi::c_void};
mod glass_region;

// MODULES

#[unsafe(no_mangle)]
pub unsafe extern "C" fn snapshot(
    revised: bool,
    texture: *mut metal::MTLTexture,
    cb: *mut metal::MTLCommandBuffer,
    words: *const [u32; 11],
) -> *mut c_void {
    let src = unsafe { metal::TextureRef::from_ptr(texture) };
    let commands = unsafe { metal::CommandBufferRef::from_ptr(cb) };
    let [_, x, y, w, h, l, t, c, r, levels, _] = unsafe { *words };
    let pass = glass_region::Pass {
        copy: [x, y, w, h],
        blit: [l, t, c, r],
        mask: 0,
        mip_levels: levels,
    };
    let viewport = [src.width() as u32, src.height() as u32];
    if revised {
        after::take(src, commands, viewport, &pass)
    } else {
        before::take(src, commands, viewport, &pass)
    }
}
