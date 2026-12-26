// Sample SwiftUI itself, without conflating display latency with the solver.
// Rows are duration, bounce, start, target, initial velocity, elapsed seconds,
// position in points and velocity in points per second.
import SwiftUI

// Include the exact response fitted to the desktop switch. Its damped
// angular frequency is 9.2 rad/s with an exponential decay of 8.4/s.
let omega = hypot(8.4, 9.2)
// A highly elastic press still carries velocity through a long hold.
for (duration, bounce) in [(0.35, 0.0), (0.5, 0.15), (0.35, 0.30),
                           (2 * Double.pi / omega, 1 - 8.4 / omega), (0.245, 0.90)] {
    let spring = Spring(duration: duration, bounce: bounce)
    let runs: [(Double, Double, Double)] = [
        (32, 4, 0), (4, 32, 75), (44, 0, 320), (0, 0, -90)
    ]
    for (start, end, velocity) in runs {
        // The even ticks also cover 60 Hz. Include the last rest sample
        // and an interruption between refreshes.
        let times = (0...120).map { Double($0) / 120 } + [0.093, 0.147, 2.0]
        for t in times {
            let x = spring.value(fromValue: start, toValue: end, initialVelocity: velocity, time: t)
            let v = spring.velocity(fromValue: start, toValue: end, initialVelocity: velocity, time: t)
            precondition(x.isFinite && v.isFinite)
            print(duration, bounce, start, end, velocity, t, x, v)
        }
    }
}
