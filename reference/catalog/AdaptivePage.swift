import SwiftUI
import UniformTypeIdentifiers

/// Native adaptive controls and system presentations, reached only by XCTest.
struct AdaptivePage: View {
    let page: String
    @State private var changed = false
    @State private var value = ""
    @State private var loading: URL?
    @State private var moving = false
    @State private var exporting = false
    @State private var source: URL?
    @State private var attempts = 0
    @State private var progress = 0.5

    var body: some View {
        switch page {
        case "arrangement":
            VStack(spacing: 40) {
                ArrangementView {
                    Text("Primary").frame(maxWidth: .infinity, maxHeight: .infinity)
                } secondary: {
                    Text("Companion").frame(maxWidth: .infinity, maxHeight: .infinity)
                }
                .arrangementViewStyle(.split.axes(.horizontal))
                .environment(\.horizontalSizeClass, changed ? .regular : .compact)
                .frame(width: 310, height: 240)
                change
            }
        case "columns":
            VStack {
                change
                Table(of: Stop.self) {
                    TableColumn("Place") { stop in Text(changed ? stop.height : stop.name) }
                    TableColumn("Other") { stop in Text(changed ? stop.name : stop.height) }
                } rows: {
                    TableRow(Stop(name: "Shore", height: "42 m"))
                    TableRow(Stop(name: "Hill", height: "91 m"))
                }
            }
        case "badges":
            VStack {
                change
                List {
                    Text("Trails").badge(changed ? "Pending" : "Reviewed")
                    Text("Reports").badge(changed ? 7 : 0)
                }
            }
        case "arriving":
            VStack(spacing: 32) {
                AsyncImage(url: loading) { phase in
                    switch phase {
                    case .empty: Text("Waiting for content")
                    case .failure: Text("Image unavailable")
                    case .success(let image):
                        image.resizable().frame(width: 160, height: 80)
                            .accessibilityLabel("Two tones")
                    @unknown default: EmptyView()
                    }
                }
                Button("Try invalid data") { loading = URL(string: "data:image/png;base64,AA==") }
                Button("Load locally") {
                    let bytes = UIGraphicsImageRenderer(size: CGSize(width: 16, height: 8)).pngData { ctx in
                        UIColor.black.setFill()
                        ctx.fill(CGRect(x: 0, y: 0, width: 8, height: 8))
                        UIColor.white.setFill()
                        ctx.fill(CGRect(x: 8, y: 0, width: 8, height: 8))
                    }
                    loading = URL(string: "data:image/png;base64," + bytes.base64EncodedString())
                }
            }
        case "border":
            let shape: TextInputBorderShape = changed ? .roundedRectangle : .capsule
            VStack(spacing: 32) {
                TextField("Destination", text: $value)
                    .textFieldStyle(.roundedBorder).textInputBorderShape(shape)
                shape.fill(.white).frame(width: 240, height: 100).background(.black)
                    .accessibilityElement().accessibilityLabel("Input outline")
                change
            }.frame(width: 300)
        case "adjustment":
            VStack(spacing: 24) {
                Text("Level \(Int(progress * 100))")
                Slider(value: $progress, in: 0...1, step: 0.25)
            }.frame(width: 280)
        case "spacing":
            NavigationStack {
                VStack(spacing: 24) {
                    Text("Last action " + value)
                    change
                }.toolbar {
                    ToolbarItem(placement: .bottomBar) {
                        Button("Begin", systemImage: "play") { value = "play" }
                    }
                    ToolbarSpacer(changed ? .flexible : .fixed, placement: .bottomBar)
                    ToolbarItem(placement: .bottomBar) {
                        Button("Finish", systemImage: "stop") { value = "stop" }
                    }
                }
            }
        case "edges":
            NavigationStack {
                ScrollView {
                    VStack(spacing: 0) {
                        Text("Origin")
                        HStack(spacing: 0) {
                            ForEach(0..<100) { index in
                                (index.isMultiple(of: 2) ? Color.white : .black).frame(width: 10)
                            }
                        }.frame(height: 4800)
                    }.frame(maxWidth: .infinity)
                }
                .scrollEdgeEffectStyle(changed ? .hard : .soft, for: .top)
                .navigationTitle("Terrain").navigationBarTitleDisplayMode(.inline)
                .toolbar {
                    ToolbarItem(placement: .primaryAction) {
                        Button("Change edge", systemImage: "line.3.horizontal") { changed.toggle() }
                    }
                }
            }
        case "sharing":
            ShareSamples()
        case "transfers":
            VStack(spacing: 32) {
                Text(value)
                Button("Export route") { exporting = true }
                    .fileExporter(isPresented: $exporting, item: "Lagoon", defaultFilename: "Route") { _ in
                        value = "Export completed"
                    } onCancellation: { value = "Export cancelled" }
                Button("Move route") {
                    // Use only a fresh, disposable marker local to this app.
                    let marker = URL.temporaryDirectory.appendingPathComponent(UUID().uuidString + ".txt")
                    do {
                        try Data("Lagoon".utf8).write(to: marker)
                        source = marker
                        moving = true
                    } catch { value = "Marker unavailable" }
                }
                .fileMover(isPresented: $moving, file: source) { _ in
                    value = "Move completed"
                } onCancellation: {
                    if let source, (try? Data(contentsOf: source)) == Data("Lagoon".utf8) {
                        value = "Move cancelled and source intact"
                        try? FileManager.default.removeItem(at: source)
                    }
                }
            }
        case "creation":
            DocumentLaunchView("Trips", for: [.plainText]) {
                NewDocumentButton("New trip", contentType: .plainText, source: .init(id: "trip")) {
                    await MainActor.run { attempts += 1 }
                    throw CancellationError()
                }
            } onDocumentOpen: { _ in Text("Unexpected document") }
                .overlay(alignment: .bottom) { Text("Attempts \(attempts)").padding().allowsHitTesting(false) }
        default: CommandPage(page: page)
        }
    }

    private var change: some View {
        Button(changed ? "Restore" : "Change") { changed.toggle() }.buttonStyle(.glass)
    }

    private struct Stop: Identifiable {
        let name: String
        let height: String
        var id: String { name }
    }
}

// Distinct solid swatches make it possible to measure which artwork the
// system presents when both an image and an icon are supplied.
private struct ShareSamples: View {
    private static func swatch(_ color: UIColor) -> Image {
        Image(uiImage: UIGraphicsImageRenderer(size: CGSize(width: 96, height: 96)).image { ctx in
            color.setFill()
            ctx.fill(CGRect(x: 0, y: 0, width: 96, height: 96))
        })
    }

    private let picture = swatch(UIColor(red: 0.04, green: 0.46, blue: 0.82, alpha: 1))
    private let icon = swatch(UIColor(red: 0.89, green: 0.23, blue: 0.11, alpha: 1))

    var body: some View {
        VStack(spacing: 24) {
            ShareLink(item: "Lagoon", preview: SharePreview("Blue inlet", image: picture)) {
                Label("Share route", systemImage: "square.and.arrow.up")
            }
            ShareLink(item: "Lagoon", preview: SharePreview("West jetty", icon: icon)) {
                Text("Share icon")
            }
            ShareLink(item: "Lagoon", preview: SharePreview("Evening on the bay", image: picture, icon: icon)) {
                Text("Share both")
            }
            ShareLink(item: "Lagoon") { Text("Share text") }
            ShareLink(item: URL(string: "https://lagoon.invalid/trips")!) { Text("Share URL") }
        }
    }
}
