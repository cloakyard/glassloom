import AppKit
import SwiftUI

// Compare actual line advances with the hidden GPUI example's prepaint bounds.
let styles: [(String, Font, NSFont.TextStyle)] = [
    ("largeTitle", .largeTitle, .largeTitle),
    ("title1", .title, .title1),
    ("title2", .title2, .title2),
    ("title3", .title3, .title3),
    ("headline", .headline, .headline),
    ("body", .body, .body),
    ("callout", .callout, .callout),
    ("subheadline", .subheadline, .subheadline),
    ("footnote", .footnote, .footnote),
    ("caption1", .caption, .caption1),
    ("caption2", .caption2, .caption2),
]
let file = try String(contentsOfFile: CommandLine.arguments[1], encoding: .utf8)
let rows = file.split(separator: "\n").dropFirst().map { $0.split(separator: ",") }
precondition(rows.count == styles.count * 3)
let sample = "Aperture 01 • Água"
print(ProcessInfo.processInfo.operatingSystemVersionString)
print("role,preferred_pt,swiftui_one_line_pt,swiftui_two_lines_pt,advance_pt")
for (name, font, style) in styles {
    let size = NSFont.preferredFont(forTextStyle: style, options: [:]).pointSize
    let line = NSHostingView(rootView: Text(sample).font(font).fixedSize()).fittingSize.height
    let pair = NSHostingView(rootView: Text(sample + "\n" + sample).font(font).fixedSize()).fittingSize.height
    let advance = pair - line
    print("\(name),\(size),\(line),\(pair),\(advance)")
    for scale in [1.0, 1.25, 2.0] {
        let row = rows.first { $0[0] == name && Double($0[1]) == scale }!
        let display = Double(row[2])!
        precondition(Double(row[3]) == size * scale, "Size mismatch for \(name)")
        for column in 4...9 {
            let height = Double(row[column])!
            let step = advance * scale
            let lines = column == 9 ? (height / step).rounded() : (column == 8 ? 2.0 : 1.0)
            precondition(column != 9 || lines >= 2)
            precondition(abs(height - step * lines) * display < 1,
                         "Height mismatch for \(name) at scale \(scale), column \(column)")
        }
    }
}

print("mini,button_width,button_height,text_width_9pt,text_width_10pt")
for title in ["Route", "Soundings"] {
    let button = NSHostingView(rootView: Button(title) {}.buttonStyle(.glass)
        .controlSize(.mini).fixedSize()).fittingSize
    let compact = NSHostingView(rootView: Text(title).font(.system(size: 9)).fixedSize()).fittingSize
    let larger = NSHostingView(rootView: Text(title).font(.system(size: 10)).fixedSize()).fittingSize
    print("\(title),\(button.width),\(button.height),\(compact.width),\(larger.width)")
}
