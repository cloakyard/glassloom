import SwiftUI
import WebKit

@main
struct SwipeAppearance: App {
    @State private var result = "Ready"
    var body: some Scene {
        WindowGroup {
            VStack(spacing: 0) {
                List {
                    Text("Message").frame(maxWidth: .infinity, minHeight: 60, alignment: .leading)
                        .swipeActions(edge: .leading) {
                            Button("Pin") { result = "Pinned" }.tint(Color(red: 0, green: 91/255, blue: 175/255))
                        }
                        .swipeActions(edge: .trailing) {
                            Button("Later") { result = "Saved" }.tint(Color(red: 112/255, green: 71/255, blue: 175/255))
                            Button("Flag") { result = "Flagged" }.tint(Color(red: 181/255, green: 34/255, blue: 52/255))
                        }
                }.listStyle(.plain).frame(height: 140)
                Text(result)
                Browser().frame(height: 210)
                Spacer()
            }.preferredColorScheme(ProcessInfo.processInfo.environment["SCHEME"] == "dark" ? .dark : .light)
        }
    }
}
