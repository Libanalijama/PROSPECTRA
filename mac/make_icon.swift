import AppKit
import Foundation

// Draw the three stepped strokes from the app's wordmark at each macOS icon size.
let destination = URL(fileURLWithPath: CommandLine.arguments[1], isDirectory: true)
for size in [16, 32, 128, 256, 512] {
    for scale in [1, 2] {
        let pixels = size * scale
        let image = NSBitmapImageRep(bitmapDataPlanes: nil, pixelsWide: pixels, pixelsHigh: pixels,
            bitsPerSample: 8, samplesPerPixel: 4, hasAlpha: true, isPlanar: false, colorSpaceName: .deviceRGB,
            bytesPerRow: 0, bitsPerPixel: 0)!
        NSGraphicsContext.saveGraphicsState()
        NSGraphicsContext.current = NSGraphicsContext(bitmapImageRep: image)
        let context = NSGraphicsContext.current!.cgContext
        context.scaleBy(x: CGFloat(pixels)/1024, y: CGFloat(pixels)/1024)
        let tile = NSBezierPath(roundedRect: NSRect(x: 64, y: 62, width: 896, height: 896),
                                xRadius: 198, yRadius: 198)
        NSColor(srgbRed: 0.075, green: 0.169, blue: 0.145, alpha: 1).setFill()
        tile.fill()
        NSColor(srgbRed: 0.824, green: 0.929, blue: 0.612, alpha: 1).setFill()
        for (x,y,w) in [(367,638,404),(326,478,310),(285,318,202)] {
            let path = NSBezierPath()
            path.move(to: NSPoint(x:x, y:y))
            path.line(to: NSPoint(x:x+w, y:y))
            path.line(to: NSPoint(x:x+w+24, y:y+89))
            path.line(to: NSPoint(x:x+24, y:y+89))
            path.close()
            path.fill()
        }
        NSGraphicsContext.restoreGraphicsState()
        let suffix = scale == 2 ? "@2x" : ""
        let name = "icon_\(size)x\(size)\(suffix).png"
        try image.representation(using: .png, properties: [:])!.write(to: destination.appendingPathComponent(name))
    }
}
