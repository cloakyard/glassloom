// Sample SwiftUI itself, without conflating display latency with the solver.
// Rows are duration, bounce, start, target, initial velocity, elapsed seconds,
// position in points and velocity in points per second.
import SwiftUI

// The optional input file lets the benchmark time the slider's smooth
// responses using the same reference evaluator as the full matrix.
if CommandLine.arguments.count == 3 && CommandLine.arguments[1] == "--slider" {
    let text = try String(contentsOfFile: CommandLine.arguments[2], encoding: .utf8)
    for line in text.split(separator: "\n") {
        let row = line.split(separator: " ").map { Double($0)! }
        precondition(row.count == 6)
        let spring = Spring(duration: row[0], bounce: row[1])
        let x = spring.value(fromValue: row[2], toValue: row[3], initialVelocity: row[4], time: row[5])
        let v = spring.velocity(fromValue: row[2], toValue: row[3], initialVelocity: row[4], time: row[5])
        precondition(x.isFinite && v.isFinite)
        print(row[0], row[1], row[2], row[3], row[4], row[5], x, v)
    }
    exit(0)
}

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
