import SwiftUI

/// Independent native interaction scenes. The original still fixtures
/// keep their dimensions and styling. Only XCTest selects these routes.
struct GesturePage: View {
    let page: String
    @State private var taps = 0
    @State private var result = "Idle"
    @State private var editing = EditMode.inactive
    @State private var showing = ""
    @State private var detent = PresentationDetent.height(280)
    @State private var separated = false
    @State private var selected: String?
    @State private var expanded = true
    @State private var keyword = ""
    @State private var scope = 0
    @State private var day = Date()
    @State private var days = Set<DateComponents>()
    @State private var tab = 0
    @State private var color = Color.indigo

    var body: some View {
        switch page {
        case "tracking": TrackingPage()
        case "joined": joined
        case "commands": commands
        case "chrome": chrome
        case "dialogs": dialogs
        case "panels": panels
        case "travel": travel
        case "outline": outline
        case "tableActions": table
        case "searchOptions": searchOptions
        case "dates": dates
        case "tabActions": tabs
        case "formActions": form
        default: ResponsePage(page: page)
        }
    }

    private func record(_ action: String) {
        taps += 1
        result = "\(action) \(taps)"
    }

    private var joined: some View {
        ZStack {
            LinearGradient(colors: [.teal, .indigo], startPoint: .leading, endPoint: .trailing)
                .ignoresSafeArea()
            VStack(spacing: 34) {
                Text(result)
                GlassEffectContainer(spacing: 24) {
                    HStack(spacing: separated ? 56 : 6) {
                        forAction("Terrain", symbol: "mountain.2")
                        forAction("Water", symbol: "drop")
                    }
                }
                Button(separated ? "Join" : "Separate") {
                    withAnimation { separated.toggle() }
                }.buttonStyle(.glass)
                ControlGroup {
                    Button("Zoom in", systemImage: "plus") { record("In") }
                    Button("Zoom out", systemImage: "minus") { record("Out") }
                }.frame(maxWidth: 220)
            }
        }
    }

    private func forAction(_ name: String, symbol: String) -> some View {
        Button { record(name) } label: {
            Image(systemName: symbol)
                .font(.title2)
                .frame(width: 54, height: 54)
                .glassEffect(.regular.interactive(), in: Circle())
        }
        .buttonStyle(.plain)
        .accessibilityLabel(name)
    }

    private var commands: some View {
        VStack(spacing: 28) {
            Text(result)
            Link("Details", destination: URL(string: "catalog://place/lagoon")!)
                .environment(\.openURL, OpenURLAction { url in
                    record(url.lastPathComponent)
                    return .handled
                })
            EditButton()
            Text(editing.isEditing ? "Editing" : "Viewing")
            RenameButton().renameAction { record("Rename") }
            Menu("Choose layer") {
                Button("Contours") { record("Contours") }
                Button("Locked") { record("Locked") }.disabled(true)
            }
            Text("Lagoon").padding().contextMenu {
                Button("Pin place") { record("Pin") }
            }
        }.environment(\.editMode, $editing)
    }

    private var chrome: some View {
        NavigationStack {
            Text(result)
                .navigationTitle("Trip").navigationBarTitleDisplayMode(.inline)
                .toolbar {
                    ToolbarItem(placement: .primaryAction) {
                        Button("Save") { record("Save") }
                    }
                    ToolbarItemGroup(placement: .bottomBar) {
                        Button("Add stop", systemImage: "plus") { record("Add") }
                        Button("Remove stop", systemImage: "minus") { record("Remove") }
                    }
                    ToolbarTitleMenu { Button("Rename trip") { record("Rename") } }
                    ToolbarOverflowMenu { Button("Duplicate trip") { record("Copy") } }
                }
                .safeAreaBar(edge: .top) {
                    Button("Preview trip") { record("Preview") }.buttonStyle(.glass)
                }
        }
    }

    private func shown(_ name: String) -> Binding<Bool> {
        Binding(get: { showing == name }, set: { visible in
            if visible { showing = name }
            else if showing == name { showing = "" }
        })
    }

    private var dialogs: some View {
        VStack(spacing: 32) {
            Text(result)
            Button("Clear stops") { showing = "alert" }
                .alert("Clear stops?", isPresented: shown("alert")) {
                    Button("Keep stops", role: .cancel) {}
                    Button("Clear", role: .destructive) { record("Clear") }
                }
            Button("Remove trip") { showing = "confirm" }
                .confirmationDialog("Remove trip?", isPresented: shown("confirm"), titleVisibility: .visible) {
                    Button("Remove", role: .destructive) { record("Remove") }
                }
            Button("Choose detail") { showing = "popover" }
                .popover(isPresented: shown("popover")) {
                    Button("Show hills") { showing = ""; record("Hills") }
                        .padding().presentationCompactAdaptation(.popover)
                }
        }.buttonStyle(.glass)
    }

    private var panels: some View {
        NavigationStack {
            VStack(spacing: 28) {
                Text(result)
                Button("Show inspector") { showing = "inspector" }
                Button("Show sheet") { showing = "sheet" }
                Button("Show map") { showing = "cover" }
            }
            .buttonStyle(.glass)
            .navigationTitle("Journey")
        }
        .inspector(isPresented: shown("inspector")) {
            Button("Close inspector") { showing = ""; record("Inspector") }
        }
        .sheet(isPresented: shown("sheet")) {
            VStack(spacing: 32) {
                Text(detent == .large ? "Expanded details" : "Details")
                Button("Close sheet") { showing = ""; record("Sheet") }
            }
            .presentationDetents([.height(280), .large], selection: $detent)
            .presentationDragIndicator(.visible)
        }
        .fullScreenCover(isPresented: shown("cover")) {
            Button("Close map") { showing = ""; record("Map") }
        }
    }

    private var travel: some View {
        ScrollViewReader { scroll in
            VStack {
                Text(result)
                HStack {
                    Button("Top") { scroll.scrollTo(0, anchor: .top) }
                    Button("End") { scroll.scrollTo(39, anchor: .bottom) }
                }
                ScrollView {
                    LazyVStack(spacing: 0) {
                        ForEach(0..<40, id: \.self) { index in
                            Text("Mile \(index)").frame(maxWidth: .infinity, minHeight: 68)
                        }
                    }
                }.accessibilityIdentifier("miles")
                .refreshable { record("Refresh") }
            }
        }
    }

    private struct Site: Identifiable {
        let name: String
        var children: [Site]? = nil
        var id: String { name }
    }

    private var outline: some View {
        NavigationSplitView {
            List {
                OutlineGroup([Site(name: "Trails", children: [Site(name: "Shore")])], children: \.children) { site in
                    if site.children == nil {
                        NavigationLink(site.name) { Text("Shore details") }
                    } else {
                        Text(site.name)
                    }
                }
            }.navigationTitle("Routes")
        } detail: {
            Text("Choose a route")
        }
    }

    private var table: some View {
        VStack {
            Text("Selected " + (selected ?? "none"))
            Table(of: Site.self, selection: $selected) {
                TableColumn("Place", value: \.name)
                TableColumn("Initial") { site in Text(site.name.prefix(1)) }
            } rows: {
                DisclosureTableRow(Site(name: "Route"), isExpanded: $expanded) {
                    TableRow(Site(name: "Shore"))
                }
                TableRow(Site(name: "Pine"))
            }
        }
    }

    private var searchOptions: some View {
        NavigationStack {
            List {
                Text("Scope \(scope), query \(keyword)")
                if scope == 0 { Text("Lagoon route") }
                Text("Local route")
            }
            .navigationTitle("Trips")
            .searchable(text: $keyword, placement: .navigationBarDrawer(displayMode: .always))
            .searchSuggestions {
                if keyword == "La" { Text("Lagoon suggestion").searchCompletion("Lagoon") }
            }
            .searchScopes($scope, activation: .onSearchPresentation) {
                Text("All").tag(0)
                Text("Nearby").tag(1)
            }
        }
    }

    private var dates: some View {
        VStack {
            if showing.isEmpty {
                DatePicker("Departure", selection: $day, displayedComponents: .date)
                    .datePickerStyle(.graphical)
                Text("Day \(Calendar.current.component(.day, from: day))")
                Button("Choose dates") { showing = "multiple" }
            } else {
                MultiDatePicker("Return dates", selection: $days)
                    .fixedSize(horizontal: false, vertical: true)
                Text("Selected days \(days.count)")
            }
        }.padding().frame(maxWidth: 400)
    }

    private var tabs: some View {
        VStack {
            Text(result)
            TabView(selection: $tab) {
                Tab("Map", systemImage: "map", value: 0) { Text("Map panel") }
                TabSection("Library") {
                    Tab("Saved", systemImage: "bookmark", value: 1) { Text("Saved panel") }
                    Tab("Recent", systemImage: "clock", value: 2) { Text("Recent panel") }
                }
            }
            .tabViewStyle(.sidebarAdaptable)
            .tabViewBottomAccessory {
                Button("Mark destination") { record("Tab \(tab)") }
            }
        }
    }

    private var form: some View {
        Form {
            Section("Trip") {
                ColorPicker("Marker", selection: $color)
                    .onChange(of: color) { result = "Color changed" }
                Button("Import notes") { showing = "import" }
                    .fileImporter(isPresented: shown("import"), allowedContentTypes: [.plainText],
                                  allowsMultipleSelection: false) { _ in
                        record("Imported")
                    } onCancellation: {
                        record("Cancelled")
                    }
                Text(result)
            }
            Section("Waypoints") {
                ForEach(0..<40, id: \.self) { index in Text("Site \(index)") }
            }
        }
    }
}

// Keep the controls in one native scroll view. The timing and starting-point
// cases add a passive observer to the window. No case writes a scroll position.
private struct TrackingPage: View {
    @State private var alerts = false
    @State private var range = 1
    @State private var level = 50.0
    @State private var changes = 0
    @State private var starts = 0
    @State private var ends = 0
    @State private var events = ""
    private let test = ProcessInfo.processInfo.environment["CATALOG_TEST_CASE"]
    private var recordEvents: Bool { test == "testScrollOrigins" || test == "testScrollDistance" }

    var body: some View {
        VStack(spacing: 8) {
            Text("Alerts \(alerts ? 1 : 0), range \(range), level \(Int(level))")
                .accessibilityIdentifier("bindings")
                .accessibilityValue(events)
            TrackingStatus(changes: changes, starts: starts, ends: ends,
                           enabled: test == "testScrollTiming" || recordEvents)
            ScrollView {
                VStack(spacing: 40) {
                    Text("Route controls").font(.headline)
                    Toggle("Depth alerts", isOn: $alerts).labelsHidden()
                        .onChange(of: alerts) {
                            changes += 1
                            if recordEvents { events += alerts ? "On " : "Off " }
                        }
                    Picker("Range", selection: $range) {
                        Text("Near").tag(0)
                        Text("Mid").tag(1)
                        Text("Far").tag(2)
                    }.pickerStyle(.segmented)
                        .onChange(of: range) {
                            changes += 1
                            if recordEvents { events += ["Near ", "Mid ", "Far "][range] }
                        }
                    Slider(value: $level, in: 0...100, step: 25, onEditingChanged: { editing in
                        if editing { starts += 1 } else { ends += 1 }
                    }).onChange(of: level) { changes += 1 }
                    ForEach(1...24, id: \.self) { Text("Stop \($0)") }
                }
                .frame(width: 288)
                .padding(.top, 184)
                .frame(maxWidth: .infinity)
            }
        }
    }
}

// Keep contact updates local. Invalidating TrackingPage on release can
// put the picker back at its old value before SwiftUI commits a tap.
private struct TrackingStatus: View {
    let changes: Int
    let starts: Int
    let ends: Int
    let enabled: Bool
    @State private var contact = ""

    var body: some View {
        Text("Changes \(changes), edits \(starts)/\(ends)")
            .font(.caption).accessibilityIdentifier("transitions")
            .accessibilityValue(contact)
            .background {
                if enabled {
                    ScrollClock { contact = $0 }
                }
            }
    }
}

// Observe UITouch timestamps on the test window. This observer never begins
// recognition and cannot prevent a control or scroll recognizer from winning.
private struct ScrollClock: UIViewRepresentable {
    let record: (String) -> Void

    final class ClockView: UIView {
        let clock = Clock(target: nil, action: nil)
        override func didMoveToWindow() {
            super.didMoveToWindow()
            clock.view?.removeGestureRecognizer(clock)
            window?.addGestureRecognizer(clock)
        }
    }

    final class Clock: UIGestureRecognizer {
        var record: ((String) -> Void)?
        var down: TimeInterval = 0
        var start = CGPoint.zero
        var sample: [String: Double] = [:]
        override func canPrevent(_ other: UIGestureRecognizer) -> Bool { false }
        override func canBePrevented(by other: UIGestureRecognizer) -> Bool { false }

        override func touchesBegan(_ touches: Set<UITouch>, with event: UIEvent) {
            guard let touch = touches.first else { return }
            down = touch.timestamp
            start = touch.location(in: view)
            sample = ["origin": down, "x": start.x, "y": start.y]
        }

        override func touchesMoved(_ touches: Set<UITouch>, with event: UIEvent) {
            guard let touch = touches.first else { return }
            let point = touch.location(in: view)
            let distance = hypot(point.x - start.x, point.y - start.y)
            for step in [1, 10, 17] where distance >= CGFloat(step) {
                let key = "at\(step)Ms"
                if sample[key] == nil { sample[key] = (touch.timestamp - down) * 1000 }
            }
        }

        override func touchesEnded(_ touches: Set<UITouch>, with event: UIEvent) {
            defer { state = .failed }
            guard let touch = touches.first else { return }
            sample["travelPt"] = start.y - touch.location(in: view).y
            sample["dxPt"] = touch.location(in: view).x - start.x
            sample["endMs"] = (touch.timestamp - down) * 1000
            if let data = try? JSONEncoder().encode(sample) {
                record?(String(decoding: data, as: UTF8.self))
            }
        }

        override func touchesCancelled(_ touches: Set<UITouch>, with event: UIEvent) {
            record?("")
            state = .failed
        }
    }

    func makeUIView(context: Context) -> ClockView {
        let view = ClockView()
        view.isUserInteractionEnabled = false
        view.clock.delaysTouchesBegan = false
        view.clock.delaysTouchesEnded = false
        view.clock.cancelsTouchesInView = false
        view.clock.record = record
        return view
    }
    func updateUIView(_ view: ClockView, context: Context) {}
}
