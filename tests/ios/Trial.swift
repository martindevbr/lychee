// Uses the app of tests/ios/app.lych as a person would, in the simulator: .github/workflows/ios.yml runs it by xcodebuild.
// Pictures go to the directory that TEST_RUNNER_OUT names.
import XCTest

final class Trial: XCTestCase {
  let app = XCUIApplication(bundleIdentifier: "org.lychee.trial-ios")
  let springboard = XCUIApplication(bundleIdentifier: "com.apple.springboard")

  override func setUp() { continueAfterFailure = true }

  func picture(_ name: String) {
    guard let out = ProcessInfo.processInfo.environment["OUT"] else { return }
    try? XCUIScreen.main.screenshot().pngRepresentation.write(to: URL(fileURLWithPath: "\(out)/\(name).png"))
  }

  // Waits for a text on the page that has this in it.
  func sees(_ text: String, _ wait: Double = 15, line: UInt = #line) {
    let found = app.webViews.staticTexts.containing(NSPredicate(format: "label CONTAINS %@", text)).firstMatch
    let ok = found.waitForExistence(timeout: wait)
    print("TRIAL-UI \(ok ? "ok" : "FAILED") \(text)")
    if !ok { picture("failed-\(line)"); print(app.debugDescription) }
    XCTAssertTrue(ok, text, line: line)
  }

  func tap(_ name: String, line: UInt = #line) {
    let b = app.webViews.buttons[name].firstMatch
    XCTAssertTrue(b.waitForExistence(timeout: 20), name, line: line)
    b.tap()
  }

  func test1PlaceAndBack() {
    app.launch()
    sees("Pressed 0")
    picture("10-start")
    tap("Press me")
    sees("Pressed 1, at /page/1")
    tap("Press me")
    sees("Pressed 2, at /page/2")
    // Back, by the edge of the screen.
    let edge = app.coordinate(withNormalizedOffset: CGVector(dx: 0, dy: 0.5))
    edge.press(forDuration: 0.05, thenDragTo: app.coordinate(withNormalizedOffset: CGVector(dx: 0.9, dy: 0.5)))
    sees("at /page/1")
    picture("11-back")
  }

  func test2Keyboard() {
    app.launch()
    let before = app.webViews.firstMatch.frame
    let box = app.webViews.textFields["Box"]
    XCTAssertTrue(box.waitForExistence(timeout: 20))
    box.tap()
    XCTAssertTrue(app.keyboards.firstMatch.waitForExistence(timeout: 20), "a keyboard")
    sleep(1)
    picture("20-keyboard")
    let now = app.webViews.firstMatch.frame
    print("TRIAL-UI frames \(before) \(now) keyboard \(app.keyboards.firstMatch.frame)")
    XCTAssertLessThan(now.maxY, before.maxY - 100)
    sees("less room", 5)
  }

  func test3Questions() {
    app.launch()
    tap("Questions")
    for (title, button) in [("A word; ü", "OK"), ("Sure?", "OK"), ("Really?", "Cancel"), ("Name?", "OK")] {
      let ask = app.alerts.firstMatch
      XCTAssertTrue(ask.waitForExistence(timeout: 15), title)
      XCTAssertTrue(ask.staticTexts[title].waitForExistence(timeout: 5), title)
      if title == "Name?" { picture("30-question") }
      ask.buttons[button].tap()
      sleep(1)
    }
    sees("answers true false Ana")
  }

  func test4Files() {
    app.launch()
    let link = app.webViews.links["Save it"].firstMatch
    XCTAssertTrue(link.waitForExistence(timeout: 20))
    link.tap()
    let named = app.descendants(matching: .any).matching(NSPredicate(format: "label CONTAINS 'made' OR value CONTAINS 'made'")).firstMatch
    let ok = named.waitForExistence(timeout: 30)
    sleep(2)
    picture("40-save")
    if !ok { print(app.debugDescription) }
    XCTAssertTrue(ok, "the system asks where to put the file")
    for name in ["Save", "Move", "Cancel"] where app.navigationBars.buttons[name].exists && app.navigationBars.buttons[name].isEnabled {
      print("TRIAL-UI pressed \(name)")
      app.navigationBars.buttons[name].tap()
      break
    }
    sleep(3)
    picture("41-saved")
    tap("Choose")
    sleep(4)
    picture("42-choose")
  }

  func test7Share() {
    app.launch()
    for (button, name) in [("Share", "70-share"), ("Share a file", "71-share-file")] {
      tap(button)
      let sheet = app.otherElements["ActivityListView"].firstMatch
      XCTAssertTrue(sheet.waitForExistence(timeout: 30), "\(button): the sheet")
      sleep(2)
      picture(name)
      app.coordinate(withNormalizedOffset: CGVector(dx: 0.5, dy: 0.05)).tap()
      sleep(2)
    }
    sees("Pressed 0")
  }

  func test5Elsewhere() {
    app.launch()
    let link = app.webViews.links["elsewhere"].firstMatch
    XCTAssertTrue(link.waitForExistence(timeout: 20))
    link.tap()
    let safari = XCUIApplication(bundleIdentifier: "com.apple.mobilesafari")
    XCTAssertTrue(safari.wait(for: .runningForeground, timeout: 30), "another site opens in the browser")
    picture("50-elsewhere")
    app.activate()
    sees("Pressed 0")
  }

  func test6Notifications() {
    app.launch()
    tap("Tell me")
    let allow = springboard.alerts.buttons["Allow"].firstMatch
    XCTAssertTrue(allow.waitForExistence(timeout: 20), "the system asks")
    picture("60-ask")
    allow.tap()
    sees("may notify true")
    app.terminate()
    let note = springboard.otherElements.descendants(matching: .any).matching(NSPredicate(format: "label CONTAINS 'with the app closed'")).firstMatch
    XCTAssertTrue(note.waitForExistence(timeout: 30), "a notification with the app closed")
    picture("61-note")
  }
}
