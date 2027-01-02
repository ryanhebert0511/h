// Installs OCR Plus the way a person does: one tap, Open, back in Safari, Add to Home Screen, open the icon.
import XCTest

final class Taps: XCTestCase {
    let base = "https://localhost:8443/h/ocr/"
    let safari = XCUIApplication(bundleIdentifier: "com.apple.mobilesafari")
    let board = XCUIApplication(bundleIdentifier: "com.apple.springboard")
    let standIn = XCUIApplication(bundleIdentifier: "test.ocrplus.ashell")

    @discardableResult func ask(_ path: String, _ body: [String: String]? = nil) -> String {
        var r = URLRequest(url: URL(string: base + path)!); r.timeoutInterval = 150
        if let b = body { r.httpMethod = "POST"; r.httpBody = try? JSONSerialization.data(withJSONObject: b) }
        let gate = DispatchSemaphore(value: 0); var got = ""
        URLSession.shared.dataTask(with: r) { d, _, e in got = d.flatMap { String(data: $0, encoding: .utf8) } ?? "ERR \(String(describing: e))"; gate.signal() }.resume()
        _ = gate.wait(timeout: .now() + 160); return got
    }
    func say(_ t: String, snap: String = "") { ask("__say", ["t": t, "snap": snap]) }
    func judge(_ what: String, _ ok: Bool, _ more: String = "") { ask("__say", ["t": what, "ok": ok ? "yes" : "no", "more": more]) }
    // every control of an app that has a name, in short
    func names(_ app: XCUIApplication, _ most: Int = 5000) -> String {
        let keep = app.debugDescription.split(separator: "\n").filter { $0.contains("label:") || $0.contains("identifier:") }.map { l -> String in
            let s = l.trimmingCharacters(in: .whitespaces); return s.replacingOccurrences(of: #"0x[0-9a-f]+, "#, with: "", options: .regularExpression)
        }
        return String(keep.joined(separator: "\n").prefix(most))
    }
    func first(_ all: [XCUIElement], _ secs: Double = 20) -> XCUIElement? {
        let end = Date().addingTimeInterval(secs)
        repeat { if let e = all.first(where: { $0.exists }) { return e }; usleep(300_000) } while Date() < end
        return nil
    }
    func like(_ app: XCUIApplication, _ words: [String]) -> [XCUIElement] {
        words.map { w in app.descendants(matching: .any).matching(NSPredicate(format: "label ==[c] %@ OR identifier ==[c] %@", w, w)).firstMatch }
    }

    func testInstall() throws {
        continueAfterFailure = true
        // 1. does a link that starts by itself (#go) ask without a tap?
        XCUIDevice.shared.system.open(URL(string: base + "#go")!); sleep(6)
        let asked = first([safari.alerts.buttons["Open"], board.alerts.buttons["Open"], safari.buttons["Open"], board.buttons["Open"]], 10)
        say("#go without a tap: " + (asked == nil ? "no question" : "asks to open a-Shell"), snap: "t0_go")
        if asked != nil { say("the question:\n" + String((names(board, 1500) + "\n--\n" + names(safari, 2500)))); if let c = first(like(board, ["Cancel"]) + like(safari, ["Cancel"]), 3) { c.tap() } }
        sleep(1)

        // 2. the one tap
        XCUIDevice.shared.system.open(URL(string: base + "#install")!); sleep(3)
        let all = safari.webViews.descendants(matching: .any).matching(NSPredicate(format: "label ==[c] 'Install everything'")).firstMatch
        judge("the button is there", all.waitForExistence(timeout: 60), names(safari, 1500)); say("Install page", snap: "t1_install")
        all.tap(); sleep(1); say("tapped it", snap: "t2_question")
        guard let open = first([safari.alerts.buttons["Open"], board.alerts.buttons["Open"], safari.buttons["Open"], board.buttons["Open"]], 15) else { judge("iPhone asks to open a-Shell", false, names(safari, 2500) + names(board, 2500)); return }
        judge("iPhone asks to open a-Shell", true); open.tap()
        let line = standIn.staticTexts["line"]; let came = line.waitForExistence(timeout: 20); judge("a-Shell gets the line", came && line.label.contains("curl -fsSL https://ryanhebert0511.github.io/h/ocr/all.sh | sh"), came ? line.label : names(standIn, 800)); say("in a-Shell", snap: "t3_ashell")

        // 3. it comes back by itself and shows where the icon is made
        let guide = safari.webViews.descendants(matching: .any).matching(NSPredicate(format: "label ==[c] 'Put the icon on your Home Screen'")).firstMatch
        judge("Safari opens again by itself with the picture guide", guide.waitForExistence(timeout: 40), names(safari, 2500)); sleep(1); say("back in Safari", snap: "t4_guide")
        // the note stays open: it is meant to be seen while Safari's menus are used

        // 4. Add to Home Screen, by Safari's own buttons
        say("Safari's controls:\n" + names(safari, 7000))
        guard let menu = first(like(safari, ["PageFormatMenuButton", "Page Menu", "Page Settings", "PageMenuButton", "MoreMenuButton", "More", "ShareButton", "Share"]), 10) else { judge("Safari's menu is found", false, names(safari, 7000)); return }
        say("menu button: \(menu.label) / \(menu.identifier) at \(menu.frame)"); menu.tap(); sleep(2); say("menu open:\n" + names(safari, 7000), snap: "t6_menu")
        if menu.identifier != "ShareButton", let share = first(like(safari, ["Share", "Share…", "ShareButton"]), 8) { say("share: \(share.label) / \(share.identifier) at \(share.frame)"); share.tap(); sleep(3) }
        say("share sheet:\n" + names(safari, 7000), snap: "t7_share")
        let add = safari.descendants(matching: .any).matching(NSPredicate(format: "label ==[c] 'Add to Home Screen'")).firstMatch
        for k in 0..<6 where !(add.exists && add.isHittable) {
            if k == 1, let more = first(like(safari, ["View More", "More", "Show More"]), 1), more.isHittable { say("more: \(more.label)"); more.tap() } else { let s = safari.coordinate(withNormalizedOffset: CGVector(dx: 0.5, dy: 0.8)); s.press(forDuration: 0.05, thenDragTo: safari.coordinate(withNormalizedOffset: CGVector(dx: 0.5, dy: 0.35))) }
            sleep(1)
        }
        judge("Add to Home Screen is in the list", add.exists && add.isHittable, names(safari, 7000)); say("list", snap: "t8_list"); guard add.exists else { return }
        add.tap(); sleep(3); say("name and Add:\n" + names(safari, 4000), snap: "t9_add")
        var ok: XCUIElement? = nil; let until = Date().addingTimeInterval(15)
        while ok == nil && Date() < until { ok = safari.descendants(matching: .any).matching(NSPredicate(format: "label ==[c] 'Add'")).allElementsBoundByIndex.first { $0.frame.minY < 200 && $0.frame.minX > 200 && $0.frame.width < 140 && $0.isHittable }; usleep(300_000) }
        guard let ok else { judge("the Add button is there", false, names(safari, 4000)); return }
        say("Add: \(ok.elementType.rawValue) at \(ok.frame)"); ok.tap(); sleep(4); say("added", snap: "t10_home")

        // 5. open it from the icon; the page itself does the rest
        XCUIDevice.shared.press(.home); sleep(2); let icon = board.icons["OCR Plus"]
        judge("the icon is on the Home Screen", icon.waitForExistence(timeout: 20), names(board, 3000)); guard icon.exists else { return }
        if !icon.isHittable { board.swipeLeft(); sleep(1) }; say("Home Screen", snap: "t11_icon"); icon.tap(); sleep(5); ask("__say", ["t": "opened from the icon", "event": "icon", "snap": "t12_app"])
        let end = Date().addingTimeInterval(900); while Date() < end { if ask("__more").contains("go on") { break }; sleep(2) }
        say("after the finish", snap: "t14_done")

        // 6. the same button inside the app sends the line that doesn't open Safari
        let web = XCUIApplication(bundleIdentifier: "com.apple.webapp")
        let again = web.descendants(matching: .any).matching(NSPredicate(format: "label ==[c] 'Install everything' OR label ==[c] 'Update everything'")).firstMatch
        if again.waitForExistence(timeout: 10) {
            again.tap(); sleep(1); say("tapped inside the app", snap: "t15_app_question")
            if standIn.state != .runningForeground, let o = first([board.alerts.buttons["Open"], board.buttons["Open"]], 3) { o.tap() } else if standIn.state != .runningForeground, let o = first([web.alerts.buttons["Open"], web.buttons["Open"]], 6) { o.tap() }      // iOS may open it without asking a second time
            let l2 = standIn.staticTexts["line"]; _ = l2.waitForExistence(timeout: 15); sleep(5); judge("inside the app the line stays in a-Shell", standIn.state == .runningForeground && l2.label.contains("/all-app.sh"), "\(standIn.state.rawValue) \(l2.exists ? l2.label : "no line")"); say("after it", snap: "t16_app_ashell")
        } else { say("the app's tree:\n" + names(web, 2500)) }

        // 7. does the share sheet that a page opens offer Add to Home Screen?
        XCUIDevice.shared.system.open(URL(string: base + "__share.html")!); let b = safari.webViews.buttons["Share this page"]
        if b.waitForExistence(timeout: 20) { b.tap(); sleep(4); for _ in 0..<3 { let s = safari.coordinate(withNormalizedOffset: CGVector(dx: 0.5, dy: 0.85)); s.press(forDuration: 0.05, thenDragTo: safari.coordinate(withNormalizedOffset: CGVector(dx: 0.5, dy: 0.3))); usleep(600_000) }; say("the sheet a page can open:\n" + names(safari, 6000), snap: "t17_pageshare") }
        ask("__say", ["t": "end", "event": "end"])
    }
}
