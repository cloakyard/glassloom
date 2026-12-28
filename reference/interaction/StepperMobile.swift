import SwiftUI

@main
struct StepperMobile: App {
    @State private var value = 10
    private let dark = ProcessInfo.processInfo.arguments.contains("--dark")

    var body: some Scene {
        WindowGroup {
            ZStack {
                (dark ? Color.black : Color.white).ignoresSafeArea()
                Stepper("Quantity", value: $value, in: 0...20, step: 2)
                    .labelsHidden()
            }
            .preferredColorScheme(dark ? .dark : .light)
        }
    }
}
