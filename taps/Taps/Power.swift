// Real taps for the test of Low Power Mode, and the switch that stops videos from starting by themselves.
import XCTest

final class Power: XCTestCase {
    let safari = XCUIApplication(bundleIdentifier: "com.apple.mobilesafari")
    func testTap() {                                    // one real tap on the page that is open
        safari.activate(); sleep(3); safari.coordinate(withNormalizedOffset: CGVector(dx: 0.5, dy: 0.5)).tap(); sleep(1)
    }
    func testNoPreviews() {                             // Settings, Accessibility, Motion, Auto-Play Video Previews: off
        let s = XCUIApplication(bundleIdentifier: "com.apple.Preferences"); s.launch(); sleep(2)
        func find(_ name: String) -> XCUIElement? {
            for _ in 0..<12 {
                let e = s.descendants(matching: .any).matching(NSPredicate(format: "label ==[c] %@", name)).firstMatch
                if e.exists && e.isHittable { return e }
                s.swipeUp(velocity: .slow); usleep(400_000)
            }
            return nil
        }
        for name in ["Accessibility", "Motion"] { guard let e = find(name) else { print("SETTINGS no \(name)\n" + s.debugDescription.prefix(6000)); XCTFail("no \(name)"); return }; e.tap(); sleep(2) }
        guard find("Auto-Play Video Previews") != nil else { print("SETTINGS no switch\n" + s.debugDescription.prefix(6000)); XCTFail("no switch"); return }
        let w = s.switches.matching(NSPredicate(format: "label ==[c] %@", "Auto-Play Video Previews")).firstMatch
        print("SETTINGS switch was", w.value ?? "?")
        if "\(w.value ?? "")" == "1" { w.coordinate(withNormalizedOffset: CGVector(dx: 0.93, dy: 0.5)).tap(); sleep(1) }
        print("SETTINGS switch is", w.value ?? "?"); XCTAssertEqual("\(w.value ?? "")", "0")
        safari.activate(); sleep(2)
    }
}
