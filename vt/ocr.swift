// Same request settings as a-Shell's `ocr` command (holzschu/a-shell, ExtraCommands.swift).
import Foundation
import Vision
import ImageIO
import CryptoKit
func read(_ url: URL, _ level: VNRequestTextRecognitionLevel) -> [String] {
    let request = VNRecognizeTextRequest(); request.recognitionLevel = level; request.recognitionLanguages = ["en-US"]
    let options = [kCGImageSourceCreateThumbnailFromImageAlways: true, kCGImageSourceCreateThumbnailWithTransform: true, kCGImageSourceThumbnailMaxPixelSize: 4096] as CFDictionary
    guard let s = CGImageSourceCreateWithURL(url as CFURL, nil), let im = CGImageSourceCreateThumbnailAtIndex(s, 0, options) else { return ["__unreadable__"] }
    try? VNImageRequestHandler(cgImage: im, options: [:]).perform([request])
    return (request.results ?? []).compactMap { $0.topCandidates(1).first?.string }
}
var out: [String: [String: [String]]] = [:]
let dir = CommandLine.arguments[1]
for f in try FileManager.default.contentsOfDirectory(atPath: dir).sorted() where f.hasSuffix(".png") {
    let u = URL(fileURLWithPath: dir + "/" + f)
    let h = SHA256.hash(data: try Data(contentsOf: u)).map { String(format: "%02x", $0) }.joined()
    out[h] = ["file": [f], "accurate": read(u, .accurate), "fast": read(u, .fast)]
}
let d = try JSONSerialization.data(withJSONObject: out, options: [.sortedKeys, .prettyPrinted])
try d.write(to: URL(fileURLWithPath: CommandLine.arguments[2]))
print("read", out.count, "pictures")
