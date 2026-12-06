import AppKit
import SwiftUI

private final class Model: ObservableObject {
    @Published var requestFocus = false
    @Published var presented = false
    @Published var removed = false
    let interruptions = ProcessInfo.processInfo.environment["GLASS_SHEET_INTERRUPTS"] == "1"
    let nested = ProcessInfo.processInfo.environment["GLASS_SHEET_NESTED"] == "1"
    let recovery = ProcessInfo.processInfo.environment["GLASS_SHEET_RECOVERY"] == "1"
    var routeFocused = false
    var routeActions = 0
    @Published var reviewing = false
    var reviewFocus = 0
    var reviews = 0
    var declined = 0
    var placesFocused = false
    var placesActions = 0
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
    var child = false
    @FocusState private var focus: Int?

    var body: some View {
        VStack(alignment: .leading, spacing: 0) {
            Text(child ? "Reset map?" : "Reset view?").font(.system(size: 17, weight: .semibold))
            Text(child ? "This will clear the current zoom." : "Restore the original map position.")
                .font(.system(size: 13)).padding(.top, 8)
            Spacer()
            HStack(spacing: 10) {
                Spacer()
                Button("Cancel") {
                    if child {
                        model.declined += 1
                        model.reviewing = false
                    } else {
                        model.cancelled += 1
                        model.presented = false
                    }
                }
                .keyboardShortcut(.cancelAction)
                .focused($focus, equals: 2)
                Button(model.nested && !child ? "Review" : "Reset") {
                    if model.nested && !child {
                        model.reviews += 1
                        model.reviewing = true
                    } else {
                        model.applied += 1
                        if child { model.reviewing = false } else { model.presented = false }
                    }
                }
                .keyboardShortcut(.defaultAction)
                .focused($focus, equals: 3)
            }
        }
        .padding(22)
        .frame(width: 288, height: 156)
        .onChange(of: focus, initial: true) {
            if child { model.reviewFocus = focus ?? 0 } else { model.actionFocus = focus ?? 0 }
        }
    }
}

private struct SheetSpecimen: View {
    @ObservedObject var model: Model
    @FocusState private var focused: Bool
    @FocusState private var fallback: Bool
    @FocusState private var places: Bool
    @FocusState private var route: Bool

    var body: some View {
        ZStack {
            Color(red: 0.22, green: 0.56, blue: 0.64)
            if model.nested {
                Button("Places") { model.placesActions += 1 }
                    .buttonStyle(.glass)
                    .focused($places)
                    .onChange(of: places) { model.placesFocused = places }
                    .offset(x: model.recovery ? -139 : -114, y: 114)
            }
            if !model.removed {
                Button("Map options") {
                    model.opens += 1
                    model.presented = true
                }
                .buttonStyle(.glass)
                .focused($focused)
                .onChange(of: model.requestFocus) { focused = model.requestFocus }
                .onChange(of: focused) { model.triggerFocused = focused }
                .offset(x: model.recovery ? -41 : 0, y: 114)
            }
            if (model.interruptions || model.nested) && !(model.recovery && model.removed) {
                Button("Layers") { model.fallbackActions += 1 }
                    .buttonStyle(.glass)
                    .focused($fallback)
                    .onChange(of: fallback) { model.fallbackFocused = fallback }
                    .offset(x: model.recovery ? 56 : 114, y: 114)
            }
            if model.recovery {
                Button("Route") { model.routeActions += 1 }
                    .buttonStyle(.glass)
                    .focused($route)
                    .onChange(of: route) { model.routeFocused = route }
                    .offset(x: 138, y: 114)
            }
        }
        .sheet(isPresented: $model.presented) {
            if model.nested {
                Confirmation(model: model)
                    .glassEffect(.regular, in: .rect(cornerRadius: 18))
                    .presentationBackground(.clear)
                    .sheet(isPresented: $model.reviewing) {
                        Confirmation(model: model, child: true)
                            .glassEffect(.regular, in: .rect(cornerRadius: 18))
                            .presentationBackground(.clear)
                    }
            } else if model.interruptions || model.opens >= 3 {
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
                if model.reviewing { return Int32(model.reviewFocus) }
                if model.presented { return Int32(model.actionFocus) }
                if model.placesFocused { return 5 }
                if model.routeFocused { return 6 }
                if model.fallbackFocused { return 4 }
                return !model.removed && model.triggerFocused ? 1 : 0
            case 6: model.removed = true
            case 7: return Int32(model.fallbackActions)
            case 10: return model.reviewing ? 1 : 0
            case 11: return Int32(model.reviews)
            case 12: return Int32(model.declined)
            case 13: return Int32(model.placesActions)
            case 14: return Int32(model.routeActions)
            default: break
            }
            return model.presented ? 1 : 0
        }
        app.run()
    }
}
