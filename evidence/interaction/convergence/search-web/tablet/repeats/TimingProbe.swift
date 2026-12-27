
// Diagnostic only. Attach a passive observer to the fixture window.
// An off-bar strip encodes times in the same movie frame as the tab.
import UIKit

struct TimingProbe: UIViewRepresentable {
    func makeUIView(context: Context) -> TimingHost { TimingHost() }
    func updateUIView(_ view: TimingHost, context: Context) {}
}

final class TimingHost: UIView {
    override func didMoveToWindow() {
        super.didMoveToWindow()
        guard let window, !(window.gestureRecognizers ?? []).contains(where: { $0 is ReturnClock }) else { return }
        let probe = ReturnClock(target: nil, action: nil)
        probe.cancelsTouchesInView = false
        probe.delaysTouchesBegan = false
        probe.delaysTouchesEnded = false
        window.addGestureRecognizer(probe)
    }
}

final class ReturnClock: UIGestureRecognizer {
    private var contact = 0.0, received = 0.0
    private var up = 4095
    private var link: CADisplayLink?
    private var cells: [CALayer] = []

    override func canPrevent(_ other: UIGestureRecognizer) -> Bool { false }
    override func canBePrevented(by other: UIGestureRecognizer) -> Bool { false }

    override func touchesBegan(_ touches: Set<UITouch>, with event: UIEvent) {
        guard let touch = touches.first, let view,
              abs(touch.location(in: view).x - 304) < 5 else {
            state = .failed
            return
        }
        received = CACurrentMediaTime()
        contact = touch.timestamp
        up = 4095
        if cells.isEmpty {
            for i in 0..<48 {
                let cell = CALayer()
                cell.frame = CGRect(x: 290 + (i % 12) * 20, y: 112 + (i / 12) * 8, width: 20, height: 8)
                cell.zPosition = 1000
                view.layer.addSublayer(cell)
                cells.append(cell)
            }
        }
        paint(received, target: nil)
        let display = CADisplayLink(target: self, selector: #selector(tick))
        display.add(to: .main, forMode: .common)
        link = display
    }

    override func touchesEnded(_ touches: Set<UITouch>, with event: UIEvent) {
        up = milliseconds(CACurrentMediaTime() - received)
        state = .failed
    }

    private func milliseconds(_ delta: Double) -> Int {
        max(0, min(4094, Int((delta * 1000).rounded())))
    }

    @objc private func tick(_ display: CADisplayLink) {
        let now = CACurrentMediaTime()
        if now - received > 1 {
            display.invalidate()
            link = nil
        } else {
            paint(now, target: display.targetTimestamp)
        }
    }

    private func paint(_ now: Double, target: Double?) {
        let times = [milliseconds(now - contact), milliseconds(now - received),
                     target.map { milliseconds($0 - received) } ?? 4095, up]
        CATransaction.begin()
        CATransaction.setDisableActions(true)
        for (i, cell) in cells.enumerated() {
            let on = (times[i / 12] >> (i % 12)) & 1
            cell.backgroundColor = (on == 0 ? UIColor.black : UIColor.white).cgColor
        }
        CATransaction.commit()
    }
}
