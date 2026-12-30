// Static Clear comparison at the two sizes in README.md. Launch with -web for Glassloom.
import SwiftUI
import WebKit

@main
struct Reference: App {
    var body: some Scene {
        WindowGroup {
            Group {
                if CommandLine.arguments.contains("-web") {
                    OfflinePage().ignoresSafeArea()
                } else {
                    NativePage().preferredColorScheme(.dark)
                }
            }
            .statusBarHidden(true)
            .persistentSystemOverlays(.hidden)
        }
    }
}

private struct OfflinePage: UIViewRepresentable {
    func makeUIView(context: Context) -> WKWebView {
        let config = WKWebViewConfiguration()
        let hideMarks = WKUserScript(source: """
            function prepare() {
                if (!document.body.dataset.glInspectReady) return requestAnimationFrame(prepare);
                const marks = document.getElementById("marks");
                if (marks.checked) marks.click();
            }
            prepare();
            """, injectionTime: .atDocumentEnd, forMainFrameOnly: true)
        config.userContentController.addUserScript(hideMarks)
        let view = WKWebView(frame: .zero, configuration: config)
        view.scrollView.isScrollEnabled = false
        view.scrollView.contentInsetAdjustmentBehavior = .never
        view.isOpaque = false
        view.backgroundColor = .black
        let file = Bundle.main.url(forResource: "Aperture", withExtension: "html")!
        view.loadFileURL(file, allowingReadAccessTo: file)
        return view
    }

    func updateUIView(_ view: WKWebView, context: Context) {}
}

private struct NativePage: View {
    private let names = ["Whitewater", "Blue hour", "Spectrum"]
    private let symbols = ["water.waves", "moon.stars", "rainbow"]
    private let assets = ["coast", "river", "prism"]
    private let rows = CommandLine.arguments.contains("-rows")
    private let pad = UIDevice.current.userInterfaceIdiom == .pad
    @State private var scene = 0
    @State private var material = 0
    @State private var shape = 0

    var body: some View {
        TabView(selection: $scene) {
            ForEach(0..<3) { i in
                Tab(names[i], systemImage: symbols[i], value: i) {
                    GeometryReader { geo in
                        let w = geo.size.width, h = geo.size.height
                        let d = min(270, w * 0.64, h * 0.41)
                        ZStack {
                            backdrop(i, size: geo.size)
                            Color.clear.frame(width: d, height: d)
                                .glassEffect(.clear, in: Circle())
                                .position(x: w * 0.54, y: h * 0.42)
                            VStack(spacing: 0) {
                                header
                                Spacer()
                                caption(i, width: w)
                                HStack(spacing: pad ? 10 : 8) {
                                    if rows { glassChoices(width: w) } else { pickers(width: w) }
                                    if pad {
                                        Spacer()
                                        play
                                    }
                                }.padding(.top, pad ? 35 : 16)
                            }
                            .padding(.horizontal, w * (pad ? 0.036 : 0.04))
                            .padding(.top, pad ? (rows ? 6 : w * 0.036) : 62)
                            .padding(.bottom, pad ? w * 0.036 : 104)
                            if !pad { play.position(x: w - 68, y: h - (rows ? 209 : 201)) }
                        }.frame(width: w, height: h)
                    }.ignoresSafeArea()
                }
            }
        }
    }

    private func backdrop(_ i: Int, size: CGSize) -> some View {
        let path = Bundle.main.path(forResource: assets[i], ofType: "jpg")!
        return Image(uiImage: UIImage(contentsOfFile: path)!)
            .resizable().scaledToFill().frame(width: size.width, height: size.height).clipped()
            .overlay {
                LinearGradient(stops: [
                    .init(color: Color(red: 0, green: 16/255, blue: 30/255).opacity(71/255), location: 0),
                    .init(color: .clear, location: 0.24),
                    .init(color: .clear, location: 0.54),
                    .init(color: Color(red: 1/255, green: 9/255, blue: 21/255).opacity(174/255), location: 1)
                ], startPoint: .top, endPoint: .bottom)
            }
    }

    private var header: some View {
        HStack {
            HStack(spacing: pad ? 10 : 7) {
                Image(systemName: "camera.aperture").font(.system(size: pad ? 28 : 25))
                Text("Aperture").font(.system(size: pad ? 20 : 18, weight: .semibold))
            }
            .padding(.leading, pad ? 14 : 12).padding(.trailing, pad ? 20 : 15)
            .frame(height: pad ? (rows ? 52 : 54) : 50).glassEffect()
            Spacer()
            HStack(spacing: 2) {
                ForEach(["arrow.counterclockwise", "slider.horizontal.3", "arrow.up.left.and.arrow.down.right"], id: \.self) { name in
                    Button {} label: { Image(systemName: name).frame(width: 44, height: 44) }
                }
            }.font(.system(size: 20)).buttonStyle(.plain).padding(pad ? (rows ? 4 : 5) : 3).glassEffect(.regular.interactive())
        }
    }

    private func caption(_ i: Int, width: CGFloat) -> some View {
        VStack(alignment: .leading, spacing: 6) {
            HStack(spacing: pad ? 12 : 9) {
                Text("0" + String(i + 1))
                Rectangle().frame(width: pad ? 46 : 35, height: 1).opacity(0.6)
                Text("03").opacity(0.8)
            }
            .padding(.leading, 4).font(.system(size: pad ? 13 : 12, weight: .semibold)).monospacedDigit().tracking(1)
            Text(names[i]).font(.system(size: width * (pad ? 0.058 : 0.11), weight: .medium))
                .tracking(pad ? -2.9 : -1.8)
        }.frame(maxWidth: .infinity, alignment: .leading)
    }

    @ViewBuilder private func pickers(width: CGFloat) -> some View {
        Picker("Material", selection: $material) {
            Text("Clear").tag(0)
            Text("Regular").tag(1)
            Text("Frosted").tag(2)
        }
        .pickerStyle(.segmented).frame(width: pad ? width * 0.22 : nil)
        .padding(.horizontal, pad ? 8 : 5).frame(height: pad ? 60 : 54).glassEffect()
        Picker("Shape", selection: $shape) {
            Image(systemName: "circle").tag(0)
            Image(systemName: "square").tag(1)
            Image(systemName: "capsule").tag(2)
        }
        .pickerStyle(.segmented).frame(width: 132).padding(.horizontal, pad ? 8 : 5)
        .frame(height: pad ? 60 : 54).glassEffect()
    }

    @ViewBuilder private func glassChoices(width: CGFloat) -> some View {
        let height: CGFloat = !pad && width >= 380 ? 54 : 44
        ChoiceGroup(name: "Material", choices: ["Clear", "Regular", "Frosted"], icons: [],
                    selection: $material, cellHeight: height)
            .frame(width: pad ? width * 0.22 + 16 : nil)
        ChoiceGroup(name: "Shape", choices: ["Circle", "Tile", "Capsule"], icons: ["circle", "square", "capsule"],
                    selection: $shape, cellHeight: height)
            .frame(width: 140)
    }

    private var play: some View {
        Button {} label: {
            Label("Play", systemImage: "play.fill").font(.system(size: 15, weight: .semibold)).frame(height: rows ? (pad ? 22 : 32) : 34)
        }.buttonStyle(.glass).controlSize(.large)
    }
}

private struct ChoiceGroup: View {
    let name: String
    let choices: [String]
    let icons: [String]
    @Binding var selection: Int
    let cellHeight: CGFloat
    @Namespace private var movement
    @Environment(\.accessibilityReduceMotion) private var reduced

    var body: some View {
        HStack(spacing: 0) {
            ForEach(choices.indices, id: \.self) { i in
                Button {
                    withAnimation(reduced ? nil : .snappy(duration: 0.30)) { selection = i }
                } label: {
                    Group {
                        if icons.isEmpty {
                            Text(choices[i]).font(.system(size: cellHeight == 54 ? 14 : 15, weight: .semibold))
                                .lineLimit(1).minimumScaleFactor(0.8)
                        } else {
                            Image(systemName: icons[i]).font(.system(size: 20, weight: .medium))
                        }
                    }
                    .foregroundStyle(i == selection ? Color(uiColor: .systemCyan) : Color.primary)
                    .frame(minWidth: 44, maxWidth: .infinity).frame(height: cellHeight)
                    .contentShape(.rect)
                    .background {
                        if selection == i {
                            Capsule().fill(.black.opacity(0.45))
                                .matchedGeometryEffect(id: "selection", in: movement)
                        }
                    }
                }.buttonStyle(.plain)
            }
        }
        .padding(4).glassEffect(.regular, in: Capsule())
        .accessibilityRepresentation {
            Picker(name, selection: $selection) {
                ForEach(choices.indices, id: \.self) { i in Text(choices[i]).tag(i) }
            }.pickerStyle(.segmented)
        }
    }
}
