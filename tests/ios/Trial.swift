// Uses the app of tests/ios/app.lych as a person would, in the simulator: .github/workflows/ios.yml runs it by xcodebuild.
// Pictures go to the directory that TEST_RUNNER_OUT names. The waits are long, since WebKit needed half a minute to begin on a
// busy machine.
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
  func sees(_ text: String, _ wait: Double = 60, line: UInt = #line) {
    let found = app.webViews.staticTexts.containing(NSPredicate(format: "label CONTAINS %@", text)).firstMatch
    let ok = found.waitForExistence(timeout: wait)
    print("TRIAL-UI \(ok ? "ok" : "FAILED") \(text)")
    if !ok { picture("failed-\(line)"); print(app.debugDescription) }
    XCTAssertTrue(ok, text, line: line)
  }

  func tap(_ name: String, line: UInt = #line) {
    let b = app.webViews.buttons[name].firstMatch
    XCTAssertTrue(b.waitForExistence(timeout: 60), name, line: line)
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
    let far = app.coordinate(withNormalizedOffset: CGVector(dx: 0.9, dy: 0.5))
    edge.press(forDuration: 0.1, thenDragTo: app.coordinate(withNormalizedOffset: CGVector(dx: 0.1, dy: 0.5)))
    sleep(2)
    sees("Pressed 2, at /page/2")
    edge.press(forDuration: 0.1, thenDragTo: far)
    sees("Pressed 2, at /page/1")
    picture("11-back")
  }

  func test2Keyboard() {
    app.launch()
    let before = app.webViews.firstMatch.frame
    let box = app.webViews.textFields["Box"]
    XCTAssertTrue(box.waitForExistence(timeout: 60))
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
    XCTAssertTrue(link.waitForExistence(timeout: 60))
    link.tap()
    let ok = app.navigationBars.buttons["Save"].waitForExistence(timeout: 30)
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
    for (button, name, what) in [("Share", "70-share", "example.com"), ("Share a file", "71-share-file", "list")] {
      app.launch()
      tap(button)
      let sheet = app.otherElements["ActivityListView"].firstMatch
      XCTAssertTrue(sheet.waitForExistence(timeout: 30), "\(button): the sheet")
      let named = app.descendants(matching: .any).matching(NSPredicate(format: "label CONTAINS %@", what)).firstMatch
      let ok = named.waitForExistence(timeout: 10)
      picture(name)
      if !ok { print(app.debugDescription) }
      XCTAssertTrue(ok, "what is shared: \(what)")
    }
  }

  // "Save Image" needs a word in Info.plist: without it the system ends the app.
  func test7SavePicture() {
    app.launch()
    tap("Share a picture")
    let save = app.descendants(matching: .any).matching(NSPredicate(format: "label == 'Save Image'")).firstMatch
    let ok = save.waitForExistence(timeout: 30)
    picture("72-share-picture")
    if !ok { print(app.debugDescription) }
    XCTAssertTrue(ok, "the sheet offers to keep the picture")
    save.tap()
    for name in ["Allow", "Allow Full Access", "OK"] {
      let b = springboard.alerts.buttons[name].firstMatch
      if b.waitForExistence(timeout: name == "Allow" ? 20 : 1) { picture("73-may-save"); print("TRIAL-UI pressed \(name)"); b.tap(); break }
    }
    sleep(3)
    XCTAssertEqual(app.state, .runningForeground, "the app goes on")
    picture("74-picture-saved")
  }

  func test9Window() {
    app.launch()
    let link = app.webViews.links["A window"].firstMatch
    XCTAssertTrue(link.waitForExistence(timeout: 60))
    link.tap()
    sees("The second page")
  }

  // A link of `app link`, with the app closed and with it open.
  func test8Link() {
    app.terminate()
    for (place, name) in [("add/one?text=it%27s", "80-link-start"), ("add/two#x", "81-link-open")] {
      XCUIDevice.shared.system.open(URL(string: "trial-ios://" + place)!)
      let open = springboard.buttons["Open"].firstMatch
      if open.waitForExistence(timeout: 10) { open.tap() }
      XCTAssertTrue(app.wait(for: .runningForeground, timeout: 20))
      sees(place.contains("one") ? "/add/one" : "/add/two%23x")
      picture(name)
    }
  }

  func test5Elsewhere() {
    app.launch()
    let link = app.webViews.links["elsewhere"].firstMatch
    XCTAssertTrue(link.waitForExistence(timeout: 60))
    link.tap()
    let safari = XCUIApplication(bundleIdentifier: "com.apple.mobilesafari")
    XCTAssertTrue(safari.wait(for: .runningForeground, timeout: 30), "another site opens in the browser")
    sleep(3)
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
    tap("Tell now")
    let now = springboard.descendants(matching: .any).matching(NSPredicate(format: "label CONTAINS 'with the app open'")).firstMatch
    XCTAssertTrue(now.waitForExistence(timeout: 20), "a notification with the app open")
    XCTAssertEqual(app.state, .runningForeground)
    picture("60-note-open")
    app.terminate()
    let note = springboard.otherElements.descendants(matching: .any).matching(NSPredicate(format: "label CONTAINS 'with the app closed'")).firstMatch
    XCTAssertTrue(note.waitForExistence(timeout: 90), "a notification with the app closed")
    // At once: the banner goes away after some seconds.
    note.tap()
    XCTAssertFalse(springboard.descendants(matching: .any).matching(NSPredicate(format: "label CONTAINS 'taken back'")).firstMatch.exists)
    XCTAssertTrue(app.wait(for: .runningForeground, timeout: 20), "a touch on the notification opens the app")
    sees("Touched: later")
    picture("62-touched")
  }

  // The system asks once, and the browser view once more for the page.
  func test6Place() {
    app.launch()
    tap("Where")
    for _ in 0..<4 {
      for where_ in [springboard, app] {
        for name in ["Allow While Using App", "Allow"] {
          let b = where_.alerts.buttons[name].firstMatch
          if b.waitForExistence(timeout: 4) { picture("63-place-\(name.count)"); print("TRIAL-UI pressed \(name)"); b.tap() }
        }
      }
    }
    sees("Place: -3003 -5123 true")
  }
}

// The app of tests/ios/closed, which may not use the internet: links leave it by a touch, or when the user says so.
final class Closed: XCTestCase {
  let app = XCUIApplication(bundleIdentifier: "org.lychee.closed")

  func picture(_ name: String) {
    guard let out = ProcessInfo.processInfo.environment["OUT"] else { return }
    try? XCUIScreen.main.screenshot().pngRepresentation.write(to: URL(fileURLWithPath: "\(out)/\(name).png"))
  }

  func test1Links() {
    app.launch()
    let ask = app.alerts.firstMatch
    XCTAssertTrue(ask.waitForExistence(timeout: 150), "a link that a script presses")
    XCTAssertTrue(ask.staticTexts["https://bank.example@localhost:8444/navigate"].exists, "the question shows the address")
    XCTAssertTrue(ask.staticTexts["localhost"].exists, "and the place by itself")
    picture("96-question")
    sleep(3)
    // The page goes on pressing the link, before, while and after the question is answered.
    let rest = app.webViews.staticTexts["At rest"]
    XCTAssertFalse(rest.exists, "the page still presses the link")
    ask.buttons["Cancel"].tap()
    let safari = XCUIApplication(bundleIdentifier: "com.apple.mobilesafari")
    let end = Date().addingTimeInterval(80)
    while !rest.exists && Date() < end {
      if app.alerts.firstMatch.exists || app.state != .runningForeground { break }
      usleep(300_000)
    }
    print("TRIAL-UI at rest \(rest.exists), another question \(app.alerts.firstMatch.exists), app \(app.state.rawValue), browser \(safari.state.rawValue)")
    XCTAssertTrue(rest.exists, "after Cancel neither the browser nor another question comes")
    app.activate()
    for thing in [app.webViews.links["By touch"].firstMatch, app.webViews.buttons["A window"].firstMatch] {
      XCTAssertTrue(thing.waitForExistence(timeout: 30))
      // A busy simulator at times loses the first start of its browser, though the app has asked for it: then a user taps again.
      var ok = false
      for n in 1...3 where !ok {
        thing.tap()
        ok = safari.wait(for: .runningForeground, timeout: 30)
        print("TRIAL-UI tap \(n) opens the browser: \(ok)")
      }
      if !ok { print(app.debugDescription) }
      XCTAssertTrue(ok, "a touch opens the browser")
      // until the server has heard of it
      sleep(12)
      app.activate()
      XCTAssertTrue(app.wait(for: .runningForeground, timeout: 20))
      sleep(1)
    }
  }
}

// The app of examples/shopping, whose page comes from its server at https://localhost:8443.
final class Shopping: XCTestCase {
  let app = XCUIApplication(bundleIdentifier: "br.com.example.shopping")

  func picture(_ name: String) {
    guard let out = ProcessInfo.processInfo.environment["OUT"] else { return }
    try? XCUIScreen.main.screenshot().pngRepresentation.write(to: URL(fileURLWithPath: "\(out)/\(name).png"))
  }

  func sees(_ text: String, line: UInt = #line) {
    let found = app.webViews.descendants(matching: .any).matching(NSPredicate(format: "label CONTAINS %@", text)).firstMatch
    let ok = found.waitForExistence(timeout: 60)
    print("TRIAL-UI \(ok ? "ok" : "FAILED") \(text)")
    if !ok { picture("failed-shopping-\(line)"); print(app.debugDescription) }
    XCTAssertTrue(ok, text, line: line)
  }

  func test1List() {
    continueAfterFailure = false
    app.launch()
    sees("I am new here")
    app.webViews.buttons["I am new here"].tap()
    app.webViews.textFields.firstMatch.tap()
    app.typeText("Ann")
    app.webViews.secureTextFields.firstMatch.tap()
    app.typeText("correct-horse\n")
    sleep(3)
    for b in [app.buttons["Not Now"], XCUIApplication(bundleIdentifier: "com.apple.springboard").buttons["Not Now"]] where b.exists { b.tap() }
    sees("New household")
    picture("90-welcome")
    app.webViews.buttons["Start a list"].tap()
    sees("Nothing to buy.")
    app.webViews.textFields.firstMatch.tap()
    app.typeText("Milk\n")
    sees("Milk")
    picture("91-list")
    // An app is ended from the home screen. On the way there WebKit writes down its cookies, which it otherwise does when it likes.
    XCUIDevice.shared.press(.home)
    sleep(5)
    app.terminate()
    app.launch()
    sees("Milk")
    picture("92-again")
  }

  // The server has ended.
  func test2Away() {
    app.launch()
    sees("Try again")
    sleep(1)
    picture("93-away")
  }
}
