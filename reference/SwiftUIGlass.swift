import AppKit
import SwiftUI

@MainActor private var capturedTransparency: Int32 = -1

@MainActor
@_cdecl("probe_swiftui_reduced_transparency")
public func swiftUITransparency() -> Int32 { capturedTransparency }

@MainActor private var capturedContrast: Int32 = -1

@MainActor
@_cdecl("probe_swiftui_contrast")
public func swiftUIContrast() -> Int32 { capturedContrast }

@available(macOS 26.0, *)
private struct GlassSpecimen: View {
    let strength: UInt8
    @Environment(\.accessibilityReduceTransparency) private var reducedTransparency
    @Environment(\.colorSchemeContrast) private var contrast

    private var label: some View {
        Text("Soundings")
            .font(.system(size: 20, weight: .semibold))
            .frame(maxWidth: .infinity, maxHeight: .infinity)
    }

    @ViewBuilder private var material: some View {
        if strength == 100 {
            label.background { Capsule().fill(.thickMaterial).opacity(0.7) }
                .glassEffect(.regular, in: Capsule())
        } else {
            label.glassEffect(strength == 50 ? .regular : .clear, in: Capsule())
        }
    }

    var body: some View {
        material.onChange(of: contrast, initial: true) { _, current in
            capturedContrast = current == .increased ? 1 : 0
        }.onChange(of: reducedTransparency, initial: true) { _, current in
            capturedTransparency = current ? 1 : 0
        }
    }
}

@MainActor
@_cdecl("probe_make_swiftui")
public func makeSwiftUIReference(_ strength: UInt8) -> UnsafeMutableRawPointer? {
    guard #available(macOS 26.0, *) else { return nil }
    capturedContrast = -1
    capturedTransparency = -1
    let host = NSHostingView(rootView: GlassSpecimen(strength: strength))
    host.sizingOptions = []
    // The AppKit bridge takes ownership of this retained view.
    return Unmanaged.passRetained(host).toOpaque()
}
