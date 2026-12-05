import AppKit
import SwiftUI

@available(macOS 26.0, *)
private struct GlassSpecimen: View {
    let strength: UInt8

    private var label: some View {
        Text("Soundings")
            .font(.system(size: 20, weight: .semibold))
            .frame(maxWidth: .infinity, maxHeight: .infinity)
    }

    var body: some View {
        if strength == 100 {
            label.background { Capsule().fill(.thickMaterial).opacity(0.7) }
                .glassEffect(.regular, in: Capsule())
        } else {
            label.glassEffect(strength == 50 ? .regular : .clear, in: Capsule())
        }
    }
}

@MainActor
@_cdecl("probe_make_swiftui")
public func makeSwiftUIReference(_ strength: UInt8) -> UnsafeMutableRawPointer? {
    guard #available(macOS 26.0, *) else { return nil }
    let host = NSHostingView(rootView: GlassSpecimen(strength: strength))
    host.sizingOptions = []
    // The AppKit bridge takes ownership of this retained view.
    return Unmanaged.passRetained(host).toOpaque()
}
