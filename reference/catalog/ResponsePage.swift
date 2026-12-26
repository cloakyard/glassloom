import SwiftUI

/// XCTest changes a proposal, value or source of content through an ordinary
/// button. The tests read native frames, values and pixels after the change.
struct ResponsePage: View {
    let page: String
    @State private var changed = false
    @State private var places = ["Shore", "Pine"]
    @State private var frozen = true

    var body: some View {
        switch page {
        case "indicators": indicators
        case "fitting": fitting
        case "rows": rows
        case "symbols": symbols
        case "tracks": tracks
        case "profiles": profiles
        case "ramp": ramp
        case "ticker": ticker
        case "layers": layers
        case "lazyAxes": lazyAxes
        case "lifecycle": WindowLifecycle()
        case "animations": AnimationResponses()
        default: fatalError("Unknown catalog page \(page)")
        }
    }

    private var change: some View {
        Button(changed ? "Restore" : "Change") { changed.toggle() }
            .buttonStyle(.glass)
    }

    private var indicators: some View {
        let level = changed ? 0.75 : 0.25
        return VStack(spacing: 28) {
            GroupBox {
                VStack(spacing: 24) {
                    ProgressView(value: level)
                        .accessibilityLabel("Distance").accessibilityIdentifier("distance")
                    Gauge(value: level) { Text("Fuel") }.gaugeStyle(.accessoryLinearCapacity)
                        .accessibilityIdentifier("fuel")
                    LabeledContent("Remaining", value: changed ? "25 km" : "75 km")
                    if changed { Text("Destination in range").frame(height: 60) }
                }.padding(.vertical)
            } label: {
                Text("Trip readings")
            }
            change
        }.frame(width: 320)
    }

    private var fitting: some View {
        VStack(spacing: 16) {
            GeometryReader { geometry in
                HStack(alignment: .firstTextBaseline, spacing: 0) {
                    Text("Region")
                    Spacer(minLength: 18)
                    Text("\(Int(geometry.size.width)) pt").monospacedDigit()
                }
            }.frame(height: 24)
            Divider().accessibilityElement().accessibilityLabel("Route divider")
            ViewThatFits(in: .horizontal) {
                Text("Departure from the northern shore").fixedSize()
                Text("Departure").fixedSize()
            }
            Text("Follow the coastal path to the next marked viewpoint.")
                .fixedSize(horizontal: false, vertical: true).accessibilityIdentifier("directions")
            change
        }.frame(width: changed ? 160 : 320)
    }

    private struct Visit: View {
        let name: String
        @State private var visits = 0
        var body: some View {
            Button("\(name) visits \(visits)") { visits += 1 }
        }
    }

    private var rows: some View {
        VStack(spacing: 24) {
            Group {
                Button("Reverse") { places.reverse() }
                Button("Remove all") { places = [] }
            }.disabled(places.isEmpty)
            if places.isEmpty {
                ContentUnavailableView {
                    Label("No waypoints", systemImage: "map")
                } description: {
                    Text("Add a place to start the route.")
                } actions: {
                    Button("Add shore") { places = ["Shore"] }
                }
            } else {
                List {
                    Section {
                        ForEach(places, id: \.self) { Visit(name: $0) }
                    } header: {
                        Text("Destinations")
                    } footer: {
                        Text("Stops \(places.count)")
                    }
                }
            }
        }
    }

    private var symbols: some View {
        VStack(spacing: 28) {
            Image(systemName: "mountain.2.fill").resizable()
                .frame(width: changed ? 88 : 44, height: changed ? 60 : 30)
                .accessibilityLabel("Terrain symbol")
            if changed {
                Label("Terrain layer", systemImage: "mountain.2").labelStyle(.iconOnly)
            } else {
                Label("Terrain layer", systemImage: "mountain.2").labelStyle(.titleAndIcon)
            }
            change
        }
    }

    private var tracks: some View {
        let track = GridItem(.adaptive(minimum: 72), spacing: 8)
        return VStack(spacing: 20) {
            Grid(alignment: .leading, horizontalSpacing: 16, verticalSpacing: 8) {
                GridRow { Text("Place"); Text("Height") }
                GridRow { Text("Pine"); Text("64 m") }
                if changed {
                    GridRow { Text("Northern shoreline"); Text("15 m") }
                }
            }
            LazyVGrid(columns: [track], spacing: 8) {
                ForEach(0..<4) { i in Text("North \(i)").frame(height: 26) }
            }.frame(width: changed ? 144 : 320)
            LazyHGrid(rows: [track], spacing: 8) {
                ForEach(0..<4) { i in Text("East \(i)").frame(width: 66) }
            }.frame(height: changed ? 144 : 240)
            change
        }
    }

    private var profiles: some View {
        VStack(spacing: 20) {
            Grid(horizontalSpacing: 12, verticalSpacing: 16) {
                GridRow {
                    Rectangle().tile("Square edges")
                    RoundedRectangle(cornerRadius: 24).tile("Round edges")
                    UnevenRoundedRectangle(topLeadingRadius: 32).tile("One round edge")
                }
                GridRow {
                    Circle().tile("Circle")
                    Ellipse().tile("Ellipse")
                    Capsule().tile("Capsule")
                }
                GridRow {
                    ConcentricRectangle().tile("Concentric")
                    ContainerRelativeShape().tile("Inherited")
                    Path { path in
                        path.move(to: .zero)
                        path.addLine(to: CGPoint(x: 96, y: 60))
                        path.addLine(to: CGPoint(x: 0, y: 60))
                        path.closeSubpath()
                    }.tile("Triangle")
                }
                GridRow {
                    Canvas { context, size in
                        context.fill(Path(ellipseIn: CGRect(origin: .zero, size: size)), with: .foreground)
                    }.tile("Canvas ellipse")
                    ZStack {
                        Rectangle()
                        Circle().fill(changed ? Color.white : .black).frame(width: 36, height: 36)
                    }.tile("Layers")
                    (changed ? Color.black : .white).tile("Reference")
                }
            }
            .foregroundStyle(changed ? Color.black : .white)
            .padding(12).background(Color(white: 0.5), in: RoundedRectangle(cornerRadius: 20))
            change
        }
    }

    private var ramp: some View {
        let colors: [Color] = changed ? [.white, .black] : [.black, .white]
        return VStack(spacing: 22) {
            LinearGradient(colors: colors, startPoint: .leading, endPoint: .trailing)
                .tile("Linear", width: 240, height: 100)
            RadialGradient(colors: colors, center: .center, startRadius: 0, endRadius: 50)
                .tile("Radial", width: 240, height: 100)
            AngularGradient(colors: colors, center: .center)
                .tile("Angular", width: 240, height: 100)
            MeshGradient(width: 2, height: 2, points: [[0,0], [1,0], [0,1], [1,1]], colors: colors + colors)
                .tile("Mesh", width: 240, height: 100)
            change
        }
    }

    private var layers: some View {
        VStack(spacing: 20) {
            forLayer("Ultra thin", .ultraThin)
            forLayer("Thin", .thin)
            forLayer("Regular", .regular)
            forLayer("Thick", .thick)
            forLayer("Ultra thick", .ultraThick)
            forLayer("Default glass", nil)
            change
        }
    }

    private func forLayer(_ name: String, _ material: Material?) -> some View {
        VStack(spacing: 4) {
            Text(name).font(.caption)
            ZStack {
                HStack(spacing: 0) {
                    ForEach(0..<20) { i in
                        (i.isMultiple(of: 2) ? Color.black : .white).frame(width: 12)
                    }
                }
                if changed {
                    if let material {
                        Rectangle().fill(material)
                    } else {
                        Color.clear.glassEffect(.regular, in: DefaultGlassEffectShape())
                    }
                }
            }.tile("Backdrop " + name, width: 240)
        }
    }

    private var lazyAxes: some View {
        ScrollViewReader { proxy in
            VStack(spacing: 20) {
                ScrollView(.horizontal) {
                    LazyHStack {
                        ForEach(0..<60) { i in
                            Text("East \(i)").frame(width: i.isMultiple(of: 2) ? 90 : 130)
                                .id("E\(i)")
                        }
                    }
                }.frame(width: 300, height: 60)
                ScrollView {
                    LazyVStack {
                        ForEach(0..<60) { i in
                            Text("South \(i)").frame(height: i.isMultiple(of: 2) ? 66 : 44)
                                .id("S\(i)")
                        }
                    }
                }.frame(width: 300, height: 260)
                Button(changed ? "First stops" : "Last stops") {
                    let index = changed ? 0 : 59
                    proxy.scrollTo("E\(index)")
                    proxy.scrollTo("S\(index)")
                    changed.toggle()
                }.buttonStyle(.glass)
            }
        }
    }

    private var ticker: some View {
        VStack(spacing: 24) {
            TimelineView(.animation(minimumInterval: 0.1, paused: frozen)) { context in
                Text("Tick \(Int(context.date.timeIntervalSinceReferenceDate * 10))")
                    .monospacedDigit().accessibilityIdentifier("tick")
            }
            Button(frozen ? "Resume" : "Pause") { frozen.toggle() }.buttonStyle(.glass)
        }
    }
}

private extension View {
    func tile(_ name: String, width: CGFloat = 96, height: CGFloat = 60) -> some View {
        frame(width: width, height: height)
            .containerShape(RoundedRectangle(cornerRadius: 26))
            .accessibilityElement(children: .ignore).accessibilityLabel(name)
    }
}

private struct WindowLifecycle: View {
    @Environment(\.scenePhase) private var phase
    @State private var pinned = false
    @State private var backgrounded = false

    var body: some View {
        VStack(spacing: 20) {
            Text(backgrounded && phase == .active ? "Active again" : "First visit")
            Button(pinned ? "Unpin" : "Pin") { pinned.toggle() }.buttonStyle(.glass)
        }.onChange(of: phase) {
            if phase == .background { backgrounded = true }
        }
    }
}

private struct AnimationResponses: View {
    @State private var triggered = false
    @State private var phase = 0
    @State private var passedHalfway = false
    @State private var returned = false

    var body: some View {
        VStack(spacing: 28) {
            PhaseAnimator([0, 1, 2], trigger: triggered) { step in
                Image(systemName: "location.fill").offset(x: CGFloat(step) * 32)
                    .onChange(of: step) { phase = max(phase, step) }
            } animation: { _ in .linear(duration: 0.2) }
            Text("Highest phase \(phase)")
            KeyframeAnimator(initialValue: 0.0, trigger: triggered) { progress in
                Image(systemName: "map.fill").offset(x: progress * 80)
                    .onChange(of: progress) {
                        if progress > 0.5 { passedHalfway = true }
                        if passedHalfway && progress < 0.1 { returned = true }
                    }
            } keyframes: { _ in
                LinearKeyframe(1.0, duration: 0.35)
                LinearKeyframe(0.0, duration: 0.35)
            }
            Text(returned ? "Returned from peak" : "Waiting for return")
            Button("Animate") { triggered.toggle() }.buttonStyle(.glass)
        }
    }
}
