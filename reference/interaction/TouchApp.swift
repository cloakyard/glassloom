import SwiftUI
import UIKit

// The marker occupies eight points in the lower left. It observes delivered touches
// without installing a recognizer on any control. The movie includes it for alignment.
final class TouchApplication: UIApplication {
    private let marker = CALayer()
    private let probe = CALayer()
    private let sequence = CALayer()
    private let picker = ProcessInfo.processInfo.environment["GLASS_TOUCH_PICKER"] == "1"
    private let tabPosition = ProcessInfo.processInfo.environment["GLASS_TOUCH_TABS"] == "1"
    private let handoff = ProcessInfo.processInfo.environment["GLASS_TOUCH_HANDOFF"] == "1"
    private let buttons = ProcessInfo.processInfo.environment["GLASS_TOUCH_BUTTONS"] == "1"
    private let sliderRetaps = ProcessInfo.processInfo.environment["GLASS_TOUCH_SLIDER_RETAPS"] == "1"
    private var contactProbe: Bool { buttons || handoff || sliderRetaps }
    private var quantity = 0
    var scrollY: CGFloat = 0
    private let stepper = ProcessInfo.processInfo.environment["GLASS_TOUCH_STEPPER"] == "1"
    private struct Step: Encodable {
        let elapsed: TimeInterval
        let value: Int
    }
    private var steps = [Step]()
    private var stepOrigin: TimeInterval = 0
    func observeStep(_ value: Int) {
        quantity = value
        steps.append(Step(elapsed: ProcessInfo.processInfo.systemUptime - stepOrigin, value: value))
    }

    private struct Bindings: Encodable {
        let actions: Int?
        let quantity: Int?
        let scrollY: CGFloat?
        let slider: Double
        let sliderEditing: Bool
        let selection: Int
        let alerts: Bool
    }
    private struct Reading: Encodable {
        let elapsed: TimeInterval
        let bindings: Bindings
    }
    // Only the standard portrait controls study enables these slider readings.
    // Like the contact clock, seconds are relative to the down event timestamp.
    fileprivate weak var sliderStudy: InteractionModel?
    private struct SliderReading: Encodable {
        let seconds: TimeInterval
        let value: Double
        let editing: Bool
    }
    private var sliderFrames = [SliderReading]()
    private var sliderLink: CADisplayLink?
    private var sliderUntil = TimeInterval.infinity

    private func sliderReading(_ model: InteractionModel, since origin: TimeInterval) -> SliderReading {
        SliderReading(seconds: ProcessInfo.processInfo.systemUptime - origin,
                      value: model.value, editing: model.sliderEditing)
    }

    // Observe the binding at callback time. This does not measure presentation
    // or require invalidating the view or adding any visible marker.
    @objc private func observeSlider(_ link: CADisplayLink) {
        guard link === sliderLink, let sliderStudy else { return link.invalidate() }
        let sample = sliderReading(sliderStudy, since: down)
        sliderFrames.append(sample)
        if sample.seconds >= sliderUntil {
            link.invalidate()
            sliderLink = nil
        }
    }

    private struct Contact: Encodable {
        let origin: TimeInterval?
        let tapCount: Int?
        let seconds: TimeInterval
        let x, y: CGFloat
        let phase: String
        let bindings: Bindings?
        let delivered: TimeInterval?
        var beforeDispatch: SliderReading?
        var sliderFrames: [SliderReading]?
        var steps: [Step]?
        var pressMotion: [Reading]?
        var afterRelease: Reading?
        var releaseMotion: [Reading]?
    }
    private var samples = [Contact]()
    private var gesture = 0
    private var down: TimeInterval = 0

    private func read(_ model: InteractionModel) -> Bindings {
        Bindings(actions: contactProbe ? model.actions : nil,
                 quantity: handoff ? quantity : stepper ? model.actions : nil,
                 scrollY: handoff ? scrollY : nil,
                 slider: model.value, sliderEditing: model.sliderEditing,
                 selection: model.selection, alerts: model.alerts)
    }

    private func save(_ points: [Contact], to file: URL) {
        DispatchQueue.global(qos: .utility).async {
            do { try JSONEncoder().encode(points).write(to: file, options: .atomic) }
            catch { fatalError("Cannot record gesture: \(error)") }
        }
    }

    // The movie can drop or repeat frames. The phase color identifies
    // press vs release and the adjacent marker indexes that phase's clock.
    private func stamp(_ index: Int) {
        CATransaction.begin()
        CATransaction.setDisableActions(true)
        probe.frame = CGRect(x: 32 + 6 * CGFloat(index), y: marker.frame.minY, width: 6, height: 8)
        probe.backgroundColor = UIColor.magenta.cgColor
        if probe.superlayer == nil { marker.superlayer?.addSublayer(probe) }
        CATransaction.commit()
    }

    private func observePress(_ model: InteractionModel) {
        let start = down, received = ProcessInfo.processInfo.systemUptime
        samples[0].pressMotion = []
        Task { @MainActor in
            var index = 0
            repeat {
                try? await Task.sleep(for: .milliseconds(16))
                // The first move takes the probe back for its x coordinate.
                guard self.down == start, self.samples.count == 1 else { return }
                let elapsed = ProcessInfo.processInfo.systemUptime - received
                let sample = Reading(elapsed: elapsed, bindings: self.read(model))
                self.samples[0].pressMotion?.append(sample)
                self.stamp(index)
                index += 1
                if elapsed >= 0.4 { return }
            } while !Task.isCancelled
        }
    }

    override func sendEvent(_ event: UIEvent) {
        if stepper || handoff, let touch = event.allTouches?.first, touch.phase == .began {
            stepOrigin = touch.timestamp
            steps.removeAll(keepingCapacity: true)
        }
        let before: SliderReading?
        if let sliderStudy, let touch = event.allTouches?.first,
           touch.phase == .began || sliderLink != nil {
            before = sliderReading(sliderStudy, since: touch.phase == .began ? touch.timestamp : down)
        } else {
            before = nil
        }
        super.sendEvent(event)
        guard let touch = event.allTouches?.first, let window = touch.window else { return }
        let model = (window.windowScene?.delegate as? InteractionScene)?.studyModel
        let bindings = model.map { read($0) }
        let observed = ProcessInfo.processInfo.systemUptime
        let color: UIColor, phase: String
        switch touch.phase {
        case .began:
            color = .red
            phase = "down"
            probe.removeFromSuperlayer()
            down = touch.timestamp
            samples.removeAll(keepingCapacity: true)
            sliderLink?.invalidate()
            sliderLink = nil
            if sliderStudy != nil && abs(touch.location(in: window).y - window.bounds.midY - 80) <= 22 {
                sliderFrames.removeAll(keepingCapacity: true)
                sliderUntil = .infinity
                let link = CADisplayLink(target: self, selector: #selector(observeSlider(_:)))
                sliderLink = link
                link.add(to: .main, forMode: .common)
            }
        case .moved:
            if contactProbe { probe.removeFromSuperlayer() }
            color = .green
            phase = "move"
        case .ended, .cancelled:
            if contactProbe { probe.removeFromSuperlayer() }
            color = .blue
            phase = touch.phase == .ended ? "up" : "cancel"
        default: return
        }
        // One timestamp per delivered event. Coalesced contacts are kept in
        // their original order. Predictions must never count as observations.
        let contacts = touch.phase == .moved ? event.coalescedTouches(for: touch) ?? [touch] : [touch]
        // super.sendEvent has delivered this event to the controls. A binding
        // read here belongs only to the last sample of the packet. Earlier
        // positions have no independently observed value or presentation time.
        let delivered = observed - down
        if sliderLink != nil && (phase == "up" || phase == "cancel") {
            sliderUntil = delivered + 0.1
        }
        for (index, point) in contacts.enumerated() {
            let position = point.location(in: window)
            let last = index == contacts.count - 1
            samples.append(Contact(origin: contactProbe && phase == "down" ? down : nil,
                                   tapCount: (handoff || sliderRetaps) && phase == "down" ? touch.tapCount : nil,
                                   seconds: point.timestamp - down, x: position.x, y: position.y,
                                   phase: phase, bindings: last ? bindings : nil,
                                   delivered: last ? delivered : nil,
                                   beforeDispatch: last && sliderLink != nil ? before : nil))
        }
        CATransaction.begin()
        CATransaction.setDisableActions(true)
        marker.frame = CGRect(x: 16, y: window.bounds.midY + 225, width: 8, height: 8)
        marker.backgroundColor = color.cgColor
        if marker.superlayer == nil { window.layer.addSublayer(marker) }
        // Keep each frame identifiable when the movie skips an entire
        // tap. The cyan index is zero-based. Only a tab drag needs a
        // separate x-coordinate above the phase marker.
        if (tabPosition || contactProbe || picker) && phase == "down" {
            sequence.frame = CGRect(x: 32 + 6 * CGFloat(gesture), y: marker.frame.minY - 24,
                                    width: 6, height: 6)
            sequence.backgroundColor = UIColor.cyan.cgColor
            if sequence.superlayer == nil { window.layer.addSublayer(sequence) }
        }
        if picker {
            // Index the last sample in each delivered packet, including
            // coalesced moves. A repeated frame keeps the same stamp.
            probe.frame = CGRect(x: 16 + 3 * CGFloat(samples.count - 1), y: marker.frame.minY - 12,
                                 width: 3, height: 6)
            probe.backgroundColor = UIColor.magenta.cgColor
            if probe.superlayer == nil { window.layer.addSublayer(probe) }
        } else if tabPosition, let point = samples.last {
            probe.frame = CGRect(x: point.x - 3, y: marker.frame.minY - 12, width: 6, height: 6)
            probe.backgroundColor = UIColor.magenta.cgColor
            if probe.superlayer == nil { window.layer.addSublayer(probe) }
        }
        CATransaction.commit()
        if tabPosition || contactProbe, phase == "down", let model { observePress(model) }
        if phase == "up" || phase == "cancel" {
            gesture += 1
            let file = URL.documentsDirectory.appendingPathComponent("gesture-\(gesture).json")
            // Freeze writes at lift too. A rapid second contact resets
            // the live step list before the first release probe finishes.
            if handoff { samples[samples.count - 1].steps = steps }
            let points = samples
            guard phase == "up", let model else { return save(points, to: file) }
            // The control can still be editing 100 ms after lift. Observe the
            // binding without posting events or invalidating the SwiftUI view.
            let start = down, released = ProcessInfo.processInfo.systemUptime
            // Editing can lag past the next contact, or start after an
            // entire drag was delivered together. Identify this fixture's
            // rail by its starting position, independent of that state.
            let slider = points.first.map { abs($0.y - window.bounds.midY - 80) <= 22 } == true
            let trackRelease = slider || tabPosition || contactProbe
            let interval: Duration = trackRelease ? .milliseconds(16) : .milliseconds(100)
            let limit: TimeInterval = tabPosition || contactProbe ? 0.4 : 0.6
            Task { @MainActor in
                var result = points
                let last = points.count - 1
                var motion = [Reading]()
                repeat {
                    try? await Task.sleep(for: interval)
                    guard self.down == start else { break }
                    let elapsed = ProcessInfo.processInfo.systemUptime - released
                    let sample = Reading(elapsed: elapsed, bindings: self.read(model))
                    if result[last].afterRelease == nil && elapsed >= 0.1 {
                        result[last].afterRelease = sample
                    }
                    if !trackRelease { break }
                    self.stamp(motion.count)
                    motion.append(sample)
                    if elapsed >= limit { break }
                } while !Task.isCancelled
                // A new tap can interrupt the first release. Preserve its
                // stamped readings without extending into the next press.
                if trackRelease && (self.contactProbe || self.down == start) { result[last].releaseMotion = motion }
                if slider && self.sliderStudy != nil && self.down == start {
                    result[last].sliderFrames = self.sliderFrames
                }
                if (self.stepper || self.handoff) && self.down == start { result[last].steps = self.steps }
                self.save(result, to: file)
            }
        }
    }
}

// Record the binding write itself so several repeats during a quiet hold
// remain distinguishable even without new pointer samples or movie frames.
private struct StepperStudy: View {
    let scheme: ColorScheme
    @ObservedObject var model: InteractionModel

    var body: some View {
        ZStack {
            Color(red: 0.22, green: 0.56, blue: 0.64)
            Stepper("Quantity", value: Binding(get: { model.actions }, set: { value in
                (UIApplication.shared as? TouchApplication)?.observeStep(value)
                model.actions = value
            }), in: -100...100)
            .labelsHidden()
            Text("Quantity \(model.actions)").offset(y: 70)
        }
        .ignoresSafeArea()
        .preferredColorScheme(scheme)
    }
}

// A real scrolling parent arbitrates the drag with both native controls.
// Observe displacement without installing gestures or updating a view.
private struct HandoffStudy: View {
    let scheme: ColorScheme
    @ObservedObject var model: InteractionModel
    @State private var quantity = 0

    private var action: some View {
        Button("Soundings") { model.actions += 1 }
            .buttonStyle(.glass)
            .controlSize(.large)
    }

    var body: some View {
        GeometryReader { proxy in
            ScrollView {
                VStack(spacing: 0) {
                    Color.clear.frame(height: proxy.size.height / 2 - 50)
                    action.accessibilityIdentifier("scrolling").frame(height: 100)
                    Stepper("Quantity", value: Binding(get: { quantity }, set: { value in
                        (UIApplication.shared as? TouchApplication)?.observeStep(value)
                        quantity = value
                    }), in: -100...100)
                    .labelsHidden()
                    .frame(height: 100)
                    Text("Actions \(model.actions), quantity \(quantity)")
                    Color.clear.frame(height: proxy.size.height)
                }
            }
            .overlay {
                action.accessibilityIdentifier("fixed").offset(y: -250)
            }
            .onScrollGeometryChange(for: CGFloat.self) { $0.contentOffset.y + $0.contentInsets.top }
                action: { _, y in (UIApplication.shared as? TouchApplication)?.scrollY = y }
        }
        .background(Color(red: 0.22, green: 0.56, blue: 0.64))
        .ignoresSafeArea()
        .preferredColorScheme(scheme)
    }
}

// Keep size, travel direction and distance independent of action delivery.
// The background is uniform so the movie can distinguish both capsule edges.
private struct ButtonStudy: View {
    let scheme: ColorScheme
    @ObservedObject var model: InteractionModel

    var body: some View {
        ZStack {
            Color(red: 0.22, green: 0.56, blue: 0.64)
            ForEach(Array(["Go", "Soundings", "Save selected locations"].enumerated()), id: \.offset) { i, title in
                Button(title) { model.actions += 1 }
                    .buttonStyle(.glass)
                    .controlSize(.large)
                    .offset(y: CGFloat(i - 1) * 130)
            }
            Text("Actions \(model.actions)").offset(y: 195)
        }
        .ignoresSafeArea()
        .preferredColorScheme(scheme)
    }
}

private struct Stripes: View {
    let scheme: ColorScheme

    var body: some View {
        Color(white: scheme == .dark ? 0.16 : 0.83).overlay {
            HStack(spacing: 0) {
                ForEach(0..<40, id: \.self) { i in
                    Color.blue.opacity(i.isMultiple(of: 2) ? 0.25 : 0).frame(width: 10)
                }
            }
        }.accessibilityHidden(true)
    }
}

// Let SwiftUI choose the bar placement and geometry for each idiom.
// A static backdrop makes a moving lens distinguishable from a page change.
private struct TabStudy: View {
    let scheme: ColorScheme
    @ObservedObject var model: InteractionModel

    let labels: [String]

    private var page: some View {
        Stripes(scheme: scheme).ignoresSafeArea().overlay {
            Text("Current " + labels[model.selection])
        }
    }

    var body: some View {
        TabView(selection: $model.selection) {
            Tab(labels[0], systemImage: "map", value: 0) { page }
            Tab(labels[1], systemImage: "point.topleft.down.to.point.bottomright.curvepath", value: 1) { page }
            Tab(labels[2], systemImage: "bookmark", value: 2) { page }
        }
        .preferredColorScheme(scheme)
    }
}

// Keep both tracks on the same optical chart. The binding reports
// SwiftUI's value independently of the recorded finger position.
private struct SliderStudy: View {
    let scheme: ColorScheme
    @State private var continuous = 0.5
    @State private var stepped = 0.0

    var body: some View {
        ZStack {
            Stripes(scheme: scheme)
            Slider(value: $continuous, in: 0...1)
                .accessibilityLabel("Continuous")
                .frame(width: 252)
                .offset(y: -60)
            Slider(value: $stepped, in: 0...4, step: 1)
                .accessibilityLabel("Stepped")
                .frame(width: 252)
                .offset(y: 60)
            Text(verbatim: "Values \(Int((continuous * 1000).rounded())) \(Int(stepped.rounded()))")
                .font(.caption.monospacedDigit())
                .offset(y: 145)
        }
        .ignoresSafeArea()
        .preferredColorScheme(scheme)
    }
}

// Let SwiftUI choose compact or regular presentations. Keep the chart
// visible behind them and the backing value visible after dismissal.
private struct PresentationStudy: View {
    let scheme: ColorScheme
    @State private var sheet = false
    @State private var alert = false
    @State private var cover = false
    @State private var level = 2

    var body: some View {
        ZStack {
            Stripes(scheme: scheme)
            VStack(spacing: 22) {
                Button("Open sheet") { sheet = true }
                Button("Open alert") { alert = true }
                Button("Open cover") { cover = true }
                Text(verbatim: "Saved \(level)").monospacedDigit()
            }
            .buttonStyle(.glass)
            .controlSize(.large)
        }
        .ignoresSafeArea()
        .preferredColorScheme(scheme)
        .sheet(isPresented: $sheet) {
            VStack(spacing: 18) {
                Text(verbatim: "Level \(level)").font(.headline).monospacedDigit()
                ProgressView(value: Double(level), total: 4).frame(width: 212)
                Stepper("Level", value: $level, in: 0...4).labelsHidden()
                Button("Done") { sheet = false }.buttonStyle(.glassProminent)
            }
            .presentationDetents([.height(260), .large])
            .presentationDragIndicator(.visible)
            .preferredColorScheme(scheme)
        }
        .alert("Reset level?", isPresented: $alert) {
            Button("Keep", role: .cancel) {}
            Button("Reset", role: .destructive) { level = 0 }
        }
        .fullScreenCover(isPresented: $cover) {
            ZStack {
                Stripes(scheme: scheme)
                Button("Close cover") { cover = false }.buttonStyle(.glass).controlSize(.large)
            }
            .ignoresSafeArea()
            .preferredColorScheme(scheme)
        }
    }
}

// Only the native Menu is on the chart. Its anchor stays fixed after
// selection so successive presentations can be compared pixel for pixel.
private struct MenuStudy: View {
    let scheme: ColorScheme
    @State private var selection = "None"

    var body: some View {
        ZStack {
            Stripes(scheme: scheme)
            Menu {
                Button("Contours", systemImage: "map") { selection = "Contours" }
                Button("Relief", systemImage: "mountain.2") { selection = "Relief" }
                Button("Terrain", systemImage: "leaf") { selection = "Terrain" }
                Button("Satellite", systemImage: "globe") { selection = "Satellite" }
                    .disabled(true)
                Divider()
                Button("Reset", systemImage: "arrow.counterclockwise") { selection = "None" }
            } label: {
                Label("Layers", systemImage: "square.3.layers.3d")
            }
            .buttonStyle(.glass)
            .controlSize(.large)
            .accessibilityIdentifier("layers")
            .offset(x: 90, y: -190)
            Text("Selected " + selection).offset(y: 190)
        }
        .ignoresSafeArea()
        .preferredColorScheme(scheme)
    }
}

final class InteractionScene: UIResponder, UIWindowSceneDelegate {
    var window: UIWindow?
    weak var studyModel: InteractionModel?
    func scene(_ scene: UIScene, willConnectTo session: UISceneSession,
               options connectionOptions: UIScene.ConnectionOptions) {
        guard let scene = scene as? UIWindowScene else { return }
        let window = UIWindow(windowScene: scene)
        let study = ProcessInfo.processInfo.environment["GLASS_TOUCH_APPEARANCE"]
        let scheme: ColorScheme? = study.map { $0 == "dark" ? .dark : .light }
        let menu = ProcessInfo.processInfo.environment["GLASS_TOUCH_MENU"] == "1"
        let turns = ProcessInfo.processInfo.environment["GLASS_TOUCH_TAB_TURNS"] == "1"
        let tabs = ProcessInfo.processInfo.environment["GLASS_TOUCH_TABS"] == "1"
        let picker = ProcessInfo.processInfo.environment["GLASS_TOUCH_PICKER"] == "1"
        let sliderRetaps = ProcessInfo.processInfo.environment["GLASS_TOUCH_SLIDER_RETAPS"] == "1"
        let sliders = ProcessInfo.processInfo.environment["GLASS_TOUCH_SLIDERS"] == "1"
        let presentations = ProcessInfo.processInfo.environment["GLASS_TOUCH_PRESENTATIONS"] == "1"
        let buttons = ProcessInfo.processInfo.environment["GLASS_TOUCH_BUTTONS"] == "1"
        let holds = ProcessInfo.processInfo.environment["GLASS_TOUCH_DWELL"]
        let stepper = ProcessInfo.processInfo.environment["GLASS_TOUCH_STEPPER"] == "1"
        let handoff = ProcessInfo.processInfo.environment["GLASS_TOUCH_HANDOFF"] == "1"
        if handoff, let scheme {
            let model = InteractionModel()
            studyModel = model
            window.rootViewController = UIHostingController(rootView: HandoffStudy(scheme: scheme, model: model))
        } else if stepper, let scheme {
            let model = InteractionModel()
            studyModel = model
            window.rootViewController = UIHostingController(rootView: StepperStudy(scheme: scheme, model: model))
        } else if buttons, let scheme {
            let model = InteractionModel()
            studyModel = model
            window.rootViewController = UIHostingController(rootView: ButtonStudy(scheme: scheme, model: model))
        } else if presentations, let scheme {
            window.rootViewController = UIHostingController(rootView: PresentationStudy(scheme: scheme))
        } else if sliders, let scheme {
            window.rootViewController = UIHostingController(rootView: SliderStudy(scheme: scheme))
        } else if tabs, let scheme {
            let model = InteractionModel()
            studyModel = model
            let labels = turns ? ["Map", "Destinations", "Pins"] : ["Map", "Routes", "Saved"]
            window.rootViewController = UIHostingController(rootView: TabStudy(scheme: scheme, model: model, labels: labels))
        } else if menu, let scheme {
            window.rootViewController = UIHostingController(rootView: MenuStudy(scheme: scheme))
        } else {
            let model = InteractionModel()
            if sliderRetaps { model.value = 0.5 }
            if scheme != nil { studyModel = model }
            if scheme != nil && !sliderRetaps {
                (UIApplication.shared as? TouchApplication)?.sliderStudy = model
            }
            window.rootViewController = UIHostingController(rootView: InteractionControls(
                model: model, studyScheme: scheme, uniformBackdrop: picker))
        }
        self.window = window
        window.makeKeyAndVisible()
        var conditions: [String: Any] = [
            "os": ProcessInfo.processInfo.operatingSystemVersionString, "scale": scene.screen.scale,
            "device": ProcessInfo.processInfo.environment["SIMULATOR_MODEL_IDENTIFIER"] ?? UIDevice.current.model,
            "platform": window.traitCollection.userInterfaceIdiom == .pad ? "iPadOS" : "iOS",
            "width": window.bounds.width, "height": window.bounds.height,
            "backdrop": study ?? "uniform",
            "fixture": handoff ? "handoff" : holds != nil ? "dwell" : stepper ? "stepper" : buttons ? "buttons" : presentations ? "presentations" : sliders ? "sliders" : tabs ? "tabs" : menu ? "menu" : "controls",
            "maximumFramesPerSecond": scene.screen.maximumFramesPerSecond,
            "markerY": window.bounds.midY + 229,
            "releaseProbe": studyModel != nil,
            "tabPositionProbe": tabs,
            "tabDirectionProbe": tabs,
            "tabSweepProbe": tabs,
            "tabReleaseProbe": tabs,
            "tabPressProbe": tabs,
            "reduceMotion": UIAccessibility.isReduceMotionEnabled,
            "reduceTransparency": UIAccessibility.isReduceTransparencyEnabled,
            "increaseContrast": window.traitCollection.accessibilityContrast == .high
        ]
        if picker {
            conditions["pickerSampleProbe"] = true
            if ProcessInfo.processInfo.environment["GLASS_PICKER_VALIDATION"] == "1" {
                conditions["pickerValidation"] = true
            }
        }
        if sliderRetaps { conditions["sliderRetaps"] = true }
        if turns { conditions["tabTurnProbe"] = true }
        if let holds {
            conditions["requestedDwellMs"] = holds.split(separator: ",").compactMap { Int($0) }
        }
        let file = URL.documentsDirectory.appendingPathComponent("conditions.json")
        do {
            try JSONSerialization.data(withJSONObject: conditions, options: [.prettyPrinted, .sortedKeys])
                .write(to: file)
        } catch { fatalError("Cannot record touch fixture conditions: \(error)") }
    }
}

@main
final class TouchApp: UIResponder, UIApplicationDelegate {
    static func main() {
        UIApplicationMain(CommandLine.argc, CommandLine.unsafeArgv,
                          NSStringFromClass(TouchApplication.self), NSStringFromClass(TouchApp.self))
    }
    func application(_ application: UIApplication, configurationForConnecting session: UISceneSession,
                     options: UIScene.ConnectionOptions) -> UISceneConfiguration {
        let config = UISceneConfiguration(name: nil, sessionRole: session.role)
        config.delegateClass = InteractionScene.self
        return config
    }
}
