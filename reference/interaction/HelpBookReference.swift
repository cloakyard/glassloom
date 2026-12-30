import AppKit
import SwiftUI

private struct Reference: View {
  let book: String
  var body: some View {
    VStack {
      HelpLink(anchor: NSHelpManager.AnchorName("arrival")).accessibilityLabel("Arrival help")
      HelpLink(anchor: NSHelpManager.AnchorName("session"), book: NSHelpManager.BookName(book))
        .accessibilityLabel("Session help")
      HelpLink(anchor: NSHelpManager.AnchorName("index")).accessibilityLabel("Hidden help")
        .disabled(true)
    }.frame(width: 360, height: 240)
  }
}
@main enum Main {
  static func main() {
    let app = NSApplication.shared
    app.setActivationPolicy(.regular)
    let book = Bundle.main.object(forInfoDictionaryKey: "CFBundleHelpBookName") as! String
    let window = NSWindow(
      contentViewController: NSHostingController(rootView: Reference(book: book)))
    window.title = "Almanac"
    window.center()
    window.makeKeyAndOrderFront(nil)
    app.activate(ignoringOtherApps: true)
    app.run()
  }
}
