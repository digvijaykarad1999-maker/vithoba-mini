// VITHOBA MM-3: the deck on the Mac mini, showing the Vithoba page (http://127.0.0.1:7700).
// Three ways to show it, chosen from the page's buttons:
//   FULL   borderless over the whole screen, no dock, no menu bar (the deck on the BenQ);
//   RAIL   a narrow column down the left of the screen, with the Mac's own apps placed beside it, like the G9's rail;
//          the menu bar and the Dock come back, so everything on the Mac can be reached;
//   WINDOW an ordinary Mac window, moved and resized freely; its place and size are remembered.
// Opening an app from Vithoba (the APPS page or the rail) switches to the rail and puts the app's windows beside it.
// Placing another app's windows needs Vithoba to be allowed under Privacy & Security > Accessibility; without it the
// apps still open, just where they like.
// Command+M minimises, Command+H hides, Command+Q quits the deck (the brain keeps running), Command+R reloads,
// Control+Command+F full screen or window, Control+Command+R the rail. If Vithoba is not answering yet, it waits.
import Cocoa
import WebKit
import ApplicationServices

final class DeckWindow: NSWindow {
    override var canBecomeKey: Bool { return true }
    override var canBecomeMain: Bool { return true }
}

final class Deck: NSObject, NSApplicationDelegate, NSWindowDelegate, WKNavigationDelegate, WKUIDelegate, WKScriptMessageHandler {
    var window: DeckWindow!
    var web: WKWebView!
    var retry: Timer?
    var mode = UserDefaults.standard.string(forKey: "mode") ?? "full"
    var switching = false
    var askedAccess = false
    let address = URL(string: "http://127.0.0.1:7700/")!
    let waiting = """
    <html><body style="background:#070808;color:#d39e46;font:600 28px Menlo,monospace;display:flex;align-items:center;justify-content:center;height:100vh;margin:0;letter-spacing:.08em">
    WAKING VITHOBA…</body></html>
    """

    func applicationDidFinishLaunching(_ note: Notification) {
        if !["full", "rail", "window"].contains(mode) { mode = "full" }
        buildMenu()
        let frame = NSScreen.main?.frame ?? NSRect(x: 0, y: 0, width: 2560, height: 1440)
        window = DeckWindow(contentRect: frame, styleMask: [.borderless], backing: .buffered, defer: false)
        window.backgroundColor = NSColor(calibratedRed: 7 / 255, green: 8 / 255, blue: 8 / 255, alpha: 1)
        window.isReleasedWhenClosed = false
        window.title = "Vithoba"
        window.delegate = self
        let config = WKWebViewConfiguration()
        config.userContentController.add(self, name: "vithoba")      // the page's buttons talk to us here
        web = WKWebView(frame: NSRect(origin: .zero, size: frame.size), configuration: config)
        web.navigationDelegate = self
        web.uiDelegate = self
        web.autoresizingMask = [.width, .height]
        window.contentView = web
        arrange()
        window.makeKeyAndOrderFront(nil)
        NSApp.activate(ignoringOtherApps: true)
        NotificationCenter.default.addObserver(self, selector: #selector(screensChanged),
                                               name: NSApplication.didChangeScreenParametersNotification, object: nil)
        let ws = NSWorkspace.shared.notificationCenter
        for n in [NSWorkspace.didLaunchApplicationNotification, NSWorkspace.didTerminateApplicationNotification,
                  NSWorkspace.didActivateApplicationNotification] {
            ws.addObserver(self, selector: #selector(appsChanged(_:)), name: n, object: nil)
        }
        showDeck()
    }

    // ------------------------------------------------------------ full screen, the rail, or a window
    func screenNow() -> NSScreen? { return window.screen ?? NSScreen.main }

    func railWidth() -> CGFloat {
        let v = screenNow()?.visibleFrame ?? NSRect(x: 0, y: 0, width: 2560, height: 1400)
        return max(380, min(620, (v.width * 0.22).rounded()))
    }

    func arrange() {
        switching = true
        let full = screenNow()?.frame ?? NSRect(x: 0, y: 0, width: 2560, height: 1440)
        let visible = screenNow()?.visibleFrame ?? full
        if mode == "window" {
            window.styleMask = [.titled, .closable, .miniaturizable, .resizable]
            window.title = "Vithoba"
            window.minSize = NSSize(width: 960, height: 600)
            NSApp.presentationOptions = []
            var f = NSRectFromString(UserDefaults.standard.string(forKey: "windowFrame") ?? "")
            if f.width < 960 || f.height < 600 || !visible.intersects(f) {
                let w = min(1600, visible.width * 0.8), h = min(900, visible.height * 0.8)
                f = NSRect(x: visible.midX - w / 2, y: visible.midY - h / 2, width: w, height: h)
            }
            window.setFrame(f, display: true)
        } else if mode == "rail" {
            window.styleMask = [.borderless]
            window.minSize = NSSize(width: 100, height: 100)
            NSApp.presentationOptions = []
            let v = screenNow()?.visibleFrame ?? visible            // the menu bar and Dock are back now
            window.setFrame(NSRect(x: v.minX, y: v.minY, width: railWidth(), height: v.height), display: true)
            DispatchQueue.main.asyncAfter(deadline: .now() + 0.6) {          // once the menu bar and Dock have settled
                if self.mode == "rail", let v2 = self.screenNow()?.visibleFrame {
                    self.window.setFrame(NSRect(x: v2.minX, y: v2.minY, width: self.railWidth(), height: v2.height), display: true)
                }
            }
        } else {
            window.styleMask = [.borderless]
            window.minSize = NSSize(width: 100, height: 100)
            window.setFrame(full, display: true)
            if NSApp.isActive { NSApp.presentationOptions = [.hideDock, .hideMenuBar] }
        }
        window.makeFirstResponder(web)
        switching = false
        tell()
    }

    func setMode(_ m: String) {
        if m == mode || !["full", "rail", "window"].contains(m) { return }
        mode = m
        UserDefaults.standard.set(m, forKey: "mode")
        arrange()
        if m != "rail" { NSApp.activate(ignoringOtherApps: true) }
        window.makeKeyAndOrderFront(nil)
    }

    @objc func toggleWindow() { setMode(mode == "window" ? "full" : "window") }
    @objc func toggleRail() { setMode(mode == "rail" ? "full" : "rail") }

    @objc func minimise() {
        if mode == "window" { window.miniaturize(nil) } else { NSApp.hide(nil) }   // otherwise hidden; the Dock icon brings it back
    }

    @objc func closeDeck() { NSApp.terminate(nil) }

    func remember() {
        if mode == "window" && !switching { UserDefaults.standard.set(NSStringFromRect(window.frame), forKey: "windowFrame") }
    }
    func windowDidMove(_ notification: Notification) { remember() }
    func windowDidResize(_ notification: Notification) { remember() }

    // ------------------------------------------------------------ the Mac's own apps, beside the rail
    func openApp(_ path: String) {
        let url = URL(fileURLWithPath: path)
        if mode == "full" { setMode("rail") }
        let cfg = NSWorkspace.OpenConfiguration()
        cfg.activates = true
        NSWorkspace.shared.openApplication(at: url, configuration: cfg) { app, error in
            DispatchQueue.main.async {
                if let a = app { self.dockSoon(a.processIdentifier) }
                else { self.note("Could not open " + url.deletingPathExtension().lastPathComponent + ".") }
            }
        }
    }

    func showApp(_ pid: pid_t) {
        guard let a = NSRunningApplication(processIdentifier: pid) else { return }
        if mode == "full" { setMode("rail") }
        a.unhide()
        a.activate(options: [.activateAllWindows])
        dockSoon(pid)
    }

    @objc func dockFront() {
        if let a = NSWorkspace.shared.frontmostApplication, a.processIdentifier != getpid() { dockSoon(a.processIdentifier) }
        else { note("Click the app you want beside the rail first, then FIT BESIDE.") }
    }

    // the app's windows may take a moment to appear: try for a few seconds
    func dockSoon(_ pid: pid_t) {
        if mode != "rail" { return }
        if !AXIsProcessTrusted() {
            if !askedAccess {
                askedAccess = true
                let key = kAXTrustedCheckOptionPrompt.takeUnretainedValue() as String
                _ = AXIsProcessTrustedWithOptions([key: true] as CFDictionary)
            }
            note("To place apps beside the rail, allow Vithoba in System Settings > Privacy & Security > Accessibility.")
            return
        }
        var tries = 0, placed = 0
        Timer.scheduledTimer(withTimeInterval: 0.6, repeats: true) { t in
            tries += 1
            if self.place(pid) { placed += 1 }
            if placed >= 2 || tries >= 12 { t.invalidate() }
        }
    }

    // where the apps go, in the screen coordinates the Accessibility calls use (top-left origin)
    func besideRail() -> CGRect {
        let v = screenNow()?.visibleFrame ?? NSRect(x: 0, y: 0, width: 2560, height: 1400)
        let top = NSScreen.screens.first?.frame.maxY ?? v.maxY
        let w = railWidth()
        return CGRect(x: v.minX + w, y: top - v.maxY, width: v.width - w, height: v.height)
    }

    func place(_ pid: pid_t) -> Bool {
        let el = AXUIElementCreateApplication(pid)
        var value: CFTypeRef?
        guard AXUIElementCopyAttributeValue(el, kAXWindowsAttribute as CFString, &value) == .success,
              let wins = value as? [AXUIElement], !wins.isEmpty else { return false }
        let r = besideRail()
        var origin = r.origin
        var size = r.size
        for w in wins {
            if let pv = AXValueCreate(.cgPoint, &origin) { AXUIElementSetAttributeValue(w, kAXPositionAttribute as CFString, pv) }
            if let sv = AXValueCreate(.cgSize, &size) { AXUIElementSetAttributeValue(w, kAXSizeAttribute as CFString, sv) }
        }
        return true
    }

    // the apps that are open now, for the rail and the APPS page
    @objc func appsChanged(_ n: Notification) { sendRunning() }

    func sendRunning() {
        let me = getpid()
        let list = NSWorkspace.shared.runningApplications.filter { $0.activationPolicy == .regular && $0.processIdentifier != me }
        let items: [[String: Any]] = list.map { a in
            ["name": a.localizedName ?? "", "path": a.bundleURL?.path ?? "", "pid": Int(a.processIdentifier), "front": a.isActive]
        }
        guard let data = try? JSONSerialization.data(withJSONObject: items, options: []),
              let json = String(data: data, encoding: .utf8) else { return }
        web?.evaluateJavaScript("window.vithobaRunning && window.vithobaRunning(" + json + ")", completionHandler: nil)
    }

    func note(_ text: String) {
        guard let data = try? JSONSerialization.data(withJSONObject: [text], options: []),
              let json = String(data: data, encoding: .utf8) else { return }
        web?.evaluateJavaScript("window.vithobaNote && window.vithobaNote(" + json + "[0])", completionHandler: nil)
    }

    // tell the page how it is being shown
    func tell() {
        web?.evaluateJavaScript("window.vithobaApp && window.vithobaApp('" + mode + "')", completionHandler: nil)
        sendRunning()
    }

    func userContentController(_ controller: WKUserContentController, didReceive message: WKScriptMessage) {
        guard let what = message.body as? String else { return }
        if what.hasPrefix("open:") { openApp(String(what.dropFirst(5))); return }
        if what.hasPrefix("show:"), let pid = Int32(String(what.dropFirst(5))) { showApp(pid); return }
        switch what {
        case "close": closeDeck()
        case "minimise": minimise()
        case "window", "full", "rail": setMode(what)
        case "dock": dockFront()
        case "hello": tell()
        default: break
        }
    }

    // ------------------------------------------------------------ the app
    func applicationShouldTerminateAfterLastWindowClosed(_ app: NSApplication) -> Bool { return true }

    func applicationDidBecomeActive(_ note: Notification) {
        NSApp.presentationOptions = mode == "full" ? [.hideDock, .hideMenuBar] : []
        window?.makeKeyAndOrderFront(nil)
    }

    @objc func screensChanged() { if mode != "window" { arrange() } }

    @objc func showDeck() {
        retry?.invalidate()
        web.load(URLRequest(url: address, cachePolicy: .reloadIgnoringLocalCacheData, timeoutInterval: 10))
    }

    @objc func reloadPage() { showDeck() }

    func later() {
        web.loadHTMLString(waiting, baseURL: nil)
        retry?.invalidate()
        retry = Timer.scheduledTimer(timeInterval: 2.0, target: self, selector: #selector(showDeck), userInfo: nil, repeats: false)
    }

    func webView(_ webView: WKWebView, didFinish navigation: WKNavigation!) { tell() }
    func webView(_ webView: WKWebView, didFailProvisionalNavigation navigation: WKNavigation!, withError error: Error) { later() }
    func webView(_ webView: WKWebView, didFail navigation: WKNavigation!, withError error: Error) { later() }
    func webViewWebContentProcessDidTerminate(_ webView: WKWebView) { showDeck() }

    // links that would open a new window: Vithoba's own pages stay here, anything else opens in the Mac's browser
    func webView(_ webView: WKWebView, createWebViewWith configuration: WKWebViewConfiguration,
                 for navigationAction: WKNavigationAction, windowFeatures: WKWindowFeatures) -> WKWebView? {
        if let u = navigationAction.request.url {
            if u.host == "127.0.0.1" { webView.load(navigationAction.request) }
            else if u.scheme == "http" || u.scheme == "https" { NSWorkspace.shared.open(u) }
        }
        return nil
    }

    func buildMenu() {
        let main = NSMenu()
        let appItem = NSMenuItem(); main.addItem(appItem)
        let appMenu = NSMenu(title: "Vithoba")
        appMenu.addItem(withTitle: "Reload", action: #selector(reloadPage), keyEquivalent: "r").target = self
        appMenu.addItem(NSMenuItem.separator())
        appMenu.addItem(withTitle: "Hide Vithoba", action: #selector(NSApplication.hide(_:)), keyEquivalent: "h")
        appMenu.addItem(withTitle: "Quit Vithoba", action: #selector(NSApplication.terminate(_:)), keyEquivalent: "q")
        appItem.submenu = appMenu
        let editItem = NSMenuItem(); main.addItem(editItem)
        let edit = NSMenu(title: "Edit")                 // so Command+C, V, X, A and Z work in the boxes
        edit.addItem(withTitle: "Undo", action: Selector(("undo:")), keyEquivalent: "z")
        edit.addItem(withTitle: "Redo", action: Selector(("redo:")), keyEquivalent: "Z")
        edit.addItem(NSMenuItem.separator())
        edit.addItem(withTitle: "Cut", action: #selector(NSText.cut(_:)), keyEquivalent: "x")
        edit.addItem(withTitle: "Copy", action: #selector(NSText.copy(_:)), keyEquivalent: "c")
        edit.addItem(withTitle: "Paste", action: #selector(NSText.paste(_:)), keyEquivalent: "v")
        edit.addItem(withTitle: "Select All", action: #selector(NSText.selectAll(_:)), keyEquivalent: "a")
        editItem.submenu = edit
        let winItem = NSMenuItem(); main.addItem(winItem)
        let win = NSMenu(title: "Window")
        win.addItem(withTitle: "Minimise", action: #selector(minimise), keyEquivalent: "m").target = self
        let toggle = NSMenuItem(title: "Window or Full Screen", action: #selector(toggleWindow), keyEquivalent: "f")
        toggle.keyEquivalentModifierMask = [.command, .control]
        toggle.target = self
        win.addItem(toggle)
        let rail = NSMenuItem(title: "Rail or Full Screen", action: #selector(toggleRail), keyEquivalent: "r")
        rail.keyEquivalentModifierMask = [.command, .control]
        rail.target = self
        win.addItem(rail)
        win.addItem(withTitle: "Fit the Front App Beside the Rail", action: #selector(dockFront), keyEquivalent: "").target = self
        winItem.submenu = win
        NSApp.mainMenu = main
    }
}

let app = NSApplication.shared
let deck = Deck()
app.delegate = deck
app.setActivationPolicy(.regular)
app.run()
