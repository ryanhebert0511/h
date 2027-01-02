// Installs OCR Plus into the real a-Shell: the link, Open, a-Shell does its work, Safari comes back with the result.
import XCTest

final class Real: XCTestCase {
    let env = ProcessInfo.processInfo.environment
    let base = "https://ryanhebert0511.github.io/h/ocr/"
    let safari = XCUIApplication(bundleIdentifier: "com.apple.mobilesafari")
    let board = XCUIApplication(bundleIdentifier: "com.apple.springboard")
    lazy var ash = XCUIApplication(bundleIdentifier: env["ASH"] ?? "AsheKube.app.a-Shell-mini")
    lazy var out = env["OUT"] ?? NSTemporaryDirectory()
    let t0 = Date()

    func write(_ line: String) {
        let p = out + "/real.txt"; if !FileManager.default.fileExists(atPath: p) { FileManager.default.createFile(atPath: p, contents: nil) }
        if let f = FileHandle(forWritingAtPath: p) { f.seekToEndOfFile(); f.write((line + "\n").data(using: .utf8)!); f.closeFile() }
        print("REAL", line)
    }
    func shot(_ n: String) { try? XCUIScreen.main.screenshot().pngRepresentation.write(to: URL(fileURLWithPath: out + "/" + n + ".png")) }
    func say(_ t: String, _ snap: String = "") { write("  > " + String(format: "%.0fs ", Date().timeIntervalSince(t0)) + t); if !snap.isEmpty { shot(snap) } }
    func judge(_ t: String, _ ok: Bool, _ more: String = "") { write((ok ? "ok   " : "BAD  ") + t + (ok ? "" : "\n" + more)) }
    func names(_ app: XCUIApplication, _ most: Int = 3000) -> String {
        let keep = app.debugDescription.split(separator: "\n").filter { $0.contains("label:") || $0.contains("value:") }.map { String($0.trimmingCharacters(in: .whitespaces)).replacingOccurrences(of: #"0x[0-9a-f]+, "#, with: "", options: .regularExpression) }
        return String(keep.joined(separator: "\n").prefix(most))
    }
    func first(_ all: [XCUIElement], _ secs: Double = 20) -> XCUIElement? {
        let end = Date().addingTimeInterval(secs)
        repeat { if let e = all.first(where: { $0.exists }) { return e }; usleep(300_000) } while Date() < end
        return nil
    }
    func openButton(_ secs: Double) -> XCUIElement? { first([safari.alerts.buttons["Open"], board.alerts.buttons["Open"], safari.buttons["Open"], board.buttons["Open"]], secs) }

    func testInstall() throws {
        continueAfterFailure = true
        XCUIDevice.shared.system.open(URL(string: base + "#go")!); sleep(5); say("the link is open", "a1_link")
        guard let open = openButton(40) else { judge("the link asks to open a-Shell by itself", false, names(safari) + "\n--\n" + names(board)); return }
        judge("the link asks to open a-Shell by itself", true); shot("a2_question"); open.tap()
        for _ in 0..<4 where !ash.wait(for: .runningForeground, timeout: 10) {      // a fresh iPhone's first tip can lie over the question and take the tap
            if let x = first([safari.buttons["Close"], safari.buttons["close"], safari.buttons["dismiss popup"], safari.otherElements["PopoverDismissRegion"]], 1) { say("a tip of the iPhone is in the way", "a2_tip"); x.tap(); sleep(1) }
            if let again = openButton(3) { again.tap() }
        }
        judge("the real a-Shell opens", ash.wait(for: .runningForeground, timeout: 60), "state \(ash.state.rawValue)"); sleep(3); say("a-Shell is there", "a3_start")
        // it works by itself from here: watch it, ask it nothing, answer nothing. Only which app is in front counts: the page can come back out of the phone's own storage, so the Mac sees no request for it
        var back = false, calm = 0, n = 0; let end = Date().addingTimeInterval(900)
        while Date() < end {
            sleep(3); n += 1
            calm = safari.state == .runningForeground && ash.state != .runningForeground ? calm + 1 : 0
            if calm == 4 { back = true; break }
            if n < 6 || n % 7 == 1 { say("working", String(format: "a4_work_%03d", n)) }
        }
        judge("Safari opens again by itself when it is done", back, "a-Shell state \(ash.state.rawValue), Safari \(safari.state.rawValue)"); sleep(3); say("after it", "a5_back")
        let guide = safari.webViews.descendants(matching: .any).matching(NSPredicate(format: "label ==[c] 'Put the icon on your Home Screen'")).firstMatch
        judge("the page shows where the icon is made", guide.waitForExistence(timeout: 40), names(safari, 4000)); say("the page", "a6_page")
        let good = safari.webViews.descendants(matching: .any).matching(NSPredicate(format: "label CONTAINS[c] '3 of 3'")).firstMatch
        judge("and says that 3 of 3 tools are installed and tested", good.waitForExistence(timeout: 15), names(safari, 5000))
        XCUIDevice.shared.press(.home); sleep(1); ash.activate(); sleep(4); say("a-Shell at the end", "a7_ashell")
    }
}
