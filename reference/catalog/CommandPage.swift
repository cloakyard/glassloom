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
