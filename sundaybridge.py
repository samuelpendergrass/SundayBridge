#!/usr/bin/env python3
"""
SundayBridge: the captions server as a Mac app, with a menu bar icon and an operator window.

  python sundaybridge.py        (run inside the .venv you use for server.py)

Closing the window leaves captions running; Quit is in the menu bar. The operator controls are
reachable from this Mac only. Phones still use the viewer page, which is called Live Captions.
Needs: pip install pyobjc-framework-Cocoa pyobjc-framework-WebKit
"""
import multiprocessing
import os
import plistlib
import secrets
import subprocess
import sys
import threading
from pathlib import Path

import paths

NAME = "SundayBridge"
HERE = Path(__file__).resolve().parent
LABEL = "church.sundaybridge"
OLD_LABEL = "church.captions.server"  # autostart_mac.py, which this replaces
AGENTS = Path.home() / "Library" / "LaunchAgents"
VIEWER_PORT, OPERATOR_PORT = 8080, 8081


# ---- what the menu bar shows (no Mac libraries needed, so it can be tested) ---------------
def kind(state):
    """live, ready, problem, loading or monitoring (the same rule as the window)."""
    engine, sched = state["engine"], state["schedule"]
    if engine["state"] == "running":
        return "live"
    if engine["state"] in ("loading", "monitoring"):
        return engine["state"]
    if engine.get("error") or (sched["on"] and sched["window"] and not sched["held"]):
        return "problem"
    return "ready"


def menu_model(state, title):
    """(icon, header, [(label, action) or None for a divider])."""
    k = kind(state)
    paused = bool(state["settings"].get("paused"))
    mic, update = state.get("mic") or "", state.get("update") or ""
    icon = {"live": "circle.fill", "problem": "exclamationmark.triangle.fill"}.get(k, "circle")
    if mic:
        icon = "exclamationmark.triangle.fill"
    # the same rule as the window: only captions the schedule runs carry the plan's title
    sched = state["schedule"]
    if k == "ready" or not sched.get("window") or sched.get("by_hand") or sched.get("held"):
        title = ""
    word = {"live": "Off" if paused else "Live", "ready": "Ready", "problem": "Problem",
            "loading": "Starting", "monitoring": "Monitoring"}[k]
    phones = state["engine"].get("viewers") or 0
    header = [word, title or "Live Captions"]
    if k == "live":
        header.append(f"{phones} phone" + ("" if phones == 1 else "s"))
    items = [(f"Open {NAME}", "open")]
    if k == "live":
        items.append(("Turn live captions on" if paused else "Turn live captions off", "pause"))
    elif k == "problem":
        items.append(("Retry now", "start"))
    elif k == "ready":
        items.append(("Start captions now", "start"))
    if update and k != "live":
        items.append((f"Update to {update}…", "open"))
    items += [("Copy public link" if state.get("public_url") else "Copy link", "copy"), None,
              ("Start at login", "login"), (f"Quit {NAME}…" if k == "live" else f"Quit {NAME}", "quit")]
    return icon, " · ".join(header), items


# ---- start at login ------------------------------------------------------------------------
def login_plist(python=sys.executable, folder=HERE, packaged=paths.PACKAGED):
    if packaged:  # the app is its own program; its log goes with the rest of its data
        folder, command = paths.data_dir(), [str(python)]
    else:
        command = [str(python), str(folder / "sundaybridge.py")]
    log = str(folder / "server.log")
    return {
        "Label": LABEL,
        "ProgramArguments": command,
        "WorkingDirectory": str(folder),
        "RunAtLoad": True,
        "KeepAlive": {"SuccessfulExit": False},  # restart after a crash, not after Quit
        "EnvironmentVariables": {"PATH": "/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin",
                                 "PYTHONUNBUFFERED": "1"},
        "StandardOutPath": log,
        "StandardErrorPath": log,
    }


def starts_at_login(agents=AGENTS):
    """Whether this copy is the one that starts at login (not another copy, such as the project's)."""
    try:
        made = plistlib.loads((agents / f"{LABEL}.plist").read_bytes())
        return made["ProgramArguments"][-1] == login_plist()["ProgramArguments"][-1]
    except (OSError, ValueError, KeyError, IndexError, TypeError, plistlib.InvalidFileException):
        return False


def set_start_at_login(on, agents=AGENTS, run=subprocess.run):
    """Takes effect at the next login. Turning it on also removes the older server-only starter."""
    mine, old = agents / f"{LABEL}.plist", agents / f"{OLD_LABEL}.plist"
    if not on:
        mine.unlink(missing_ok=True)
        return
    agents.mkdir(parents=True, exist_ok=True)
    mine.write_bytes(plistlib.dumps(login_plist()))
    if old.exists():
        run(["launchctl", "bootout", f"gui/{os.getuid()}/{OLD_LABEL}"], capture_output=True)
        old.unlink(missing_ok=True)


def set_up_packaged_environment(env=os.environ):
    """What a Terminal would have given the app and Finder does not."""
    import certifi

    env.setdefault("SSL_CERT_FILE", certifi.where())  # for the relay and model downloads
    # ffmpeg (only for replaying a recording) is in Homebrew's folders
    env["PATH"] = env.get("PATH", "/usr/bin:/bin") + ":/opt/homebrew/bin:/usr/local/bin"


def log_to_file(folder):
    """The app has no Terminal to print to."""
    log = open(folder / "server.log", "a", encoding="utf-8", buffering=1)
    sys.stdout = sys.stderr = log


def page_can_ask(path, loading):
    """Whether the window shows the operator page, ready to put a question on screen."""
    return path == "/app" and not loading


def mic_problem(status):
    """What to say for macOS's answer about the microphone (AVAuthorizationStatus), or ""."""
    if status == 0:  # not asked yet, or an updated app it takes for a new one
        return "macOS is asking to let SundayBridge use the microphone. Choose Allow."
    if status in (1, 2):  # restricted or denied
        return ("SundayBridge isn't allowed to use the microphone, so captions would be silent. Turn it on in "
                "System Settings, Privacy & Security, Microphone, then open SundayBridge again.")
    return ""


# ---- the Mac app -----------------------------------------------------------------------------
def run():
    try:
        import AppKit
        import Foundation
        import objc
        import WebKit
    except ImportError:
        sys.exit("The Mac parts are missing. Run:\n"
                 "  pip install pyobjc-framework-Cocoa pyobjc-framework-WebKit")
    if paths.PACKAGED:
        set_up_packaged_environment()
        paths.data_dir().mkdir(parents=True, exist_ok=True)
        log_to_file(paths.data_dir())
    import server

    data = paths.prepare()
    nsapp = AppKit.NSApplication.sharedApplication()
    nsapp.setActivationPolicy_(AppKit.NSApplicationActivationPolicyRegular)  # in the Dock and Command-Tab
    info = Foundation.NSBundle.mainBundle().infoDictionary()
    info["CFBundleName"] = NAME

    def ask(message, yes, no="Cancel"):
        alert = AppKit.NSAlert.alloc().init()
        alert.setMessageText_(NAME)
        alert.setInformativeText_(message)
        alert.addButtonWithTitle_(yes)
        if no:
            alert.addButtonWithTitle_(no)
        nsapp.activateIgnoringOtherApps_(True)
        return alert.runModal() == AppKit.NSAlertFirstButtonReturn

    app = server.build(data / "settings.json")
    if paths.PACKAGED:  # ask now, with someone at the Mac, not when a service starts
        import AVFoundation

        audio = AVFoundation.AVMediaTypeAudio
        mic = lambda: int(AVFoundation.AVCaptureDevice.authorizationStatusForMediaType_(audio))
        if mic() == 0:
            AVFoundation.AVCaptureDevice.requestAccessForMediaType_completionHandler_(audio, lambda granted: None)
        app.mic = lambda: mic_problem(mic())
    app.local_key = secrets.token_urlsafe(32)
    try:
        server.serve(app, ("0.0.0.0", VIEWER_PORT), ("127.0.0.1", OPERATOR_PORT))
    except OSError as e:
        ask(f"Could not start ({e}). Another copy of the captions server is probably running. "
            "Quit it first (look in the menu bar). If you used autostart_mac.py, run: "
            "python autostart_mac.py uninstall", "OK", None)
        sys.exit(1)
    app.viewer_url = f"http://{server.lan_ip()}:{VIEWER_PORT}"
    server.start_services(app)
    # keeps the Mac from idle sleeping for as long as this program runs
    subprocess.Popen(["/usr/bin/caffeinate", "-i", "-w", str(os.getpid())])
    home = f"http://localhost:{OPERATOR_PORT}"  # "localhost", as Planning Center sends people back there

    def in_background(work):
        threading.Thread(target=work, daemon=True).start()

    class Controller(AppKit.NSObject, protocols=[objc.protocolNamed("WKUIDelegate")]):
        window = None
        item = None
        shown = None
        sure_to_quit = False  # the page has already asked

        # -- window
        @objc.python_method
        def show(self):
            if self.window is None:
                style = (AppKit.NSWindowStyleMaskTitled | AppKit.NSWindowStyleMaskClosable
                         | AppKit.NSWindowStyleMaskMiniaturizable | AppKit.NSWindowStyleMaskResizable)
                self.window = AppKit.NSWindow.alloc().initWithContentRect_styleMask_backing_defer_(
                    Foundation.NSMakeRect(0, 0, 940, 720), style, AppKit.NSBackingStoreBuffered, False)
                self.window.setTitle_(NAME)
                self.window.setReleasedWhenClosed_(False)
                self.window.setContentMinSize_(Foundation.NSMakeSize(620, 560))
                self.window.setAppearance_(AppKit.NSAppearance.appearanceNamed_(AppKit.NSAppearanceNameDarkAqua))
                web = WebKit.WKWebView.alloc().initWithFrame_(Foundation.NSMakeRect(0, 0, 940, 720))
                web.setUIDelegate_(self)
                self.window.setContentView_(web)
                self.window.center()
                url = Foundation.NSURL.URLWithString_(f"{home}/app?key={app.local_key}")
                web.loadRequest_(Foundation.NSURLRequest.requestWithURL_(url))
            nsapp.activateIgnoringOtherApps_(True)
            self.window.makeKeyAndOrderFront_(None)

        # -- the Dock picture: the submark (or logo) from Appearance, on a dark tile
        iconed = None

        @objc.python_method
        def dockIcon(self):
            kind = "submark" if app.s.d.get("submark_type") else "logo"
            seen = (kind, app.s.d.get(f"{kind}_type"), app.s.d.get(f"{kind}_ver"))
            if seen == self.iconed:
                return
            self.iconed = seen
            try:
                found = app.logo(kind)
                mark = found and AppKit.NSImage.alloc().initWithData_(
                    Foundation.NSData.dataWithBytes_length_(found[0], len(found[0])))
                if not mark or not mark.size().width or not mark.size().height:
                    nsapp.setApplicationIconImage_(None)
                    return
                tile = AppKit.NSImage.alloc().initWithSize_(Foundation.NSMakeSize(512, 512))
                tile.lockFocus()
                light = app.s.d.get("logo_plate")
                (AppKit.NSColor.whiteColor() if light else
                 AppKit.NSColor.colorWithSRGBRed_green_blue_alpha_(0.08, 0.05, 0.14, 1.0)).setFill()
                AppKit.NSBezierPath.bezierPathWithRoundedRect_xRadius_yRadius_(
                    Foundation.NSMakeRect(50, 50, 412, 412), 92, 92).fill()
                scale = min(300 / mark.size().width, 300 / mark.size().height)
                w, h = mark.size().width * scale, mark.size().height * scale
                mark.drawInRect_(Foundation.NSMakeRect(256 - w / 2, 256 - h / 2, w, h))
                tile.unlockFocus()
                nsapp.setApplicationIconImage_(tile)
            except Exception as e:  # noqa: BLE001  (a picture must never stop the app)
                print(f"[dock icon] {type(e).__name__}: {e}", file=sys.stderr)

        # -- links that open a new window
        # No confirm or file-window handlers: answering WebKit from here ended the app. The page
        # asks its own questions, and files are chosen by a separate program.
        def webView_createWebViewWithConfiguration_forNavigationAction_windowFeatures_(
                self, web, config, action, features):
            AppKit.NSWorkspace.sharedWorkspace().openURL_(action.request().URL())  # the real browser
            return None

        # -- a service has finished: the window offers its log, without taking the keyboard
        offered = ()

        @objc.python_method
        def offerLog(self, finished, k):
            if k != "ready" or not set(finished) - set(self.offered):
                return  # nothing new, or the next service is on already: it is offered after that
            self.offered = tuple(finished)
            if self.window is None:
                self.show()
            elif not self.window.isMiniaturized():
                self.window.orderFrontRegardless()
            nsapp.requestUserAttention_(AppKit.NSInformationalRequest)  # one bounce in the Dock

        # -- menu bar
        def refresh_(self, timer):
            self.dockIcon()
            state = app.state_for_menu()
            self.offerLog(state["finished"], kind(state))
            state["mic"] = app.mic() if app.mic else ""
            card = app.planning.card()
            model = menu_model(state, (card or {}).get("title") or (card or {}).get("name"))
            seen = (model, starts_at_login())
            if seen == self.shown:
                return
            self.shown = seen
            icon, header, items = model
            image = AppKit.NSImage.imageWithSystemSymbolName_accessibilityDescription_(icon, header)
            image.setTemplate_(True)
            self.item.button().setImage_(image)
            self.item.button().setToolTip_(f"{NAME}: {header}")
            menu = AppKit.NSMenu.alloc().init()
            menu.setAutoenablesItems_(False)
            top = menu.addItemWithTitle_action_keyEquivalent_(header, None, "")
            top.setEnabled_(False)
            menu.addItem_(AppKit.NSMenuItem.separatorItem())
            for entry in items:
                if entry is None:
                    menu.addItem_(AppKit.NSMenuItem.separatorItem())
                    continue
                label, action = entry
                row = menu.addItemWithTitle_action_keyEquivalent_(label, "pick:", "")
                row.setTarget_(self)
                row.setRepresentedObject_(action)
                if action == "login":
                    row.setState_(1 if starts_at_login() else 0)
            self.item.setMenu_(menu)

        def pick_(self, row):
            action = str(row.representedObject())
            engine = app.engine
            if action == "open":
                self.show()
            elif action == "pause":
                engine.after_settings(app.s.update({"paused": not app.s.d.get("paused")}))
            elif action == "start":
                def start():
                    app.scheduler.operator("start")
                    engine.start(True)
                in_background(start)
            elif action == "copy":
                board = AppKit.NSPasteboard.generalPasteboard()
                board.clearContents()
                board.setString_forType_(app.relay_url or app.viewer_url + "/", AppKit.NSPasteboardTypeString)
            elif action == "login":
                set_start_at_login(not starts_at_login())
            elif action == "quit":
                nsapp.terminate_(None)

        # -- quitting
        def quitFromPage_(self, sender):
            self.sure_to_quit = True
            nsapp.terminate_(None)

        @objc.python_method
        def page_ready(self):
            web = self.window.contentView() if self.window else None
            url = web.URL() if web else None
            return bool(url) and page_can_ask(str(url.path()), web.isLoading())

        # -- app life
        def applicationShouldTerminate_(self, sender):
            if app.engine.state == "running" and not self.sure_to_quit:
                if self.page_ready():  # the page asks, then comes back through quitFromPage_
                    self.show()
                    app.op_hub.publish({"type": "ask_quit"})
                    return AppKit.NSTerminateCancel
                # the window is somewhere else (signing in, say), so the Mac's own box asks
                if not ask(f"Captions are live. Quitting {NAME} stops them on every phone.", "Quit"):
                    return AppKit.NSTerminateCancel
            server.shut_down(app)
            return AppKit.NSTerminateNow

        def applicationShouldTerminateAfterLastWindowClosed_(self, sender):
            return False

        def applicationDidBecomeActive_(self, note):
            # Command-Tab back after the window was closed brings it back
            w = self.window
            if w is not None and not w.isVisible() and not w.isMiniaturized() and nsapp.modalWindow() is None:
                self.show()

        def applicationShouldHandleReopen_hasVisibleWindows_(self, sender, visible):
            self.show()
            return True

    # without an Edit menu, copy and paste do not work inside the window
    bar = AppKit.NSMenu.alloc().init()
    for title, rows in (("", [(f"Quit {NAME}", "terminate:", "q")]),
                        ("Edit", [("Cut", "cut:", "x"), ("Copy", "copy:", "c"), ("Paste", "paste:", "v"),
                                  ("Select All", "selectAll:", "a")]),
                        ("Window", [("Close", "performClose:", "w"), ("Minimize", "performMiniaturize:", "m")])):
        holder = bar.addItemWithTitle_action_keyEquivalent_(title, None, "")
        sub = AppKit.NSMenu.alloc().initWithTitle_(title)
        for label, action, key in rows:
            sub.addItemWithTitle_action_keyEquivalent_(label, action, key)
        holder.setSubmenu_(sub)
    nsapp.setMainMenu_(bar)

    controller = Controller.alloc().init()
    nsapp.setDelegate_(controller)
    # the window's Quit and Start at login; quitting has to happen on the app's main thread
    app.updater.quit = lambda: app.on_quit()
    app.on_quit = lambda: controller.performSelectorOnMainThread_withObject_waitUntilDone_("quitFromPage:", None, False)
    app.login = (starts_at_login, set_start_at_login)
    controller.item = AppKit.NSStatusBar.systemStatusBar().statusItemWithLength_(
        AppKit.NSVariableStatusItemLength)
    controller.refresh_(None)
    Foundation.NSTimer.scheduledTimerWithTimeInterval_target_selector_userInfo_repeats_(
        1.0, controller, "refresh:", None, True)
    controller.show()
    nsapp.run()


if __name__ == "__main__":
    multiprocessing.freeze_support()  # a helper process must not open a second app
    if "--self-test" in sys.argv:
        import selftest

        selftest.main(sys.argv)
    else:
        run()
