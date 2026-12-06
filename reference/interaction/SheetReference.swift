import AppKit
import SwiftUI

private final class Model: ObservableObject {
    @Published var requestFocus = false
    @Published var presented = false
    @Published var removed = false
    let interruptions = ProcessInfo.processInfo.environment["GLASS_SHEET_INTERRUPTS"] == "1"
    var fallbackFocused = false
    var fallbackActions = 0
    var triggerFocused = false
    var actionFocus = 0
    var opens = 0
    var applied = 0
    var cancelled = 0
}

private struct Confirmation: View {
    @ObservedObject var model: Model
    @FocusState private var focus: Int?

    var body: some View {
        VStack(alignment: .leading, spacing: 0) {
            Text("Reset view?").font(.system(size: 17, weight: .semibold))
            Text("Restore the original map position.")
                .font(.system(size: 13)).padding(.top, 8)
            Spacer()
            HStack(spacing: 10) {
                Spacer()
                Button("Cancel") {
                    model.cancelled += 1
                    model.presented = false
                }
                .keyboardShortcut(.cancelAction)
                .focused($focus, equals: 2)
                Button("Reset") {
                    model.applied += 1
                    model.presented = false
                }
                .keyboardShortcut(.defaultAction)
                .focused($focus, equals: 3)
            }
        }
        .padding(22)
        .frame(width: 288, height: 156)
        .onChange(of: focus, initial: true) { model.actionFocus = focus ?? 0 }
    }
}

private struct SheetSpecimen: View {
    @ObservedObject var model: Model
    @FocusState private var focused: Bool
    @FocusState private var fallback: Bool

    var body: some View {
        ZStack {
            Color(red: 0.22, green: 0.56, blue: 0.64)
            if !model.removed {
                Button("Map options") {
                    model.opens += 1
                    model.presented = true
                }
                .buttonStyle(.glass)
                .focused($focused)
                .onChange(of: model.requestFocus) { focused = model.requestFocus }
                .onChange(of: focused) { model.triggerFocused = focused }
                .offset(y: 114)
            }
            if model.interruptions {
                Button("Layers") { model.fallbackActions += 1 }
                    .buttonStyle(.glass)
                    .focused($fallback)
                    .onChange(of: fallback) { model.fallbackFocused = fallback }
                    .offset(x: 114, y: 114)
            }
        }
        .sheet(isPresented: $model.presented) {
            if model.interruptions || model.opens >= 3 {
                Confirmation(model: model)
                    .glassEffect(.regular, in: .rect(cornerRadius: 18))
                    .presentationBackground(.clear)
            } else {
                Confirmation(model: model)
            }
        }
    }
}

private final class SheetWindow: NSWindow {
    override var canBecomeKey: Bool { true }
    override var canBecomeMain: Bool { true }
}

@main private enum SheetReference {
    @MainActor static func main() {
        let app = NSApplication.shared
        app.setActivationPolicy(.regular)
        let model = Model()
        let window = SheetWindow(contentRect: NSRect(x: 0, y: 0, width: 360, height: 340),
                                 styleMask: [.borderless], backing: .buffered, defer: false)
        window.appearance = NSAppearance(named: CommandLine.arguments[2] == "dark" ? .darkAqua : .aqua)
        window.contentView = NSHostingView(rootView: SheetSpecimen(model: model))
        window.center()
        window.makeKeyAndOrderFront(nil)
        app.activate(ignoringOtherApps: true)
        startSheetReplay(window: window, directory: URL(fileURLWithPath: CommandLine.arguments[1])) { op in
            switch op {
            case 1: model.requestFocus = true
            case 2: return Int32(model.opens)
            case 3: return Int32(model.applied)
            case 4: return Int32(model.cancelled)
            case 5:
                if model.presented { return Int32(model.actionFocus) }
                if model.fallbackFocused { return 4 }
                return !model.removed && model.triggerFocused ? 1 : 0
            case 6: model.removed = true
            case 7: return Int32(model.fallbackActions)
            default: break
            }
            return model.presented ? 1 : 0
        }
        app.run()
    }
}
