// Draws the app icon: a magnifier over binary digits.
import AppKit
let size = 1024
let rep = NSBitmapImageRep(bitmapDataPlanes: nil, pixelsWide: size, pixelsHigh: size, bitsPerSample: 8, samplesPerPixel: 4, hasAlpha: true, isPlanar: false, colorSpaceName: .deviceRGB, bytesPerRow: 0, bitsPerPixel: 0)!
NSGraphicsContext.current = NSGraphicsContext(bitmapImageRep: rep)
let tile = NSBezierPath(roundedRect: NSRect(x: 100, y: 100, width: 824, height: 824), xRadius: 185, yRadius: 185)
NSGradient(starting: NSColor(red: 0.45, green: 0.05, blue: 0.09, alpha: 1), ending: NSColor(red: 0.16, green: 0.02, blue: 0.05, alpha: 1))!.draw(in: tile, angle: -90)
let digits: [NSAttributedString.Key: Any] = [.font: NSFont.monospacedSystemFont(ofSize: 92, weight: .medium), .foregroundColor: NSColor(white: 1, alpha: 0.16)]
for (i, row) in ["1011 0010", "0110 1101", "1100 1010", "0101 0111", "1001 1100"].enumerated() {
    (row as NSString).draw(at: NSPoint(x: 260, y: 700 - i * 118), withAttributes: digits)
}
NSColor.white.setStroke()
let lens = NSBezierPath(ovalIn: NSRect(x: 270, y: 390, width: 380, height: 380)); lens.lineWidth = 58; lens.stroke()
let handle = NSBezierPath(); handle.move(to: NSPoint(x: 595, y: 445)); handle.line(to: NSPoint(x: 765, y: 275)); handle.lineWidth = 80; handle.lineCapStyle = .round; handle.stroke()
try! rep.representation(using: .png, properties: [:])!.write(to: URL(fileURLWithPath: CommandLine.arguments[1]))
