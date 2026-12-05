fn main() {
    println!("cargo:rustc-check-cfg=cfg(gpui_accesskit)");
    if std::env::var("CARGO_CFG_TARGET_OS").as_deref() == Ok("macos") {
        println!("cargo:rerun-if-changed=src/button_access.m");
        cc::Build::new()
            .file("src/button_access.m")
            .flag("-fobjc-arc")
            .compile("glass_button_access");
        println!("cargo:rustc-link-lib=framework=AppKit");
    }
}
