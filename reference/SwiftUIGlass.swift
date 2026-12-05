import AppKit
import SwiftUI

@available(macOS 26.0, *)
private struct GlassSpecimen: View {
    let regular: Bool

    var body: some View {
        Text("Soundings")
            .font(.system(size: 20, weight: .semibold))
            .frame(maxWidth: .infinity, maxHeight: .infinity)
            .glassEffect(regular ? .regular : .clear, in: Capsule())
    }
}

@MainActor
@_cdecl("probe_make_swiftui")
public func makeSwiftUIReference(_ regular: Bool) -> UnsafeMutableRawPointer? {
    guard #available(macOS 26.0, *) else { return nil }
    let host = NSHostingView(rootView: GlassSpecimen(regular: regular))
    host.sizingOptions = []
    // The AppKit bridge takes ownership of this retained view.
    return Unmanaged.passRetained(host).toOpaque()
}
