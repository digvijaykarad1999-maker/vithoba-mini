// VITHOBA MM-1: the deck on the Mac mini. A borderless, full-screen window showing the Vithoba page
// (http://127.0.0.1:7700) - no browser bars, no dock, no menu bar. Command+Q quits, Command+H hides,
// Command+R reloads. If Vithoba is not answering yet (just after start-up), it waits and tries again.
import Cocoa
import WebKit

final class DeckWindow: NSWindow {
    override var canBecomeKey: Bool { return true }
    override var canBecomeMain: Bool { return true }
}

final class Deck: NSObject, NSApplicationDelegate, WKNavigationDelegate, WKUIDelegate {
    var window: DeckWindow!
    var web: WKWebView!
    var retry: Timer?
    let address = URL(string: "http://127.0.0.1:7700/")!
    let waiting = """
    <html><body style="background:#07090c;color:#d39e46;font:600 28px Menlo,monospace;display:flex;align-items:center;justify-content:center;height:100vh;margin:0;letter-spacing:.08em">
    WAKING VITHOBA…</body></html>
    """

    func applicationDidFinishLaunching(_ note: Notification) {
        buildMenu()
        let frame = NSScreen.main?.frame ?? NSRect(x: 0, y: 0, width: 2560, height: 1440)
        window = DeckWindow(contentRect: frame, styleMask: [.borderless], backing: .buffered, defer: false)
        window.backgroundColor = NSColor(calibratedRed: 7 / 255, green: 9 / 255, blue: 12 / 255, alpha: 1)
        window.isReleasedWhenClosed = false
        web = WKWebView(frame: NSRect(origin: .zero, size: frame.size), configuration: WKWebViewConfiguration())
        web.navigationDelegate = self
        web.uiDelegate = self
        web.autoresizingMask = [.width, .height]
        window.contentView = web
        window.setFrame(frame, display: true)
        window.makeKeyAndOrderFront(nil)
        NSApp.activate(ignoringOtherApps: true)
        NSApp.presentationOptions = [.hideDock, .hideMenuBar]
        NotificationCenter.default.addObserver(self, selector: #selector(screensChanged),
                                               name: NSApplication.didChangeScreenParametersNotification, object: nil)
        showDeck()
    }

    func applicationShouldTerminateAfterLastWindowClosed(_ app: NSApplication) -> Bool { return true }

    func applicationDidBecomeActive(_ note: Notification) {
        NSApp.presentationOptions = [.hideDock, .hideMenuBar]
        window?.makeKeyAndOrderFront(nil)
    }

    @objc func screensChanged() {
        if let f = NSScreen.main?.frame { window.setFrame(f, display: true) }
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
        NSApp.mainMenu = main
    }
}

let app = NSApplication.shared
let deck = Deck()
app.delegate = deck
app.setActivationPolicy(.regular)
app.run()
