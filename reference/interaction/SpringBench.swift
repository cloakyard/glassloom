// Native half of scripts/spring_bench.rs. Parse and construct once, outside both clocks.
import SwiftUI

private struct Input {
    let spring: Spring
    let start, target, initial, time: Double
}

private final class Inputs {
    let rows: [Input]

    init(_ data: UnsafePointer<Double>, _ count: Int) {
        rows = (0..<count).map { i in
            let p = data + 6 * i
            return Input(spring: Spring(duration: p[0], bounce: p[1]),
                         start: p[2], target: p[3], initial: p[4], time: p[5])
        }
    }
}

@_cdecl("spring_inputs")
public func prepare(_ data: UnsafePointer<Double>, _ count: Int) -> UnsafeMutableRawPointer {
    Unmanaged.passRetained(Inputs(data, count)).toOpaque()
}

@_cdecl("spring_release")
public func release(_ handle: UnsafeMutableRawPointer) {
    Unmanaged<Inputs>.fromOpaque(handle).release()
}

@_cdecl("spring_evaluate")
public func evaluate(_ handle: UnsafeMutableRawPointer, _ out: UnsafeMutablePointer<Double>,
                     _ separate: Bool) {
    let inputs = Unmanaged<Inputs>.fromOpaque(handle).takeUnretainedValue()
    // One call over the C boundary per full traversal in either SwiftUI mode.
    for (i, row) in inputs.rows.enumerated() {
        var x = row.start, v = row.initial
        if separate {
            x = row.spring.value(fromValue: row.start, toValue: row.target,
                                 initialVelocity: row.initial, time: row.time)
            v = row.spring.velocity(fromValue: row.start, toValue: row.target,
                                    initialVelocity: row.initial, time: row.time)
        } else {
            row.spring.update(value: &x, velocity: &v, target: row.target, deltaTime: row.time)
        }
        out[2 * i] = x
        out[2 * i + 1] = v
    }
}
