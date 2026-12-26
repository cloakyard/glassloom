import SwiftUI

/// Exercise the standard command groups registered on the catalog WindowGroup.
/// The fields report changes through real bindings, with no custom shortcuts.
struct CommandPage: View {
    let page: String
    @State private var draft = AttributedString()
    @State private var name = "Shore"
    @State private var selection = AttributedTextSelection()
    @FocusState private var focused: Bool
    @State private var columns = NavigationSplitViewVisibility.all
    @State private var panel = false
    @State private var pins = 0

    var body: some View {
        switch page {
        case "editingCommands":
            VStack(spacing: 30) {
                focusStatus
                Text("Name " + name)
                TextField("Destination", text: $name).focused($focused).textFieldStyle(.roundedBorder)
                done
            }.padding()
        case "textCommands":
            VStack(spacing: 16) {
                focusStatus
                Text(fullSelection ? "All selected" : "Partial or insertion")
                Text(!draft.characters.isEmpty && draft.runs.allSatisfy { $0.underlineStyle != nil } ? "Underlined" : "Plain")
                Text("Content " + String(draft.characters))
                TextEditor(text: $draft, selection: $selection)
                    .focused($focused).frame(height: 100)
                done
            }.padding()
        case "toolbarCommands":
            ToolbarCommandPage()
        case "panelCommands":
            NavigationSplitView(columnVisibility: $columns) {
                VStack {
                    Text("Routes")
                    NavigationLink("Open detail") { detail }
                }.navigationTitle("List")
            } detail: {
                detail
            }
            .inspector(isPresented: $panel) {
                Button("Close options") { panel = false }
            }
        default: fatalError("Unknown catalog page \(page)")
        }
    }

    private var detail: some View {
        VStack(spacing: 16) {
            Text("Pins \(pins)")
            Text(columns == .detailOnly ? "Detail only" : "All columns")
            Text(panel ? "Options visible" : "Options hidden")
            // The tablet can restore inspector visibility from the last launch.
            Button("Reset layout") {
                panel = false
                columns = .all
            }
        }
        .navigationTitle("Details")
        .toolbar {
            ToolbarItem(placement: .primaryAction) {
                Button("Pin stop") { pins += 1 }
            }
            ToolbarItem(placement: .bottomBar) {
                Button("More options") { panel = true }
            }
        }
    }

    private var fullSelection: Bool {
        if case .ranges(let ranges) = selection.indices(in: draft) {
            return ranges.ranges.first == draft.startIndex..<draft.endIndex
        }
        return false
    }

    private var focusStatus: some View { Text(focused ? "Editing" : "Unfocused") }
    private var done: some View { Button("Done") { focused = false }.buttonStyle(.glass) }
}


// Inspect the public main-menu group after SwiftUI installs its commands.
// Keep the original menu elements and let UIKit choose the available actions.
final class ToolbarMenuObserver: UIResponder, UIApplicationDelegate {
    static var elements: [UIMenuElement]?

    override func buildMenu(with builder: UIMenuBuilder) {
        super.buildMenu(with: builder)
        guard builder.system == .main,
              ProcessInfo.processInfo.environment["CATALOG_PAGE"] == "toolbarCommands" else { return }
        Self.elements = builder.menu(for: .toolbar)?.children ?? []
    }
}

private struct ToolbarCommandPage: View {
    @State private var pins = 0
    @State private var finds = 0
    @State private var menu: [UIMenuElement]?

    var body: some View {
        NavigationStack {
            VStack(spacing: 20) {
                Text("Pins \(pins), searches \(finds)")
                Button("Inspect commands") { menu = ToolbarMenuObserver.elements }
                if let menu {
                    Text(menu.isEmpty ? "No toolbar commands" : "Registered " + menu.map(\.title).joined())
                    ToolbarMenuButton(items: menu).frame(width: 180, height: 48)
                }
            }
            .navigationTitle("Routes")
            .toolbarRole(.editor)
            .toolbar(id: "trip-editor") {
                ToolbarItem(id: "pin", placement: .primaryAction) {
                    Button("Pin stop", systemImage: "pin") { pins += 1 }
                }
                ToolbarItem(id: "search", placement: .secondaryAction) {
                    Button("Find stop", systemImage: "magnifyingglass") { finds += 1 }
                }
                ToolbarItem(id: "route", placement: .secondaryAction) {
                    Button("Map stop", systemImage: "map") { pins += 2 }
                }
            }
        }
    }
}

private struct ToolbarMenuButton: UIViewRepresentable {
    let items: [UIMenuElement]

    func makeUIView(context: Context) -> UIButton {
        let button = UIButton(type: .system)
        button.setTitle("Toolbar menu", for: .normal)
        button.showsMenuAsPrimaryAction = true
        return button
    }

    func updateUIView(_ button: UIButton, context: Context) {
        // Keep a visible dismissal action even if the system omits every
        // toolbar command in the compact layout.
        button.menu = UIMenu(children: items + [UIAction(title: "Dismiss menu") { _ in }])
    }
}
