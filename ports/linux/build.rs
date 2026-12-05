fn main() {
    // This port pins a GPUI revision with native AccessKit element support.
    println!("cargo:rustc-check-cfg=cfg(gpui_accesskit)");
    println!("cargo:rustc-cfg=gpui_accesskit");
}
