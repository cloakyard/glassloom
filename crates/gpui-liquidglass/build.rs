fn main() {
    println!("cargo:rustc-check-cfg=cfg(gpui_accesskit)");
    if std::env::var("CARGO_CFG_TARGET_OS").as_deref() == Ok("macos") {
        println!("cargo:rerun-if-changed=src/button_access.m");
        println!("cargo:rerun-if-changed=src/picker_access.m");
        println!("cargo:rerun-if-changed=src/frame.m");
        cc::Build::new()
            .file("src/frame.m")
            .file("src/button_access.m")
            .file("src/picker_access.m")
            .flag("-fobjc-arc")
            .compile("glass_button_access");
        println!("cargo:rustc-link-lib=framework=AppKit");
    }
}
