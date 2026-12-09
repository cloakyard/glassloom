fn main() {
    println!("cargo:rustc-check-cfg=cfg(gpui_accesskit)");
    if std::env::var("CARGO_CFG_TARGET_OS").as_deref() == Ok("macos") {
        println!("cargo:rerun-if-changed=src/button_access.m");
        println!("cargo:rerun-if-changed=src/picker_access.m");
        println!("cargo:rerun-if-changed=src/frame.m");
        println!("cargo:rerun-if-changed=src/indicators.m");
        println!("cargo:rerun-if-changed=src/slider_access.m");
        println!("cargo:rerun-if-changed=src/toolbar_titlebar.m");
        cc::Build::new()
            .file("src/slider_access.m")
            .file("src/toolbar_titlebar.m")
            .file("src/frame.m")
            .file("src/indicators.m")
            .file("src/button_access.m")
            .file("src/picker_access.m")
            .flag("-fobjc-arc")
            .compile("glass_button_access");
        println!("cargo:rustc-link-lib=framework=AppKit");
        println!("cargo:rustc-link-lib=framework=QuartzCore");
    }
}
