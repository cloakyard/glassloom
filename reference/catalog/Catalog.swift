// Each launch hosts one native page in a real window. ImageRenderer would miss
// UIKit-backed controls and the backdrop sampled by Liquid Glass.
import SwiftUI
import UniformTypeIdentifiers

@main
enum Entry {
    @MainActor static func main() {
        if ProcessInfo.processInfo.environment["CATALOG_PAGE"] == "documentGroup" {
            Trips.main()
        } else {
            Catalog.main()
        }
    }
}

private struct Trip: FileDocument {
    static let readableContentTypes: [UTType] = [.plainText]
    var route: String
    init() { route = "Lagoon" }
    init(configuration: ReadConfiguration) throws {
        guard let data = configuration.file.regularFileContents,
              let text = String(data: data, encoding: .utf8) else {
            throw CocoaError(.fileReadCorruptFile)
        }
        route = text
    }
    func fileWrapper(configuration: WriteConfiguration) throws -> FileWrapper {
        FileWrapper(regularFileWithContents: Data(route.utf8))
    }
}

private struct Trips: App {
    var body: some Scene {
        DocumentGroup(newDocument: Trip()) { file in
            VStack {
                Text("Route " + file.document.route)
                Button("Change route") { file.document.route = "Pine" }
            }.onAppear { CatalogPage.recordConditions("documentGroup") }
        }
        DocumentGroupLaunchScene("Route notes") {
            NewDocumentButton("Create route", contentType: .plainText)
        }
    }
}

struct Catalog: App {
    @UIApplicationDelegateAdaptor(ToolbarMenuObserver.self) private var menuObserver
    private let shortcuts = ProcessInfo.processInfo.environment["CATALOG_PAGE"] == "shortcuts"
    @State private var command = "No command"
    var body: some Scene {
        WindowGroup {
            CatalogPage(page: ProcessInfo.processInfo.environment["CATALOG_PAGE"] ?? "glass")
                .overlay { if shortcuts { Text(command) } }
        }
        .commands {
            CommandMenu("Places") {
                if shortcuts {
                    Button("Show route") { command = "Route command" }
                        .keyboardShortcut("k", modifiers: [.command, .shift])
                } else { Button("Show route") {} }
            }
            CommandGroup(after: .newItem) {
                if shortcuts {
                    Button("Add place") { command = "Place command" }
                        .keyboardShortcut("j", modifiers: [.command, .shift])
                } else { Button("Add place") {} }
            }
            SidebarCommands()
            InspectorCommands()
            if ProcessInfo.processInfo.environment["CATALOG_OMIT_TOOLBAR"] != "1" {
                ToolbarCommands()
            }
            TextEditingCommands()
            TextFormattingCommands()
        }
    }
}

private struct Place: Identifiable {
    let name: String
    let elevation: String
    var children: [Place]? = nil
    var id: String { name }
}

private let places = [
    Place(name: "Lagoon", elevation: "15 m"),
    Place(name: "Summit", elevation: "250 m"),
    Place(name: "Pine", elevation: "64 m"),
]

private struct CatalogPage: View {
    let page: String
    let testCase = ProcessInfo.processInfo.environment["CATALOG_TEST_CASE"]
    var testing: Bool { testCase != nil }
    @State private var presenting = false
    @State private var saves = 0
    @State private var expanded = true
    @State private var pinned = ""
    @State private var passphrase = ""
    @State private var draft = ""
    @State private var search = ""
    @State private var scope = 0
    @State private var name = "Lagoon"
    @State private var strength = 0.65
    @State private var alerts = true
    @State private var count = 3

    var body: some View {
        content.onAppear {
            presenting = true
            if testing { name = "" }
            Self.recordConditions(page)
        }
    }

    static func recordConditions(_ page: String, attempt: Int = 1) {
        let testCase = ProcessInfo.processInfo.environment["CATALOG_TEST_CASE"]
        // Read the live window after the initial presentation animation,
        // including when a full-screen cover hides the launching view.
        DispatchQueue.main.asyncAfter(deadline: .now() + (attempt == 1 ? 1.0 : 0.25)) {
            guard let scene = UIApplication.shared.connectedScenes
                .compactMap({ $0 as? UIWindowScene }).first(where: { $0.activationState == .foregroundActive }),
                  let window = scene.keyWindow else {
                // A newly booted simulator can still be activating the scene.
                // Stay inside the capture deadline and never invent traits.
                if attempt < 41 { recordConditions(page, attempt: attempt + 1) }
                return
            }
            let traits = window.traitCollection
            let conditions: [String: Any] = [
                "windowSample": attempt,
                "page": page, "os": ProcessInfo.processInfo.operatingSystemVersionString,
                "platform": traits.userInterfaceIdiom == .pad ? "iPadOS" : "iOS",
                "appearance": traits.userInterfaceStyle == .dark ? "dark" : "light",
                "increaseContrast": traits.accessibilityContrast == .high,
                "reduceMotion": UIAccessibility.isReduceMotionEnabled,
                "reduceTransparency": UIAccessibility.isReduceTransparencyEnabled,
                "width": window.bounds.width, "height": window.bounds.height,
                "scale": scene.screen.scale,
                "presented": window.rootViewController?.presentedViewController != nil
            ]
            let file = URL.cachesDirectory.appendingPathComponent((testCase ?? "conditions") + ".json")
            do {
                try JSONSerialization.data(withJSONObject: conditions).write(to: file, options: .atomic)
            } catch { fatalError("Cannot save window conditions: \(error)") }
        }
    }

    @ViewBuilder private var content: some View {
        switch page {
        case "unsupportedPaste": UnsupportedPaste()
        case "acceptedPaste": AcceptedPaste()
        case "shortcuts": Color.clear
        case "glass": glass
        case "groups": groups
        case "actions": actions
        case "values": values
        case "calendar":
            VStack {
                DatePicker("Departure", selection: .constant(Date()), displayedComponents: .date)
                MultiDatePicker("Trips", selection: .constant([])).fixedSize(horizontal: false, vertical: true)
            }.padding()
        case "writing":
            VStack(alignment: .leading, spacing: 20) {
                Label("Trip notes", systemImage: "note.text").font(.title)
                TextField("Place", text: $name).textInputBorderShape(.capsule)
                SecureField("Passphrase", text: testing ? $passphrase : .constant("example"))
                TextEditor(text: testing ? $draft : .constant("Turn left by the lake.")).frame(height: 140)
                if testing {
                    Text("Lengths \(name.count), \(passphrase.count), \(draft.count)")
                }
                ProgressView("Distance", value: strength)
                Gauge(value: strength) { Text("Elevation") }.gaugeStyle(.accessoryCircular)
            }.textFieldStyle(.roundedBorder).padding()
        case "split":
            NavigationSplitView {
                List(places) { place in
                    NavigationLink(place.name) { Text(place.elevation) }
                }.navigationTitle("Places")
            } detail: {
                ContentUnavailableView("Select a place", systemImage: "map")
            }
        case "tabs":
            TabView {
                Tab("Map", systemImage: "map") { Text("Map") }
                TabSection("Library") {
                    Tab("Routes", systemImage: "point.topleft.down.to.point.bottomright.curvepath") { Text("Routes") }
                    Tab("Saved", systemImage: "bookmark") { Text("Saved") }
                }
            }
            .tabViewStyle(.sidebarAdaptable)
            .tabViewBottomAccessory { Label("Next stop · Lagoon", systemImage: "location") }
        case "toolbar": toolbar
        case "inspector":
            NavigationStack { Text("Map").navigationTitle("Places") }
                .inspector(isPresented: $presenting) {
                    Form { TextField("Name", text: $name) }
                }
        case "search":
            NavigationStack {
                List(places.filter { search.isEmpty || $0.name.localizedCaseInsensitiveContains(search) }) { place in
                    NavigationLink(place.name) { Text(place.elevation) }
                        .accessibilityIdentifier("link-" + place.name)
                }
                    .navigationTitle("Places")
                    .searchable(text: $search, placement: .navigationBarDrawer(displayMode: .always))
                    .searchSuggestions { if search.isEmpty { Text("Summit").searchCompletion("Summit") } }
                    .searchScopes($scope) { Text("All").tag(0); Text("Nearby").tag(1) }
            }
        case "sheet", "popover", "alert", "confirmationDialog", "fullScreenCover": presentation
        case "list": list
        case "table":
            Table(of: Place.self) {
                TableColumn("Place", value: \.name)
                TableColumn("Elevation", value: \.elevation)
            } rows: {
                DisclosureTableRow(places[0], isExpanded: .constant(true)) { TableRow(places[1]) }
                TableRow(places[2])
            }
        case "layout": layout
        case "scroll": scrolling
        case "art": art
        case "gradients": gradients
        case "shapes": shapes
        case "files":
            VStack(spacing: 20) {
                Button("Import") {}.fileImporter(isPresented: .constant(false), allowedContentTypes: [.plainText]) { _ in }
                Button("Export") {}.fileExporter(isPresented: .constant(false), item: "Lagoon") { _ in }
                Button("Move") {}.fileMover(isPresented: .constant(false), file: nil) { _ in }
            }
        case "documents":
            DocumentLaunchView("Trips", for: [.plainText]) {
                NewDocumentButton("New trip", contentType: .plainText)
            } onDocumentOpen: { url in Text(url.lastPathComponent) }
        default: GesturePage(page: page)
        }
    }

    private var glass: some View {
        ZStack {
            LinearGradient(colors: [.indigo, .orange, .teal], startPoint: .topLeading, endPoint: .bottomTrailing)
                .ignoresSafeArea()
            VStack(spacing: 30) {
                HStack(spacing: 16) {
                    Text("Regular").padding().glassEffect()
                    Text("Clear").padding().glassEffect(.clear, in: DefaultGlassEffectShape())
                }
                GlassEffectContainer(spacing: 24) {
                    HStack(spacing: 8) {
                        Image(systemName: "map").padding().glassEffect(.regular.interactive(), in: .circle)
                        Image(systemName: "pin").padding().glassEffect(.regular.tint(.mint), in: .circle)
                    }.font(.title)
                }
                Text("Thin material").padding().background(Material.thin, in: Capsule())
            }
        }
    }

    private var groups: some View {
        Form {
            LabeledContent("Place", value: "Lagoon")
            GroupBox("Layers") {
                Divider()
                ControlGroup {
                    Button("Map", systemImage: "map") {}
                    Button("Terrain", systemImage: "mountain.2") {}
                }
            }
        }
    }

    private var actions: some View {
        VStack(spacing: 22) {
            Button("Save route") { saves += 1 }.buttonStyle(.glass).accessibilityIdentifier("save")
            Button("Save route") { saves += 1 }.buttonStyle(.glassProminent).disabled(true)
                .accessibilityIdentifier("disabled")
            if testing { Text("Saves \(saves)") }
            Link("Details", destination: URL(string: "https://example.com/")!)
            ShareLink(item: "Lagoon", preview: SharePreview("Place", image: Image(systemName: "map")))
            PasteButton(payloadType: String.self) { _ in }
            RenameButton()
            EditButton()
            Menu("Options") { Button("Save") {} }
            Text("Lagoon").contextMenu { Button("Pin") {} }
        }
    }

    private var values: some View {
        Form {
            Toggle("Depth alerts", isOn: $alerts)
            Picker("Range", selection: $scope) {
                Text("Near").tag(0)
                Text("Mid").tag(1)
                Text("Far").tag(2)
            }.pickerStyle(.segmented)
            Slider(value: $strength)
            Stepper("Stops · \(count)", value: $count, in: 0...5)
            ColorPicker("Route", selection: .constant(.indigo))
            if testing { Text("Range \(scope), stops \(count), alerts \(alerts ? 1 : 0)") }
        }
    }

    private var toolbar: some View {
        NavigationStack {
            List(0..<40, id: \.self) { Text("Stop \($0 + 1)") }
                .scrollEdgeEffectStyle(.soft, for: .top)
                .navigationTitle("Route").navigationBarTitleDisplayMode(.inline)
                .searchable(text: $search)
                .toolbar {
                    ToolbarTitleMenu { Button("Rename") {} }
                    ToolbarItem(placement: .primaryAction) { Button("Save") {} }
                    ToolbarItemGroup(placement: .bottomBar) {
                        Button("Add", systemImage: "plus") {}
                        Button("Pin", systemImage: "pin") {}
                    }
                    ToolbarSpacer(.fixed, placement: .bottomBar)
                    DefaultToolbarItem(kind: .search, placement: .bottomBar)
                    ToolbarOverflowMenu { Button("Duplicate") {} }
                }
                .safeAreaBar(edge: .bottom) { Text("40 stops").padding(8).glassEffect() }
        }
    }

    private var presentation: some View {
        Text("Trip details").font(.title)
            .sheet(isPresented: shown("sheet")) {
                Text("Route overview").presentationDetents([.height(260), .large])
            }
            .popover(isPresented: shown("popover")) {
                Text("View terrain").padding().presentationCompactAdaptation(.popover)
            }
            .alert("Keep changes?", isPresented: shown("alert")) { Button("Keep") {} }
            .confirmationDialog("Remove route?", isPresented: shown("confirmationDialog"), titleVisibility: .visible) {
                Button("Remove", role: .destructive) {}
            }
            .fullScreenCover(isPresented: shown("fullScreenCover")) {
                ContentUnavailableView("No routes saved", systemImage: "map")
            }
    }

    private func shown(_ name: String) -> Binding<Bool> {
        Binding(get: { presenting && name == page }, set: { presenting = $0 })
    }

    private var list: some View {
        List {
            Section("Trips") {
                DisclosureGroup("Saved", isExpanded: $expanded) {
                    ForEach(places) { place in
                        Text(place.name).badge(2).swipeActions(allowsFullSwipe: false) {
                            Button("Pin") { pinned = place.name }
                        }
                    }
                }
                if testing && !pinned.isEmpty { Text("Pinned " + pinned) }
                Group {
                    OutlineGroup([Place(name: "Nearby", elevation: "", children: places)], children: \.children) {
                        Text($0.name)
                    }
                    Text("Recent")
                }
            }
        }.refreshable {}
    }

    private var layout: some View {
        VStack(spacing: 28) {
            ArrangementView { Text("Departure") } secondary: { Text("Lagoon") }
            Grid {
                GridRow { Text("Trail"); Text("Height") }
                GridRow { Text("Pine"); Text("64 m") }
            }
            GeometryReader { geometry in
                HStack {
                    ViewThatFits {
                        Text("Available width").fixedSize()
                        Text("Width")
                    }
                    Spacer()
                    Text("\(Int(geometry.size.width)) pt")
                }
            }.frame(height: 36)
        }.padding()
    }

    private var scrolling: some View {
        let tracks = [GridItem(.fixed(80)), GridItem(.fixed(80))]
        return ScrollViewReader { _ in
            ScrollView {
                LazyVStack(spacing: 24) {
                    ScrollView(.horizontal) {
                        LazyHStack { ForEach(places) { Text($0.name).padding() } }
                    }
                    LazyVGrid(columns: tracks) { ForEach(places) { Text($0.elevation) } }
                    ScrollView(.horizontal) {
                        LazyHGrid(rows: tracks) { ForEach(places) { Text($0.name).padding() } }
                    }
                }
            }
        }
    }

    private var art: some View {
        VStack(spacing: 30) {
            Image(systemName: "mountain.2").font(.largeTitle)
            AsyncImage(url: nil) { image in image } placeholder: { Text("Loading photo") }
            Canvas { context, size in
                context.fill(Path(ellipseIn: CGRect(origin: .zero, size: size)), with: .color(.teal))
            }.frame(width: 150, height: 60)
            TimelineView(.periodic(from: .now, by: 1)) { Text($0.date, style: .time) }
            PhaseAnimator([false, true]) { active in
                Image(systemName: "location").scaleEffect(active ? 1.4 : 1)
            }
            KeyframeAnimator(initialValue: 1.0, repeating: true) { scale in
                Image(systemName: "map").scaleEffect(scale)
            } keyframes: { _ in
                LinearKeyframe(1.4, duration: 1)
                LinearKeyframe(1, duration: 1)
            }
        }
    }

    private var gradients: some View {
        let colors: [Color] = [.teal, .orange, .indigo, .mint]
        return VStack {
            LinearGradient(colors: colors, startPoint: .topLeading, endPoint: .bottomTrailing)
            RadialGradient(colors: colors, center: .center, startRadius: 0, endRadius: 110)
            AngularGradient(colors: colors, center: .center)
            MeshGradient(width: 2, height: 2, points: [[0,0], [1,0], [0,1], [1,1]], colors: colors)
        }.padding()
    }

    private var shapes: some View {
        Grid(horizontalSpacing: 16, verticalSpacing: 16) {
            GridRow { Rectangle(); RoundedRectangle(cornerRadius: 20); UnevenRoundedRectangle(topLeadingRadius: 32) }
            GridRow { ConcentricRectangle(); ContainerRelativeShape(); Circle() }
            GridRow { Ellipse(); Capsule(); Path { path in
                path.move(to: .zero)
                path.addLine(to: CGPoint(x: 80, y: 60))
                path.addLine(to: CGPoint(x: 5, y: 60))
                path.closeSubpath()
            } }
        }.foregroundStyle(.teal).frame(width: 300, height: 230)
            .padding().containerShape(RoundedRectangle(cornerRadius: 26))
    }
}

// Only the separate simulator study supplies text. Report counts, never
// log the contents of an unexpected provider or put them in a screenshot.
private struct AcceptedPaste: View {
    @State private var deliveries = 0
    @State private var matches = 0

    var body: some View {
        VStack(spacing: 28) {
            PasteButton(payloadType: String.self) { values in
                deliveries += 1
                if values == ["Lagoon · 03"] { matches += 1 }
            }
            .accessibilityIdentifier("paste-route")
            Text("Pastes \(deliveries), matches \(matches)")
        }
    }
}

// Ask SwiftUI for a fresh dynamic type. The fixture never seeds a clipboard
// or requests the contents of a provider.
private struct UnsupportedPaste: View {
    @State private var type = UTType(filenameExtension: UUID().uuidString)!
    @State private var deliveries = 0
    @State private var saves = 0

    var body: some View {
        VStack(spacing: 28) {
            PasteButton(supportedContentTypes: [type]) { _ in deliveries += 1 }
                .accessibilityIdentifier("paste-route")
            Button("Save route") { saves += 1 }
                .buttonStyle(.glass)
            Text("Pastes \(deliveries), saves \(saves)")
        }
    }
}
