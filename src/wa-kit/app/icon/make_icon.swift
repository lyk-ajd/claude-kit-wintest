// 앱 아이콘: 남보라 그라데이션 둥근 사각형 + 흰 파형(SF Symbol "waveform"). Dock 에서 작게 봐도 또렷하게.
//   swift make_icon.swift <출력 폴더>   → <출력 폴더>/AppIcon.icns
import AppKit

let out = URL(fileURLWithPath: CommandLine.arguments.count > 1 ? CommandLine.arguments[1] : ".")
let set = out.appendingPathComponent("AppIcon.iconset")
try? FileManager.default.removeItem(at: set)
try! FileManager.default.createDirectory(at: set, withIntermediateDirectories: true)

func draw(_ px: Int) -> NSBitmapImageRep {
    let rep = NSBitmapImageRep(bitmapDataPlanes: nil, pixelsWide: px, pixelsHigh: px, bitsPerSample: 8, samplesPerPixel: 4,
                               hasAlpha: true, isPlanar: false, colorSpaceName: .deviceRGB, bytesPerRow: 0, bitsPerPixel: 0)!
    NSGraphicsContext.saveGraphicsState()
    NSGraphicsContext.current = NSGraphicsContext(bitmapImageRep: rep)
    let s = CGFloat(px)
    let inset = s * 0.098, side = s - inset * 2                       // macOS 아이콘 격자(824/1024)
    let rect = NSRect(x: inset, y: inset, width: side, height: side)
    let shape = NSBezierPath(roundedRect: rect, xRadius: side * 0.225, yRadius: side * 0.225)
    // 그림자
    let sh = NSShadow(); sh.shadowColor = NSColor.black.withAlphaComponent(0.28); sh.shadowBlurRadius = s * 0.025
    sh.shadowOffset = NSSize(width: 0, height: -s * 0.012); sh.set()
    NSColor.black.setFill(); shape.fill()
    NSShadow().set()
    // 그라데이션 (위 밝은 남색 → 아래 보라)
    NSGradient(colors: [NSColor(red: 0.31, green: 0.42, blue: 0.98, alpha: 1), NSColor(red: 0.47, green: 0.25, blue: 0.86, alpha: 1)])!
        .draw(in: shape, angle: -90)
    // 위쪽 은은한 광택
    NSGraphicsContext.current?.saveGraphicsState()
    shape.addClip()
    NSGradient(colors: [NSColor.white.withAlphaComponent(0.18), NSColor.white.withAlphaComponent(0)])!
        .draw(in: NSRect(x: inset, y: inset + side * 0.5, width: side, height: side * 0.5), angle: -90)
    NSGraphicsContext.current?.restoreGraphicsState()
    // 흰 파형
    let cfg = NSImage.SymbolConfiguration(pointSize: side * 0.5, weight: .bold)
        .applying(NSImage.SymbolConfiguration(paletteColors: [.white]))
    if let sym = NSImage(systemSymbolName: "waveform", accessibilityDescription: nil)?.withSymbolConfiguration(cfg) {
        let w = side * 0.60, h = w * sym.size.height / sym.size.width
        sym.draw(in: NSRect(x: (s - w) / 2, y: (s - h) / 2, width: w, height: h))
    }
    NSGraphicsContext.restoreGraphicsState()
    return rep
}

for (name, px) in [("16x16", 16), ("16x16@2x", 32), ("32x32", 32), ("32x32@2x", 64), ("128x128", 128), ("128x128@2x", 256),
                   ("256x256", 256), ("256x256@2x", 512), ("512x512", 512), ("512x512@2x", 1024)] {
    try! draw(px).representation(using: .png, properties: [:])!.write(to: set.appendingPathComponent("icon_\(name).png"))
}
let p = Process(); p.executableURL = URL(fileURLWithPath: "/usr/bin/iconutil")
p.arguments = ["-c", "icns", set.path, "-o", out.appendingPathComponent("AppIcon.icns").path]
try! p.run(); p.waitUntilExit()
try? FileManager.default.removeItem(at: set)
print(p.terminationStatus == 0 ? "아이콘 만듦: \(out.path)/AppIcon.icns" : "iconutil 실패")
