import SwiftUI

// Two independent native menus at the dimensions of the compact Web test.
@main struct MenuPair: App {
    @State private var outcome = "None"
    private let bottom = ProcessInfo.processInfo.arguments.contains("-bottom")
    private let mirrored = ProcessInfo.processInfo.arguments.contains("-mirror")

    private func opener(_ label: String) -> some View {
        Menu {
            Button("Apply " + label) { outcome = label }
        } label: {
            Text(label)
                .frame(width: 138, height: 46)
                .glassEffect(.regular.interactive())
        }
        .buttonStyle(.plain)
        .accessibilityIdentifier("pair-" + label)
    }

    var body: some Scene {
        WindowGroup {
            ZStack {
                Text("Ran " + outcome).accessibilityIdentifier("result")
                HStack(spacing: 6) {
                    opener("Edit")
                    opener("View")
                }
                .padding(.horizontal, 12)
                .padding(.vertical, 84)
                .frame(maxWidth: .infinity, maxHeight: .infinity,
                       alignment: bottom ? .bottomLeading : .topLeading)
                .environment(\.layoutDirection, mirrored ? .rightToLeft : .leftToRight)
            }
            .ignoresSafeArea()
        }
    }
}
