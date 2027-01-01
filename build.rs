fn main() {
    println!("cargo:rustc-cfg=gpui_accesskit");
    println!("cargo:rustc-check-cfg=cfg(gpui_accesskit)");
    if std::env::var("CARGO_CFG_TARGET_OS").as_deref() == Ok("macos") {
        if std::env::var_os("CARGO_FEATURE_PRESENTATION_TRACE").is_some() {
            println!("cargo:rerun-if-changed=reference/FrameTrace.m");
            println!("cargo:rerun-if-changed=reference/WindowStream.inc");
            cc::Build::new()
                .file("reference/FrameTrace.m")
                .flag("-fobjc-arc")
                .flag("-fblocks")
                .compile("frame_trace");
        }
        println!("cargo:rerun-if-changed=reference/ToolbarProbe.m");
        println!("cargo:rerun-if-changed=reference/OutlineProbe.m");
        println!("cargo:rerun-if-changed=reference/appkit.m");
        println!("cargo:rerun-if-changed=reference/interaction/DirectTouch.m");
        println!("cargo:rerun-if-changed=reference/interaction/ControlContact.h");
        cc::Build::new()
            .file("reference/appkit.m")
            .define("GLASSLOOM_CONTROL_PROBE", None)
            .file("reference/interaction/DirectTouch.m")
            .file("reference/OutlineProbe.m")
            .file("reference/ToolbarProbe.m")
            .flag("-fobjc-arc")
            .flag("-fblocks")
            .compile("appkit_probe");
        println!("cargo:rerun-if-changed=reference/SwiftUIGlass.swift");
        println!("cargo:rerun-if-changed=reference/groups/GroupMotion.swift");
        for file in [
            "GroupAX",
            "ControlRecording",
            "ControlTracking",
            "ShapeMotion",
            "ScrollGlassReplay",
            "NestedScrollReplay",
            "ButtonReplay",
            "PickerReplay",
            "SliderReplay",
            "ActivityReplay",
            "IndicatorsReplay",
            "StepperReplay",
            "CheckboxReplay",
            "SwitchReplay",
            "MenuReplay",
            "SheetReplay",
        ] {
            println!("cargo:rerun-if-changed=reference/interaction/{file}.swift");
        }
        let out = std::path::PathBuf::from(std::env::var_os("OUT_DIR").unwrap());
        let arch = match std::env::var("CARGO_CFG_TARGET_ARCH").unwrap().as_str() {
            "aarch64" => "arm64",
            "x86_64" => "x86_64",
            other => panic!("unsupported macOS architecture {other}"),
        };
        let compiler = std::process::Command::new("xcrun")
            .args(["--find", "swiftc"])
            .output()
            .unwrap();
        assert!(compiler.status.success(), "Xcode Swift compiler required");
        let compiler = std::path::Path::new(std::str::from_utf8(&compiler.stdout).unwrap().trim());
        let built = std::process::Command::new("xcrun")
            .args(["--sdk", "macosx", "swiftc"])
            .args([
                "-parse-as-library",
                "-import-objc-header",
                "reference/interaction/ControlContact.h",
                "-O",
                "-target",
                &format!("{arch}-apple-macosx13.0"),
                "-emit-library",
                "-static",
                "reference/SwiftUIGlass.swift",
                "reference/interaction/GroupAX.swift",
                "reference/interaction/ControlRecording.swift",
                "reference/interaction/ControlTracking.swift",
                "reference/interaction/ShapeMotion.swift",
                "reference/interaction/ScrollGlassReplay.swift",
                "reference/interaction/NestedScrollReplay.swift",
                "reference/interaction/ButtonReplay.swift",
                "reference/interaction/PickerReplay.swift",
                "reference/interaction/SliderReplay.swift",
                "reference/interaction/ActivityReplay.swift",
                "reference/interaction/IndicatorsReplay.swift",
                "reference/interaction/StepperReplay.swift",
                "reference/interaction/CheckboxReplay.swift",
                "reference/interaction/SwitchReplay.swift",
                "reference/interaction/MenuReplay.swift",
                "reference/interaction/SheetReplay.swift",
                "reference/groups/GroupMotion.swift",
                "-o",
            ])
            .arg(out.join("libswiftui_probe.a"))
            .status()
            .unwrap();
        assert!(built.success(), "building the SwiftUI reference");
        let runtime = compiler.parent().unwrap().join("../lib/swift/macosx");
        println!("cargo:rustc-link-search=native={}", runtime.display());
        println!("cargo:rustc-link-search=native=/usr/lib/swift");
        println!("cargo:rustc-link-arg=-Wl,-rpath,/usr/lib/swift");
        println!("cargo:rustc-link-lib=static=swiftui_probe");
        for framework in [
            "AppKit",
            "SwiftUI",
            "ScreenCaptureKit",
            "CoreMedia",
            "CoreVideo",
        ] {
            println!("cargo:rustc-link-lib=framework={framework}");
        }
    }
}
