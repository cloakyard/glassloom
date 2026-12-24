import AVFoundation
import ImageIO
import SwiftUI

// A native control for the same scene. SwiftUI supplies the material,
// hit testing, tab selection, press behavior and spring on this side.
private struct Song: Identifiable {
    let id: Int
    let name: String
    let artist: String
    let file: String
    let seconds: Double
    let art: CGImage
    let landscape: CGImage
}

private func artwork(_ name: String) -> CGImage {
    guard let url = Bundle.main.url(forResource: name, withExtension: "webp"),
          let source = CGImageSourceCreateWithURL(url as CFURL, nil),
          let image = CGImageSourceCreateImageAtIndex(source, 0, nil)
    else { fatalError("Build the Orbit project with its bundled artwork") }
    return image
}

private func tile(_ image: CGImage, _ index: Int) -> CGImage {
    let side = image.width / 2
    return image.cropping(to: CGRect(x: index % 2 * side, y: index / 2 * side, width: side, height: side))!
}

@MainActor
private final class Music: NSObject, ObservableObject, AVAudioPlayerDelegate {
    // Crops retain their parent. Share the two source images across all songs.
    let songs: [Song] = {
        let camp = artwork("camp"), woods = artwork("woodland")
        return [
            Song(id: 0, name: "First Light", artist: "June Vale", file: "light", seconds: 44, art: tile(camp, 0), landscape: tile(woods, 1)),
            Song(id: 1, name: "Blue Hour", artist: "June Vale", file: "hour", seconds: 40, art: tile(camp, 1), landscape: tile(woods, 3)),
            Song(id: 2, name: "Canopy", artist: "The Quiet Sea", file: "canopy", seconds: 28, art: tile(woods, 0), landscape: tile(woods, 2))
        ]
    }()
    @Published var index = 0
    @Published var playing = false
    @Published var favorites = Set<Int>()
    @Published var shuffle = false
    @Published var repeating = false { didSet { player?.numberOfLoops = repeating ? -1 : 0 } }
    @Published var failure = false
    private var history: [Int] = []
    private var player: AVAudioPlayer?
    var current: Song { songs[index] }
    var duration: Double { player?.duration ?? 1 }
    var position: Double {
        get { player?.currentTime ?? 0 }
        set { objectWillChange.send(); player?.currentTime = newValue }
    }

    override init() {
        super.init()
        load(0, play: false)
    }

    func load(_ next: Int, play: Bool, remember: Bool = true) {
        guard let url = Bundle.main.url(forResource: songs[next].file, withExtension: "mp3"),
              let audio = try? AVAudioPlayer(contentsOf: url)
        else { failure = true; return }
        if remember && next != index {
            history.append(index)
            if history.count > 40 { history.removeFirst() }
        }
        player?.stop()
        index = next
        player = audio
        audio.delegate = self
        audio.numberOfLoops = repeating ? -1 : 0
        audio.prepareToPlay()
        playing = play && audio.play()
        failure = play && !playing
    }

    func toggle() {
        guard let player else { load(index, play: true); return }
        if player.isPlaying { player.pause(); playing = false }
        else { playing = player.play(); failure = !playing }
    }

    func skip(back: Bool = false) {
        let step = shuffle ? Int.random(in: 1..<songs.count) : 1
        let next = back ? history.popLast() ?? (index + songs.count - 1) % songs.count : (index + step) % songs.count
        load(next, play: playing, remember: !back)
    }

    nonisolated func audioPlayerDidFinishPlaying(_ audio: AVAudioPlayer, successfully ok: Bool) {
        Task { @MainActor [weak self] in
            guard let self, self.player === audio else { return }
            if ok { self.skip() } else { self.playing = false; self.failure = true }
        }
    }
}

private enum Finish: String, CaseIterable {
    case clear = "Clear", regular = "Regular", frosted = "Frosted", solid = "Solid"
}

private func clock(_ time: Double) -> String {
    String(format: "%d:%02d", Int(time)/60, Int(time)%60)
}

// The native slider always has a live binding, even when audio is paused.
// Only the playhead needs periodic updates. Stop them during a drag and
// whenever the player leaves the screen.
private struct Scrubber: View {
    @ObservedObject var music: Music
    @State private var scrubbing = false
    @State private var playhead = 0.0

    var body: some View {
        let ticking = music.playing && !scrubbing
        let value = Binding<Double>(get: { playhead }, set: { next in
            playhead = next
            if !scrubbing { music.position = next } // keyboard or accessibility
            #if ORBIT_REPLAY
            print("Slider input", next, "tracking", scrubbing)
            if scrubbing { OrbitReplay.preview = next }
            #endif
        })
        VStack(spacing: 0) {
            Slider(value: value, in: 0...music.duration, onEditingChanged: { editing in
                #if ORBIT_REPLAY
                print("Slider tracking", editing, "position", playhead)
                #endif
                if scrubbing && !editing {
                    music.position = playhead
                    #if ORBIT_REPLAY
                    OrbitReplay.seconds = music.position
                    #endif
                }
                scrubbing = editing
            })
            .controlSize(.large).accessibilityLabel("Playback position")
            .frame(height: 44).orbitBounds("slider")
            HStack {
                Text(clock(playhead))
                Spacer()
                Text("−" + clock(max(0, music.duration - playhead)))
            }.font(.system(size: 13).monospacedDigit()).padding(.top, -9)
        }
        .task(id: ticking) {
            guard !scrubbing else { return }
            playhead = music.position
            while ticking && !Task.isCancelled {
                try? await Task.sleep(for: .milliseconds(150))
                guard !Task.isCancelled, !scrubbing else { return }
                playhead = music.position
            }
        }
    }
}

private struct Player: View {
    @ObservedObject var music: Music
    let finish: Finish
    let tab: Int
    let returnToPlayer: () -> Void
    @Environment(\.accessibilityReduceMotion) private var reduced
    @Environment(\.accessibilityReduceTransparency) private var opaque
    @Environment(\.colorScheme) private var appearance
    @GestureState private var offset = CGSize.zero
    @State private var panel = CGSize.zero

    private func travel(_ delta: CGFloat, room: CGFloat) -> CGFloat {
        let edge = max(0, room / 2)
        guard abs(delta) > edge else { return delta }
        let stretch = 26 * tanh((abs(delta) - edge) / 78)
        return delta.sign == .minus ? -(edge + stretch) : edge + stretch
    }

    private var controls: some View {
        let saved = music.favorites.contains(music.index)
        return VStack(spacing: 0) {
            HStack {
                VStack(alignment: .leading, spacing: 3) {
                    Text(music.current.name).font(.system(size: 25, weight: .bold))
                    Text(music.current.artist).font(.system(size: 16)).foregroundStyle(.secondary)
                }
                Spacer()
                Button {
                    if saved { music.favorites.remove(music.index) }
                    else { music.favorites.insert(music.index) }
                } label: {
                    Image(systemName: saved ? "heart.fill" : "heart")
                        .font(.system(size: 21)).foregroundStyle(saved ? Color.pink : .primary)
                        .frame(width: 44, height: 44)
                }.accessibilityLabel(saved ? "Remove favorite" : "Add favorite")
            }
            Scrubber(music: music).id(music.index)
            HStack(spacing: 0) {
                control("shuffle", "Shuffle", music.shuffle) { music.shuffle.toggle() }
                Spacer()
                control("backward.fill", "Previous track") { music.skip(back: true) }
                Spacer()
                Button { music.toggle() } label: {
                    Image(systemName: music.playing ? "pause.fill" : "play.fill")
                        .font(.system(size: 24)).frame(width: 64, height: 64)
                        .foregroundStyle(appearance == .dark ? Color.black : .white)
                        .background(appearance == .dark ? Color.white : Color.black, in: Circle())
                }.accessibilityLabel(music.playing ? "Pause" : "Play")
                Spacer()
                control("forward.fill", "Next track") { music.skip() }
                Spacer()
                control("repeat", "Repeat track", music.repeating) { music.repeating.toggle() }
            }.padding(.top, 12).padding(.horizontal, -6)
        }
        .buttonStyle(.plain)
        .tint(.primary)
    }

    private func control(_ icon: String, _ label: String, _ active: Bool = false, action: @escaping () -> Void) -> some View {
        Button(action: action) {
            Image(systemName: icon).font(.system(size: 20)).frame(width: 44, height: 44)
                .background(.primary.opacity(active ? 0.15 : 0), in: Circle())
        }.accessibilityLabel(label).accessibilityAddTraits(active ? .isSelected : [])
    }

    private func library(height: CGFloat) -> some View {
        let rows = music.songs.filter { tab == 1 || music.favorites.contains($0.id) }
        return VStack(alignment: .leading, spacing: 0) {
            Text(tab == 1 ? "Queue" : "Favorites").font(.system(size: 25, weight: .bold))
                .padding(.bottom, 16)
            ScrollView {
                VStack(spacing: 0) {
                    if rows.isEmpty { Text("Tap the heart on a track to keep it here.") }
                    ForEach(rows) { track in
                        Button {
                            music.load(track.id, play: true)
                            returnToPlayer()
                        } label: {
                            HStack(spacing: 14) {
                                Image(decorative: track.art, scale: 1).resizable()
                                    .frame(width: 49, height: 49).clipShape(.rect(cornerRadius: 10))
                                VStack(alignment: .leading, spacing: 3) {
                                    Text(track.name)
                                    Text(track.artist).font(.system(size: 13)).foregroundStyle(.secondary)
                                }
                                Spacer()
                                Text(clock(track.seconds)).font(.system(size: 13).monospacedDigit())
                            }
                            .padding(.vertical, 8).padding(.horizontal, 5)
                            .background(.primary.opacity(track.id == music.index ? 0.13 : 0),
                                        in: .rect(cornerRadius: 14))
                            .contentShape(.rect)
                        }
                        .accessibilityAddTraits(track.id == music.index ? .isSelected : [])
                    }
                }
            }.scrollBounceBehavior(.basedOnSize)
            Divider()
            HStack {
                Button(action: returnToPlayer) {
                    HStack(spacing: 12) {
                        Image(decorative: music.current.art, scale: 1).resizable()
                            .frame(width: 38, height: 38).clipShape(.rect(cornerRadius: 9))
                        Text(music.current.name).fontWeight(.semibold)
                    }
                }.accessibilityHint("Return to Playing")
                Spacer()
                Button { music.toggle() } label: {
                    Image(systemName: music.playing ? "pause.fill" : "play.fill")
                        .frame(width: 44, height: 44)
                }.accessibilityLabel(music.playing ? "Pause" : "Play")
            }.padding(.top, 15)
        }
        .font(.system(size: 16, weight: .medium))
        .buttonStyle(.plain)
        .frame(height: min(370, max(166, height - 60)))
    }

    private func sleeve(_ side: CGFloat) -> some View {
        ZStack(alignment: .leading) {
            Circle().fill(AngularGradient(colors: [.black, .gray, .black, .black, .gray, .black], center: .center))
                .frame(width: side * 0.97, height: side * 0.97)
                .offset(x: side * (music.playing && !reduced ? 0.27 : 0.25))
            Image(decorative: music.current.art, scale: 1).resizable()
                .frame(width: side, height: side).clipShape(.rect(cornerRadius: side * 0.07))
                .offset(x: music.playing && !reduced ? -side * 0.02 : 0)
        }
        .animation(reduced ? nil : .spring(duration: 0.38, bounce: 0.24), value: music.playing)
        .frame(width: side * 1.22, alignment: .leading).shadow(radius: 7, y: 4)
        .contentShape(.rect)
        .orbitBounds("sleeve")
        .gesture(DragGesture(minimumDistance: 0, coordinateSpace: .global).updating($offset) { gesture, value, _ in
            if !reduced { value = gesture.translation }
        })
    }

    var body: some View {
        GeometryReader { proxy in
            let wide = proxy.size.height < 390 && proxy.size.width >= 510
            let side = max(60, min(278, proxy.size.width * 0.72, proxy.size.height * 0.52,
                                   wide ? 208 : proxy.size.height - 257))
            let shape = RoundedRectangle(cornerRadius: 40, style: .continuous)
            let layout = wide ? AnyLayout(HStackLayout(spacing: 24)) : AnyLayout(VStackLayout(spacing: 22))
            // Keep a single glass surface alive as the selected content changes.
            ZStack {
                if tab == 0 {
                    layout { sleeve(side); controls }
                } else {
                    library(height: proxy.size.height).id(tab)
                }
            }
                .padding(22)
                .frame(maxWidth: wide && tab == 0 ? 640 : 394)
                .background {
                    if opaque || finish == .solid {
                        shape.fill(appearance == .dark ? Color(white: 0.13) : .white)
                    } else if finish == .frosted {
                        shape.fill(.thickMaterial).opacity(0.7)
                    }
                }
                .glassEffect(opaque || finish == .solid ? .identity : finish == .clear ? .clear : .regular, in: shape)
                .shadow(color: .black.opacity(0.16), radius: 20, y: 10)
                .orbitBounds("panel")
                .onGeometryChange(for: CGSize.self) { $0.size } action: { panel = $0 }
                .offset(x: reduced ? 0 : travel(offset.width, room: proxy.size.width - panel.width),
                        y: reduced ? 0 : travel(offset.height, room: proxy.size.height - panel.height))
                .animation(reduced || offset != .zero ? nil : .spring(duration: 0.38, bounce: 0.24), value: offset)
                .frame(maxWidth: .infinity, maxHeight: .infinity)
                .animation(reduced ? nil : .spring(duration: 0.38, bounce: 0.24), value: tab)
        }
    }
}

#if os(macOS)
// macOS places a system TabView above the content. Keep this comparison
// surface in the same bottom slot as the handheld player.
private struct OrbitDock: View {
    static let warmHighlight = Color(red: 1, green: 0.84, blue: 0.67)
    @Binding var selection: Int
    @Environment(\.accessibilityReduceMotion) private var reduced
    @GestureState private var contact: DragGesture.Value?
    private let titles = ["Playing", "Queue", "Favorites"]
    private let symbols = ["waveform", "list.bullet", "heart"]

    private func center(_ width: CGFloat) -> CGFloat {
        let selected = width * (CGFloat(selection) + 0.5)
        guard let contact else { return selected }
        // Keep the grab point inside the capsule. A press on its shoulder
        // must not move the center to the pointer before travel begins.
        let origin = floor(contact.startLocation.x / width)
        let start = width * (origin + 0.5)
        let x = reduced ? width * (floor(contact.location.x / width) + 0.5)
                        : start + contact.translation.width
        return min(2.5 * width, max(width / 2, x))
    }

    private func destination(_ index: Int, width: CGFloat, x: CGFloat, raised: Bool) -> some View {
        let distance = min(1, 2 * abs(x / width - CGFloat(index) - 0.5))
        let focus = 1 - distance * distance * (3 - 2 * distance)
        return Button { selection = index } label: {
            VStack(spacing: 2) {
                Image(systemName: symbols[index]).font(.system(size: 18, weight: .medium))
                Text(titles[index]).font(.system(size: 12, weight: .semibold))
            }
            // The dock can resolve to dark glass below a light player.
            // Tint the material's primary ink so dark lettering stays dark
            // on bright glass and light lettering picks up the warm accent.
            .foregroundStyle(.primary)
            .colorMultiply(Int(x / width) == index ? Self.warmHighlight : .white)
            .scaleEffect(raised ? 1 + 0.14 * focus : 1)
            .animation(reduced ? nil : .spring(duration: 0.23, bounce: 0.24), value: raised)
            .frame(width: width, height: 48).contentShape(.capsule)
        }
        .buttonStyle(.plain)
        .accessibilityAddTraits(selection == index ? .isSelected : [])
    }

    var body: some View {
        GeometryReader { proxy in
            let width = max(1, proxy.size.width / 3)
            let x = center(width)
            let raised = contact != nil && !reduced
            let dragging = abs(contact?.translation.width ?? 0) >= 6
            ZStack(alignment: .leading) {
                Capsule().fill(.primary.opacity(raised ? 0.05 : 0.12))
                    .frame(width: width, height: 48)
                    .glassEffect(raised ? .clear.interactive() : .identity, in: .capsule)
                    .scaleEffect(x: raised ? 1 + 6 / width : 1, y: raised ? 1.125 : 1)
                    .animation(reduced ? nil : .spring(duration: 0.23, bounce: 0.24), value: raised)
                    .offset(x: x - width/2)
                    .animation(reduced || dragging ? nil : .spring(duration: 0.32, bounce: 0.16), value: x)
                    .allowsHitTesting(false)
                HStack(spacing: 0) {
                    ForEach(0..<3, id: \.self) { i in
                        destination(i, width: width, x: x, raised: raised)
                    }
                }
            }
            .contentShape(.rect)
            .simultaneousGesture(DragGesture(minimumDistance: 0)
                .updating($contact) { drag, value, _ in value = drag }
                .onEnded { drag in
                    let point = drag.location
                    let dx = abs(drag.translation.width), dy = abs(drag.translation.height)
                    if dy >= 6 && dy >= dx { return }
                    if CGRect(origin: .zero, size: proxy.size).contains(point) {
                        let target = dx < 6 ? drag.startLocation.x : point.x
                        selection = min(2, max(0, Int(target / width)))
                    }
                })
        }
        .frame(height: 48).padding(4).frame(maxWidth: 378)
        .glassEffect(.regular, in: .capsule)
        .orbitBounds("dock")
    }
}
#endif

private extension View {
    @ViewBuilder func orbitBounds(_ key: String) -> some View {
        #if ORBIT_REPLAY
        onGeometryChange(for: CGRect.self) { $0.frame(in: .global) } action: { OrbitReplay.frames[key] = $0 }
        #else
        self
        #endif
    }
}

struct Orbit: View {
    @StateObject private var music = Music()
    @State private var finish = Finish.regular
    @State private var selection = 0
    #if ORBIT_REPLAY
    @State private var dark = CommandLine.arguments.last != "light"
    #else
    @State private var dark = true
    #endif
    @Environment(\.accessibilityReduceMotion) private var reduced
    @State private var expanded = false

    #if os(macOS)
    private var finishes: some View {
        VStack(alignment: .leading, spacing: 0) {
            Text("Glass").font(.headline).foregroundStyle(.secondary)
                .padding(.horizontal, 14).padding(.vertical, 10)
            ForEach(Finish.allCases, id: \.self) { option in
                Button {
                    finish = option
                    expanded = false
                } label: {
                    HStack {
                        Image(systemName: "checkmark").opacity(finish == option ? 1 : 0)
                        Text(option.rawValue)
                        Spacer()
                    }.padding(.horizontal, 14).frame(height: 44).contentShape(.rect)
                }
                .buttonStyle(.plain)
                .accessibilityAddTraits(finish == option ? .isSelected : [])
            }
        }.font(.system(size: 16, weight: .medium))
        .padding(8).frame(width: 224)
        .glassEffect(.regular, in: .rect(cornerRadius: 26))
        .shadow(color: .black.opacity(0.2), radius: 16, y: 8)
        .onExitCommand { expanded = false }
    }
    #endif

    private func page(_ id: Int) -> some View {
        ZStack {
            GeometryReader { proxy in
                Image(decorative: music.current.landscape, scale: 1).resizable().scaledToFill()
                    .frame(width: proxy.size.width, height: proxy.size.height).clipped()
                    .overlay(LinearGradient(stops: [
                        .init(color: Color(red: 16/255, green: 14/255, blue: 35/255, opacity: 168/255), location: 0),
                        .init(color: Color(red: 17/255, green: 8/255, blue: 24/255, opacity: 24/255), location: 0.3),
                        .init(color: Color(red: 4/255, green: 7/255, blue: 21/255, opacity: 112/255), location: 1)
                    ], startPoint: .top, endPoint: .bottom))
            }.ignoresSafeArea()
            VStack(spacing: 0) {
                HStack(spacing: 10) {
                    Label("Orbit", systemImage: "waveform").font(.system(size: 23, weight: .bold)).foregroundStyle(.white)
                    Spacer()
                    #if os(macOS)
                    Button { expanded.toggle() } label: {
                        Label(finish.rawValue, systemImage: "square.3.layers.3d")
                            .font(.system(size: 15, weight: .semibold)).frame(minWidth: 90, minHeight: 34)
                    }.orbitBounds("finish")
                    #else
                    Menu {
                        Picker("Glass", selection: $finish) {
                            ForEach(Finish.allCases, id: \.self) { Text($0.rawValue).tag($0) }
                        }
                    } label: { Label(finish.rawValue, systemImage: "square.3.layers.3d") }
                    .accessibilityIdentifier("OrbitGlassMenu")
                    #endif
                    Button { dark.toggle() } label: {
                        Image(systemName: dark ? "sun.max" : "moon")
                    }.accessibilityLabel("Switch appearance")
                }.buttonStyle(.glass).controlSize(.large)
                    .frame(height: 44).zIndex(1)
                Player(music: music, finish: finish, tab: id) { selection = 0 }
                #if os(macOS)
                OrbitDock(selection: $selection)
                #endif
                if music.failure { Text("Unable to play the bundled track.").padding().background(.regularMaterial) }
            }.padding(.horizontal, 14).padding(.top, 16).padding(.bottom, 20)
            #if os(macOS)
            .overlay(alignment: .topTrailing) {
                ZStack(alignment: .topTrailing) {
                    if expanded {
                        Color.clear.contentShape(.rect).onTapGesture { expanded = false }
                        finishes
                            .transition(reduced ? .identity : .scale(scale: 0.45, anchor: UnitPoint(x: 0.52, y: 0)).combined(with: .opacity))
                            .orbitBounds("menu")
                            .padding(.top, 68).padding(.trailing, 14)
                    }
                }
            }
            .animation(reduced ? nil : .spring(duration: 0.32, bounce: 0.16), value: expanded)
            #endif
        }
    }

    var body: some View {
        #if os(macOS)
        page(selection).accentColor(dark ? OrbitDock.warmHighlight : Color(red: 0.48, green: 0.11, blue: 0.1))
            .preferredColorScheme(dark ? .dark : .light)
            .environment(\.colorScheme, dark ? .dark : .light)
        #else
        TabView(selection: $selection) {
            Tab("Playing", systemImage: "waveform", value: 0) { page(0) }
            Tab("Queue", systemImage: "list.bullet", value: 1) { page(1) }
            Tab("Favorites", systemImage: "heart", value: 2) { page(2) }
        }.preferredColorScheme(dark ? .dark : .light)
        #endif
    }
}

#if !ORBIT_REPLAY && !ORBIT_WEB_REFERENCE
@main struct OrbitApp: App {
    var body: some Scene {
        WindowGroup {
            Orbit()
                #if os(macOS)
                .frame(minWidth: 360, minHeight: 630)
                #endif
        }
        #if os(macOS)
        .defaultSize(width: 390, height: 724)
        #endif
    }
}
#endif
