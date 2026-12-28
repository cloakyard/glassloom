import SwiftUI

/// Shared by the pointer and touch fixtures. All three controls retain their system styles.
struct InteractionControls: View {
    @ObservedObject var model: InteractionModel
    var studyScheme: ColorScheme? = nil
    var uniformBackdrop = false

    var body: some View {
        ZStack {
            if let scheme = studyScheme, !uniformBackdrop {
                // Vertical steps make it possible to distinguish a refracted
                // edge from a moving translucent fill in the recording.
                let base = scheme == .dark ? 0.16 : 0.83
                Color(white: base).overlay {
                    HStack(spacing: 0) {
                        ForEach(0..<32, id: \.self) { i in
                            Color.blue.opacity(i.isMultiple(of: 2) ? 0.25 : 0).frame(width: 10)
                        }
                    }
                }.accessibilityHidden(true)
            } else {
                Color(red: 0.22, green: 0.56, blue: 0.64)
            }
            Button("Soundings") { model.actions += 1 }
                .buttonStyle(.glass)
                .controlSize(.large)
                .offset(y: -80)
            Picker("Range", selection: $model.selection) {
                Text("Near").tag(0)
                Text("Mid").tag(1)
                Text("Far").tag(2)
            }
            .labelsHidden()
            .pickerStyle(.segmented)
            .frame(width: 252)
            Slider(value: $model.value, in: 0...1, onEditingChanged: { model.sliderEditing = $0 })
                .accessibilityLabel("Distance")
                .frame(width: 252)
                .offset(y: 80)
            Text("Actions \(model.actions), selection \(model.selection), value \(Int((model.value * 100).rounded()))")
                .font(.caption.monospacedDigit())
                .offset(y: 130)
            #if os(iOS)
            Toggle("Depth alerts", isOn: $model.alerts)
                .labelsHidden()
                .toggleStyle(.switch)
                .offset(y: 195)
            #endif
        }
        .ignoresSafeArea()
        .preferredColorScheme(studyScheme ?? .light)
    }
}

final class InteractionModel: ObservableObject {
    @Published var actions = 0
    @Published var alerts = false
    @Published var selection = 0
    @Published var value = 0.25
    // Observing the recognizer must not invalidate the view.
    var sliderEditing = false
}
