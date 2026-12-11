// VITHOBA MM-2: the deck on the Mac mini, showing the Vithoba page (http://127.0.0.1:7700).
// Two ways to show it, switched from the page's WINDOW / FULL SCREEN button or Control+Command+F:
//   full screen: borderless over the whole screen, no browser bars, no dock, no menu bar (the deck on the BenQ);
//   window: an ordinary Mac window with the red, yellow and green buttons, which can be moved and resized; its place
//   and size are remembered.
// The page's MINIMISE and CLOSE buttons, Command+M, Command+H, Command+Q and Command+R (reload) work in both.
// Closing the deck leaves the brain running. If Vithoba is not answering yet (just after start-up), it waits and retries.
import Cocoa
import WebKit

final class DeckWindow: NSWindow {
    override var canBecomeKey: Bool { return true }
    override var canBecomeMain: Bool { return true }
}

final class Deck: NSObject, NSApplicationDelegate, NSWindowDelegate, WKNavigationDelegate, WKUIDelegate, WKScriptMessageHandler {
    var window: DeckWindow!
    var web: WKWebView!
    var retry: Timer?
    var windowed = UserDefaults.standard.bool(forKey: "windowed")
    var switching = false
    let address = URL(string: "http://127.0.0.1:7700/")!
    let waiting = """
    <html><body style="background:#070808;color:#d39e46;font:600 28px Menlo,monospace;display:flex;align-items:center;justify-content:center;height:100vh;margin:0;letter-spacing:.08em">
    WAKING VITHOBA…</body></html>
    """

    func applicationDidFinishLaunching(_ note: Notification) {
        buildMenu()
        let frame = NSScreen.main?.frame ?? NSRect(x: 0, y: 0, width: 2560, height: 1440)
        window = DeckWindow(contentRect: frame, styleMask: [.borderless], backing: .buffered, defer: false)
        window.backgroundColor = NSColor(calibratedRed: 7 / 255, green: 8 / 255, blue: 8 / 255, alpha: 1)
        window.isReleasedWhenClosed = false
        window.title = "Vithoba"
        window.delegate = self
        let config = WKWebViewConfiguration()
        config.userContentController.add(self, name: "vithoba")      // the page's window buttons talk to us here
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
        showDeck()
    }

    // ------------------------------------------------------------ full screen or a window
    func arrange() {
        switching = true
        let screen = window.screen ?? NSScreen.main
        let full = screen?.frame ?? NSRect(x: 0, y: 0, width: 2560, height: 1440)
        if windowed {
            window.styleMask = [.titled, .closable, .miniaturizable, .resizable]
            window.title = "Vithoba"
            window.minSize = NSSize(width: 960, height: 600)
            NSApp.presentationOptions = []
            let visible = screen?.visibleFrame ?? full
            var f = NSRectFromString(UserDefaults.standard.string(forKey: "windowFrame") ?? "")
            if f.width < 960 || f.height < 600 || !visible.intersects(f) {
                let w = min(1600, visible.width * 0.8), h = min(900, visible.height * 0.8)
                f = NSRect(x: visible.midX - w / 2, y: visible.midY - h / 2, width: w, height: h)
            }
            window.setFrame(f, display: true)
        } else {
            window.styleMask = [.borderless]
            window.setFrame(full, display: true)
            if NSApp.isActive { NSApp.presentationOptions = [.hideDock, .hideMenuBar] }
        }
        window.makeFirstResponder(web)
        switching = false
        tell()
    }

    func setWindowed(_ on: Bool) {
        if on == windowed { return }
        windowed = on
        UserDefaults.standard.set(on, forKey: "windowed")
        arrange()
        window.makeKeyAndOrderFront(nil)
    }

    @objc func toggleWindow() { setWindowed(!windowed) }

    @objc func minimise() {
        if windowed { window.miniaturize(nil) } else { NSApp.hide(nil) }   // full screen: hidden; the Dock icon brings it back
    }

    @objc func closeDeck() { NSApp.terminate(nil) }

    func remember() {
        if windowed && !switching { UserDefaults.standard.set(NSStringFromRect(window.frame), forKey: "windowFrame") }
    }
    func windowDidMove(_ notification: Notification) { remember() }
    func windowDidResize(_ notification: Notification) { remember() }

    // tell the page how it is being shown, so its button says WINDOW or FULL SCREEN
    func tell() {
        let mode = windowed ? "window" : "full"
        web?.evaluateJavaScript("window.vithobaApp && window.vithobaApp('" + mode + "')", completionHandler: nil)
    }

    func userContentController(_ controller: WKUserContentController, didReceive message: WKScriptMessage) {
        guard let what = message.body as? String else { return }
        switch what {
        case "close": closeDeck()
        case "minimise": minimise()
        case "window": setWindowed(true)
        case "full": setWindowed(false)
        case "hello": tell()
        default: break
        }
    }

    // ------------------------------------------------------------ the app
    func applicationShouldTerminateAfterLastWindowClosed(_ app: NSApplication) -> Bool { return true }

    func applicationDidBecomeActive(_ note: Notification) {
        NSApp.presentationOptions = windowed ? [] : [.hideDock, .hideMenuBar]
        window?.makeKeyAndOrderFront(nil)
    }

    @objc func screensChanged() {
        if !windowed, let f = (window.screen ?? NSScreen.main)?.frame { window.setFrame(f, display: true) }
    }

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

    // links that would open a new window stay in this one, only for Vithoba's own pages
    func webView(_ webView: WKWebView, createWebViewWith configuration: WKWebViewConfiguration,
                 for navigationAction: WKNavigationAction, windowFeatures: WKWindowFeatures) -> WKWebView? {
        if let u = navigationAction.request.url, u.host == "127.0.0.1" { webView.load(navigationAction.request) }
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
        winItem.submenu = win
        NSApp.mainMenu = main
    }
}

let app = NSApplication.shared
let deck = Deck()
app.delegate = deck
app.setActivationPolicy(.regular)
app.run()
