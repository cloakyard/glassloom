import AppKit
import SwiftUI

@MainActor @Observable private final class Notebook {
    var title = "North"
    var note = "Lake"
    var pinned = false
    var count = 0
    var inspector = false
    var columns = NavigationSplitViewVisibility.all

    func record() async throws {
        print("App windows", NSApp.windows.map(\.title), "menus", NSApp.mainMenu?.items.map(\.title) ?? [])
        NSApp.activate(ignoringOtherApps: true)
        try await Task.sleep(for: .seconds(1))
        let layoutOnly = CommandLine.arguments.contains("--layout-study")
        let root = URL(fileURLWithPath: ProcessInfo.processInfo.environment["STUDY_OUT"]!)
        if NSApp.mainWindow == nil, let file = NSApp.mainMenu?.item(withTitle: "File")?.submenu {
            file.update()
            if let i = file.items.firstIndex(where: { $0.keyEquivalent == "n" && $0.isEnabled }) {
                file.performActionForItem(at: i)
                try await Task.sleep(for: .seconds(1))
            }
        }
        guard let window = NSApp.windows.first(where: { $0.title == "Field Notes" }) ?? NSApp.mainWindow else {
            throw ReplayError(message: "Missing window, found \(NSApp.windows.map(\.title))")
        }
        window.makeKeyAndOrderFront(nil)
        var frames = [[String: Any]]()
        func pause() async throws { try await Task.sleep(for: .milliseconds(550)) }
        func menus() -> [NSMenu] {
            // The application menu is also called Notebook. It contains
            // Quit and Services, not the application's note commands.
            NSApp.mainMenu!.items.dropFirst().compactMap(\.submenu).filter {
                ["File", "Edit", "View", "Notebook"].contains($0.title)
            }
        }
        func perform(_ menu: String, _ terms: [String]) throws {
            guard let m = menus().first(where: { $0.title == menu }) else { throw ReplayError(message: "Missing menu " + menu) }
            m.update()
            if let i = m.items.firstIndex(where: { item in
                terms.contains { item.title.localizedCaseInsensitiveContains($0) }
                && !item.title.contains("Customize") && !item.isHidden && item.isEnabled
            }) {
                print("Applying", m.title, m.items[i].title)
                m.performActionForItem(at: i)
            } else {
                throw ReplayError(message: "No enabled item in " + menu + " for " + terms.joined(separator: ", "))
            }
        }
        func sample(_ name: String) async throws {
            print("Recording", name)
            try await pause()
            if name == "pinned" && !pinned || name == "sent" && count != 1 {
                throw ReplayError(message: "Command had no effect at " + name)
            }
            var groups = [String: [[String: Any]]]()
            for menu in menus() {
                menu.update()
                groups[menu.title] = menu.items.filter { !$0.isHidden }.map { item -> [String:Any] in
                    let flags = item.keyEquivalentModifierMask
                    return ["title": item.title, "divider": item.isSeparatorItem, "enabled": item.isEnabled,
                            "key": item.keyEquivalent, "command": flags.contains(.command),
                            "shift": flags.contains(.shift), "control": flags.contains(.control),
                            "option": flags.contains(.option)]
                }
            }
            let editor = window.firstResponder as? NSTextView
            let selection = editor?.selectedRange()
            let frame: [String: Any] = [
                "step": name, "menus": groups, "title": title, "note": note, "count": count,
                "pinned": pinned, "inspector": inspector, "sidebar": columns != .detailOnly,
                "toolbar": window.toolbar?.isVisible ?? false, "selection": selection?.length ?? -1,
                "active": window.isKeyWindow, "scale": window.backingScaleFactor,
                "os": ProcessInfo.processInfo.operatingSystemVersionString,
                "reduced": NSWorkspace.shared.accessibilityDisplayShouldReduceTransparency
            ]
            frames.append(frame)
            try JSONSerialization.data(withJSONObject: frames, options: [.prettyPrinted, .sortedKeys])
                .write(to: root.appendingPathComponent("frames.json"))
            if layoutOnly { return }
            let host = try await ControlRecording(windowID: window.windowNumber, scale: window.backingScaleFactor)
            try await host.capture(to: root.appendingPathComponent(name + ".png"))
        }
        try await sample("start")
        if layoutOnly {
            // Keep the user's pasteboard untouched in the layout study.
            for (name, command) in [("bare", "Toolbar"), ("tools", "Toolbar")] {
                try perform("View", [command])
                try await sample(name)
            }
            // Some hosts leave Show Inspector disabled until a presentation.
            // Distinguish direct binding changes from real menu actions.
            for (name, shown) in [("inspect", true), ("close", false)] {
                let view = menus().first(where: { $0.title == "View" })
                view?.update()
                if view?.items.contains(where: { $0.title.contains("Inspector") && !$0.isHidden && $0.isEnabled }) == true {
                    try perform("View", ["Inspector"])
                    try await sample(name)
                } else {
                    inspector = shown
                    try await sample(name + "Binding")
                }
            }
            return
        }
        for (name, menu, target) in [
            ("pinned", "Notebook", "Pin Note"), ("sent", "Notebook", "Archive Copy"),
            ("insert", "File", "Mark Draft"), ("replace", "File", "Save Snapshot"),
            ("hide", "View", "Sidebar"), ("show", "View", "Sidebar"),
            ("inspect", "View", "Inspector"), ("close", "View", "Inspector"),
            ("bare", "View", "Toolbar"), ("tools", "View", "Toolbar"),
            ("select", "Edit", "Select All"), ("copy", "Edit", "Copy"),
            ("cut", "Edit", "Cut"), ("undo", "Edit", "Undo"),
            ("redo", "Edit", "Redo"), ("paste", "Edit", "Paste")
        ] {
            try perform(menu, [target])
            try await sample(name)
        }
    }
}

@main private struct NotebookReference: App {
    private let book: Notebook
    init() {
        let model = Notebook()
        book = model
        setbuf(stdout, nil)
        print("Starting reference app")
        DispatchQueue.main.asyncAfter(deadline: .now() + 2) {
            Task { @MainActor in
                do { try await model.record(); exit(0) }
                catch { print(error); exit(1) }
            }
        }
        DispatchQueue.global().asyncAfter(deadline: .now() + 75) { exit(2) }
        NSApplication.shared.setActivationPolicy(.regular)
        NSApp.appearance = NSAppearance(named: .aqua)
    }
    var body: some Scene {
        WindowGroup("Field Notes", id: "notes") {
            @Bindable var model = book
            NavigationSplitView(columnVisibility: $model.columns) {
                List { Text("Field Notes"); Text("Drafts") }
                    .navigationSplitViewColumnWidth(175)
            } detail: {
                VStack(alignment: .leading, spacing: 18) {
                    Text("Field Notes").font(.title2)
                    TextField("Title", text: $model.title)
                    TextField("Location", text: $model.note)
                    Text("\(book.pinned ? "Pinned" : "Draft") · \(book.count) actions")
                }.frame(maxWidth: .infinity).padding(24)
            }
            .inspector(isPresented: $model.inspector) {
                Text("Note details").inspectorColumnWidth(185)
            }
            .toolbar(id: "notebook") {
                ToolbarItem(id: "pin") { Button("Pin Note") { book.pinned.toggle() } }
            }
            .onAppear { NSApp.activate(ignoringOtherApps: true) }
        }
        .defaultSize(width: 800, height: 460)
        .restorationBehavior(.disabled)
        .commands {
            SidebarCommands()
            InspectorCommands()
            ToolbarCommands()
            TextEditingCommands()
            CommandMenu("Notebook") {
                Button(book.pinned ? "Unpin Note" : "Pin Note") { book.pinned.toggle() }
                    .keyboardShortcut("p", modifiers: [.command, .shift])
                Button("Archive Copy") { book.count += 1 }
                    .keyboardShortcut("k", modifiers: [.command, .shift]).disabled(!book.pinned)
            }
            CommandGroup(after: .newItem) {
                Button("Mark Draft") { book.count += 10 }
            }
            CommandGroup(replacing: .printItem) {
                Button("Save Snapshot") { book.count += 100 }.keyboardShortcut("p")
            }
        }
    }
}
