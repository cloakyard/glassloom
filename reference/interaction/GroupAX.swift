import AppKit
import SwiftUI

// Toggle labels remain available to AX even when hidden visually.
// Keep values on the parent so they outlive a conditional branch.
private struct GroupPanel: View {
    let count: Int
    let reversed: Bool
    @State private var values = [false, false, false]

    private func box(_ index: Int) -> some View {
        let name = ["First", "Second", "Outside"][index]
        return Toggle(name, isOn: $values[index]).toggleStyle(.checkbox).labelsHidden()
    }

    private var members: some View {
        Group {
            if count > 0 { box(0) }
            if count > 1 { box(1) }
        }
    }

    var body: some View {
        HStack(spacing: 6) {
            if reversed {
                members.frame(width: 30, alignment: .leading).padding(.horizontal, 4)
            } else {
                members.padding(.horizontal, 4).frame(width: 30, alignment: .leading)
            }
            box(2)
        }.frame(width: 160, height: 60, alignment: .leading)
    }
}

@MainActor private func nodes(_ root: AnyObject) -> [AnyObject] {
    (root.accessibilityChildren?() ?? []).flatMap {
        [$0 as AnyObject] + nodes($0 as AnyObject)
    }
}

@MainActor private func record(_ host: NSView, _ step: String, focus: String? = nil) {
    precondition(host.window?.isVisible == false)
    var controls = [[String: Any]]()
    // NSHostingView is itself the SwiftUI root. AccessKit represents its
    // window root with exactly one AXGroup under the content view. Compare
    // the children of those roots, keeping every nested group observable.
    let root: AnyObject
    if focus != nil {
        let children = host.accessibilityChildren() ?? []
        precondition(children.count == 1)
        root = children[0] as AnyObject
        precondition(root.accessibilityRole?() == .group)
    } else {
        root = host
    }
    for item in nodes(root) {
        let selector = #selector(NSAccessibilityProtocol.accessibilityValue)
        let value = item.responds(to: selector) ? item.perform(selector)?.takeUnretainedValue() : nil
        let rect: CGRect = item.accessibilityFrame?() ?? .zero
        let x = rect.minX - host.window!.convertToScreen(host.convert(host.bounds, to: nil)).minX
        controls.append(["role": item.accessibilityRole?()?.rawValue ?? "",
                         "label": item.accessibilityLabel?() ?? item.accessibilityTitle?() ?? "",
                         "focused": item.isAccessibilityFocused?() ?? false,
                         "x": x, "value": (value as? NSNumber)?.intValue ?? -1])
    }
    var row: [String: Any] = ["step": step, "controls": controls]
    if let focus { row["gpuiFocus"] = focus }
    if step == "start" {
        row["os"] = ProcessInfo.processInfo.operatingSystemVersionString
        row["scale"] = host.window!.backingScaleFactor
    }
    print(String(decoding: try! JSONSerialization.data(withJSONObject: row, options: [.sortedKeys]), as: UTF8.self))
}

@MainActor @_cdecl("probe_group_reference")
func groupReference() {
    let app = NSApplication.shared
    app.setActivationPolicy(.prohibited)
    let window = NSWindow(contentRect: NSRect(x: 0, y: 0, width: 160, height: 60),
                          styleMask: [.borderless], backing: .buffered, defer: false)
    let view = NSHostingView(rootView: GroupPanel(count: 2, reversed: false))
    window.contentView = view
    app.finishLaunching()
    _ = AXUIElementSetAttributeValue(AXUIElementCreateApplication(getpid()), "AXEnhancedUserInterface" as CFString, true as CFBoolean)
    for step in ["start", "first-on", "second-on", "omit", "reinsert", "empty", "outside-on", "restored", "reverse", "normal"] {
        switch step {
        case "first-on", "second-on", "outside-on":
            let name = step == "first-on" ? "First" : step == "second-on" ? "Second" : "Outside"
            _ = nodes(view).first { $0.accessibilityLabel?() == name }?.accessibilityPerformPress?()
        case "omit", "reinsert", "empty", "restored", "reverse", "normal":
            let count = step == "omit" ? 1 : step == "empty" ? 0 : 2
            view.rootView = GroupPanel(count: count, reversed: step == "reverse")
        default: break
        }
        view.layoutSubtreeIfNeeded()
        RunLoop.main.run(until: Date().addingTimeInterval(0.15))
        record(view, step)
    }
}

// AccessKit installs its adapter on the window content view. The raw GPUI
// view is a child of that view, and the first query activates the tree.
@MainActor private func groupHost(_ ptr: UnsafeRawPointer) -> NSView {
    let view = Unmanaged<NSView>.fromOpaque(ptr).takeUnretainedValue()
    return view.window!.contentView!
}

@MainActor @_cdecl("probe_group_activate_ax")
func groupActivateAX(_ ptr: UnsafeRawPointer) {
    _ = groupHost(ptr).accessibilityChildren()
}

@MainActor @_cdecl("probe_group_ax")
func groupAX(_ ptr: UnsafeRawPointer, _ step: UnsafePointer<CChar>, _ focus: UnsafePointer<CChar>) {
    record(groupHost(ptr), String(cString: step), focus: String(cString: focus))
}
