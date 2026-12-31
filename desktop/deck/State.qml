pragma Singleton
import QtQuick
import QtCore
import Quickshell
import Quickshell.Io
import Thor.Input
import "."
import ".." as Shell
import "../settings" as Settings
import "share.js" as Share

// The deck is the home of the bottom screen: a keyboard and trackpad for the top
// screen and docked monitors, where all windows are. In place of the letters it can
// show the apps, for the keyboard's own Apps key, or the action center, which the AYN
// button opens. Everything else that opens the apps does so over the windows, on the
// screen with the mouse: see Palette.
Singleton {
  id: root
  readonly property string primary: Quickshell.env("ARMADA_PRIMARY_CONNECTOR") || ""
  readonly property string secondary: Quickshell.env("ARMADA_SECONDARY_CONNECTOR") || ""
  readonly property bool twoScreens: Quickshell.screens.length > 1 && hasScreen(secondary)
  // What thor-screen turned off. Such a screen keeps its windows, but nobody sees them.
  property bool topOn: true
  property bool bottomOn: true
  // Without the bottom screen, everything is on the top one.
  readonly property bool hasOwnScreen: twoScreens && bottomOn
  readonly property string outputName: hasOwnScreen ? secondary
      : hasScreen(primary) ? primary : Quickshell.screens[0]?.name ?? ""
  // Monitors on a dock. With the lid closed, they are the only screens.
  readonly property var monitors: primary === "" ? []
      : Quickshell.screens.map(screen => screen.name).filter(name => name !== primary && name !== secondary)
  readonly property bool docked: monitors.length > 0
  // The one of the others that was in use last.
  property string inUse: ""
  readonly property string focusedName: Shell.NiriMsg.focusedOutputName
  onFocusedNameChanged: if (focusedName && focusedName !== secondary) inUse = focusedName
  // The screen that the keys and buttons act on.
  readonly property string targetName: {
    if (docked && monitors.includes(inUse)) return inUse;
    if (docked && !(topOn && hasScreen(primary))) return monitors[0];
    if (twoScreens && hasScreen(primary)) return primary;
    return Quickshell.screens.find(screen => !twoScreens || screen.name !== secondary)?.name ?? "";
  }

  // What is open: "", "apps", "find" (the letters look for an app) or "center".
  property string view: ""
  readonly property bool appsOpen: view === "apps" || view === "find"
  readonly property bool shown: hasOwnScreen || view === "center" && !twoScreens
  // The screen that the palette is on, if it is open.
  property string paletteName: ""
  readonly property bool paletteShown: paletteName !== ""
  Binding { target: Ground; property: "drawsGlass"; value: root.hasOwnScreen }
  // Notifications show there.
  readonly property string noticeName: topOn || docked || !hasOwnScreen ? targetName : secondary

  // The screenshot that shows for a while: see Screenshot.
  property var shot: null

  function hasScreen(name) { return Quickshell.screens.some(screen => screen.name === name); }
  function isKeyboard(name) { return twoScreens && name === secondary; }
  // Not on the keyboard's screen, nor on one that is dark.
  function takesPalette(name) {
    return hasScreen(name) && !isKeyboard(name) && (topOn || name !== primary);
  }
  function openOn(name) {
    if (!takesPalette(name)) return;
    show("");
    // Only the screen with the focus gets the keys, and apps open there.
    if (Shell.NiriMsg.focusedOutputName !== name) niri(["focus-monitor", name]);
    paletteName = name;
  }
  // Where the mouse is, or after a touch, where the focus is.
  function open() { if (!cursor.running) cursor.running = true; }
  function close() { show(""); }
  function toggle() {
    if (paletteShown) close();
    else open();
  }
  Process {
    id: cursor
    command: ["niri", "msg", "--json", "output-under-cursor"]
    stdout: StdioCollector {
      onStreamFinished: {
        let name = null;
        try { name = JSON.parse(text); }
        catch (e) { console.warn("Palette:", e); }
        root.openOn([name, Shell.NiriMsg.focusedOutputName, root.targetName]
            .concat(Quickshell.screens.map(screen => screen.name)).find(root.takesPalette) ?? "");
      }
    }
  }
  // The keys go to another screen now.
  Connections {
    target: Shell.NiriMsg
    function onFocusedOutputNameChanged() {
      if (root.paletteShown && Shell.NiriMsg.focusedOutputName !== root.paletteName) root.close();
    }
  }
  // For an empty workspace on that screen: the list on the bottom screen, if it is on.
  function openList(name) {
    if (hasOwnScreen) show("apps");
    else openOn(name);
  }
  // The keyboard's Apps key.
  function toggleApps() { show(appsOpen ? "" : "apps"); }
  // The AYN button. "woke" says that it just turned the bottom screen on.
  function ayn(woke) {
    show(woke || view !== "center" ? "center" : "");
    // The keyboard starts again then, and hears of the text field that was in use before.
    if (woke) settle(3000);
  }
  // Something uses a text field now, so the letters take the place of the action center.
  function textFieldUsed() { if (!settling.running) typeNow(); }
  function typeNow() {
    if (view !== "center" || !hasOwnScreen) return;
    // They stay over an app that has this screen.
    lifted = false;
    show("");
  }
  // Android's text fields, see android-windows. It only looks for them while this listens.
  property bool androidField: false
  Socket {
    path: "/run/thor-android/text-fields"
    connected: root.view === "center" && root.hasOwnScreen && root.androidWindow
    onConnectedChanged: root.androidField = false
    parser: SplitParser {
      onRead: line => {
        root.androidField = line === "true";
        if (root.androidField) root.textFieldUsed();
      }
    }
  }
  // What the action center does itself can move the focus.
  function settle(time) {
    settling.interval = time;
    settling.restart();
  }
  Timer { id: settling }
  function show(next) {
    query = "";
    hit = 0;
    guided = false;
    if (next === "center") settle(1000);
    paletteName = "";
    view = next;
    // An app that has this screen would cover it.
    if (next && guest && !raised) {
      raise(true);
      lifted = true;
    } else if (!next && lifted) {
      raised = false;
    }
  }
  // Only until what is open closes.
  property bool lifted: false
  onRaisedChanged: if (!raised) lifted = false
  function setScreen(name, on) { Quickshell.execDetached(["thor-screen", name, on ? "on" : "off"]); }

  // The apps, and those that fit what was typed: first those with a word that
  // starts like it.
  property string query: ""
  readonly property var apps: DesktopEntries.applications.values
      // Game Mode is in the action center.
      .filter(app => !app.noDisplay && !app.command.some(word => word.includes("steamos-session-select")))
      .sort((a, b) => a.name.toLowerCase().localeCompare(b.name.toLowerCase()))
  readonly property var found: Share.search(apps, query, app => app.name)
  // For the palette.
  readonly property var commands: [
    {name: "Turn on the bottom screen", icon: Qt.resolvedUrl("icons/bottom-screen.svg"), words: "keyboard",
      can: twoScreens && !bottomOn, run: () => setScreen("bottom", true)},
    {name: "Overview", icon: Qt.resolvedUrl("icons/overview.svg"), words: "windows", can: true,
      run: () => niri(["toggle-overview"])},
    {name: "Settings", icon: Qt.resolvedUrl("icons/settings.svg"), words: "", can: true,
      run: name => Settings.State.open(name)},
    {name: "Show or hide the sidebar", icon: Qt.resolvedUrl("icons/sidebar.svg"), words: "", can: true,
      run: () => sidebarToggled()}
  ]
  signal sidebarToggled
  readonly property var foundCommands: Share.search(commands.filter(command => command.can), query,
      command => command.name + " " + command.words)
  function runCommand(command) {
    const name = paletteName;
    close();
    command.run(name);
  }
  function isOpen(app) { return windows.some(w => w.app && DesktopEntries.heuristicLookup(w.app)?.id === app.id); }

  function launch(app) {
    if (app.runInTerminal) Quickshell.execDetached(["kitty"].concat(app.command));
    else app.execute();
    Quickshell.execDetached(["niri", "msg", "action", "close-overview"]);
    close();
  }

  // The controller. Its keys go to what is open on the bottom screen, which has no
  // keyboard focus, and otherwise to where the keyboard types.
  readonly property bool panelOpen: shown && view !== ""
  // niri has keys for the overview, but not for a keyboard that a program plays.
  readonly property bool inOverview: Shell.NiriMsg.overviewOpen && !panelOpen && !paletteShown && !Settings.State.opened
      && !FilePicker.opened && !Ask.shown
  // Shows what its buttons act on. The first press only shows it.
  property bool guided: false
  signal pressed(int code)
  // The right stick, in a panel or in Settings.
  signal turned(real dy)
  // In the search, Enter opens this one.
  property int hit: 0
  onFoundChanged: hit = 0

  readonly property bool androidWindow: Shell.NiriMsg._windows[targetWindow]?.appId.startsWith("waydroid.") ?? false
  Gamepad {
    readonly property var window: Shell.NiriMsg._windows[root.targetWindow] ?? null
    browsing: window !== null && !window.isFullscreen
        && !!DesktopEntries.heuristicLookup(window.appId)?.categories.includes("WebBrowser")
    // Not in the overview, where the buttons choose a window.
    android: root.androidWindow && window.isFullscreen && !Shell.NiriMsg.overviewOpen
    onKey: (code, pressed) => root.padKey(code, pressed)
    onButton: (code, pressed) => VirtualInput.button(code, pressed)
    onMoved: (dx, dy) => VirtualInput.move(dx, dy)
    onScrolled: (dx, dy) => {
      if (Ask.shown) root.turned(dy);
      else if (FilePicker.opened) FilePicker.turned(dy);
      else if (root.shown && root.view === "apps" || Settings.State.opened || Account.shown) root.turned(dy);
      else VirtualInput.scrollFocused(dx, dy);
    }
    onAsked: what => root.padAsked(what)
  }

  readonly property int keyEscape: 1
  readonly property int keyTab: 15
  readonly property int keyEnter: 28
  readonly property int keyUp: 103
  readonly property int keyLeft: 105
  readonly property int keyRight: 106
  readonly property int keyDown: 108
  readonly property int keyBack: 158
  // Those that went to a window have to go up there too.
  property var typing: []
  function padKey(code, down) {
    if (!down) {
      if (again.code === code) again.stop();
      if (typing.includes(code)) VirtualInput.key(code, false);
      typing = typing.filter(other => other !== code);
    } else if (!panelOpen && !inOverview) {
      typing = typing.concat(code);
      VirtualInput.key(code, true);
    } else {
      again.stop();
      padPressed(code);
      if (code < keyUp) return;
      again.code = code;
      again.interval = 350;
      again.start();
    }
  }
  function padPressed(code) {
    if (inOverview) {
      const action = {[keyLeft]: "focus-column-left", [keyRight]: "focus-column-right",
        [keyUp]: "focus-window-or-workspace-up", [keyDown]: "focus-window-or-workspace-down",
        [keyEnter]: "close-overview", [keyEscape]: "close-overview"}[code];
      if (action) niri([action]);
    } else if (code === keyEscape) {
      close();
    } else if (view === "find") {
      if (code === keyLeft) hit = Math.max(0, hit - 1);
      if (code === keyRight) hit = Math.min(Math.min(found.length, 8) - 1, hit + 1);
      if (code === keyEnter && found.length) launch(found[hit]);
    } else if (!guided) {
      guided = true;
    } else {
      pressed(code === keyTab ? keyDown : code);
    }
  }
  // Windows repeat a key by themselves.
  Timer {
    id: again
    property int code
    repeat: true
    onTriggered: {
      interval = 70;
      if (root.panelOpen || root.inOverview) root.padPressed(code);
      else stop();
    }
  }

  function padAsked(what) {
    // Nothing else opens over a question or the setup.
    if (Ask.shown) {
      if (what === "back" || what === "close") Ask.leave();
      return;
    }
    if (Account.shown) {
      if (what === "back") Account.back();
      return;
    }
    if (FilePicker.opened) {
      if (what === "back") FilePicker.back();
      if (what === "previous" || what === "next") FilePicker.stepped(what === "next" ? 1 : -1);
      if (["back", "previous", "next"].includes(what)) return;
      FilePicker.cancel();
      if (what === "close") return;
    }
    const panel = panelOpen || paletteShown;
    if (what === "apps") {
      Settings.State.close();
      toggle();
    } else if (what === "previous" || what === "next") {
      const ids = windowsInOrder();
      const now = ids.indexOf(targetWindow);
      const next = ids[(now + (what === "next" ? 1 : ids.length - 1)) % ids.length];
      if (now >= 0 && next !== targetWindow) niri(["focus-window", "--id", next]);
    } else if (what === "overview") {
      Settings.State.close();
      close();
      niri(["toggle-overview"]);
    } else if (what === "close") {
      if (panel) close();
      else if (Settings.State.opened) Settings.State.close();
      else act("close-window");
    } else if (what === "home") {
      Settings.State.close();
      close();
      if (Shell.NiriMsg.overviewOpen || windowsInOrder().length) {
        niri(["toggle-overview"]);
      } else if (!panel) {
        open();
      }
    } else if (what === "back") {
      if (view === "find") {
        show("apps");
        guided = true;
      } else if (panel) {
        close();
      } else if (Settings.State.opened) {
        Settings.State.back();
      } else if (Shell.NiriMsg.overviewOpen) {
        niri(["close-overview"]);
      } else if (androidWindow) {
        // Escape only goes back in apps that have no use for it themselves.
        VirtualInput.key(keyBack, true);
        VirtualInput.key(keyBack, false);
      } else {
        // Alt and Left go back in browsers and in Dolphin.
        for (const [code, down] of [[56, true], [keyLeft, true], [keyLeft, false], [56, false]])
          VirtualInput.key(code, down);
      }
    }
  }
  // As they are beside and below each other on the target screen.
  function windowsInOrder() {
    const spaces = Shell.NiriMsg.workspaces.filter(w => w.output === targetName);
    const place = w => [spaces.find(space => space.id === w.workspaceId).idx].concat(w.layout?.pos_in_scrolling_layout ?? [999, w.id]);
    return Object.values(Shell.NiriMsg._windows).filter(w => !w.layout?.is_behind_tab && spaces.some(space => space.id === w.workspaceId))
        .map(w => ({id: w.id, place: place(w)}))
        .sort((a, b) => a.place[0] - b.place[0] || a.place[1] - b.place[1] || a.place[2] - b.place[2])
        .map(w => w.id);
  }

  // The window that the target screen shows.
  readonly property var targetWindow: Shell.NiriMsg.workspaces.find(w => w.output === targetName && w.isActive)?.activeWindowId ?? null
  function act(action) {
    if (targetWindow || guest) niri([action, "--id", targetWindow || guest]);
  }

  // Some apps show something on both screens, like DS emulators. Their second
  // window gets the bottom screen, over the keyboard, for as long as it is open.
  // Other windows there would be stuck behind the keyboard, so they go to the top
  // one. That happens when it was off, or a window is dragged there.
  readonly property var windows: {
    const workspaces = Shell.NiriMsg.workspaces;
    return Object.values(Shell.NiriMsg._windows).map(w => {
      const output = workspaces.find(workspace => workspace.id === w.workspaceId)?.output ?? "";
      return {id: w.id, app: w.appId, floating: w.isFloating, output: output,
        full: w.isFullscreen, asked: w.fullscreenOutput};
    });
  }
  property var accepted: []
  property var changedUses: ({})
  readonly property var uses: Object.assign({}, Share.usual, changedUses)
  readonly property var plan: hasOwnScreen ? Share.decide(windows, outputName, uses, accepted)
      : twoScreens ? {guest: 0, bring: 0, leave: windows.find(w => w.output === secondary)?.id ?? 0} : null
  // An app gets the screen again when it is back on.
  onHasOwnScreenChanged: {
    if (!hasOwnScreen) accepted = [];
    if (!hasOwnScreen || appsOpen) close();
  }
  readonly property int guest: plan?.guest ?? 0
  // The keyboard over such an app, after a swipe up from the bottom edge.
  property bool raised: false
  readonly property bool covered: guest !== 0 && !raised

  onGuestChanged: {
    raised = false;
    // Later, because it decides about the guest.
    if (guest) Qt.callLater(accept, guest);
    // Otherwise typing goes to the empty screen.
    else if (hasOwnScreen && hasScreen(targetName)) niri(["focus-monitor", targetName]);
  }
  function accept(id) {
    if (!accepted.includes(id)) accepted = accepted.filter(old => windows.some(w => w.id === old)).concat(id);
  }
  function niri(args) { Quickshell.execDetached(["niri", "msg", "action"].concat(args.map(String))); }
  function raise(up) {
    raised = up && guest !== 0;
    // The keyboard is for the window on the top screen.
    if (raised && targetWindow) niri(["focus-window", "--id", targetWindow]);
    if (!raised) close();
  }

  Timer {
    interval: 300
    repeat: true
    running: (!!root.plan?.leave || !!root.plan?.bring) && !!root.targetName && !Shell.NiriMsg.dragOrigin
    onTriggered: {
      if (root.plan.bring) root.bring(root.windows.find(w => w.id === root.plan.bring));
      else root.sendAway(root.windows.find(w => w.id === root.plan.leave));
    }
  }
  function sendAway(window) {
    // The app's own window is on the top screen, and this one isn't wanted.
    if (window.full && uses[window.app] === false) niri(["fullscreen-window", "--id", window.id]);
    niri(["move-window-to-monitor", "--id", window.id, targetName]);
  }
  function bring(window) {
    const first = Share.windowsOf(windows, window.app).find(w => w.id !== window.id);
    accept(window.id);
    // One after the other.
    Quickshell.execDetached(["sh", "-c", `
      [ "$4" = true ] || niri msg action move-window-to-monitor --id "$1" "$2"
      [ "$5" = true ] || niri msg action fullscreen-window --id "$1"
      niri msg action focus-window --id "$3"`,
      "bring", window.id, outputName, first.id, window.output === outputName, window.full].map(String));
  }

  // The app that the switch in the apps is for.
  readonly property string choice: hasOwnScreen ? Share.choice(windows, guest, targetWindow, uses) : ""
  readonly property bool choiceOn: guest !== 0 || uses[choice] === true
  function choose(on) {
    const app = choice;
    settle(1500);
    changedUses = Object.assign({}, changedUses, {[app]: on});
    file.setText(JSON.stringify(changedUses, null, 2) + "\n");
    accepted = accepted.filter(id => windows.some(w => w.id === id && w.app !== app));
  }
  FileView {
    id: file
    path: StandardPaths.writableLocation(StandardPaths.ConfigLocation) + "/pond-interface/bottom-screen.json"
    printErrors: false
    watchChanges: true
    onFileChanged: reload()
    onLoaded: {
      try { root.changedUses = JSON.parse(text()); }
      catch (e) { console.warn("Bottom screen:", e); }
    }
  }

  FileView {
    path: Quickshell.env("XDG_RUNTIME_DIR") + "/thor/screens.json"
    printErrors: false
    watchChanges: true
    onFileChanged: reload()
    onLoaded: {
      // Empty while it is being written.
      if (!text().trim()) return;
      try {
        const screens = JSON.parse(text());
        root.topOn = screens.top;
        root.bottomOn = screens.bottom;
      } catch (e) { console.warn("Screens:", e); }
    }
  }

  IpcHandler {
    target: "deck"
    function toggle(): void { root.toggle(); }
    function open(): void { root.open(); }
    function close(): void { root.close(); }
    function raise(up: bool): void { root.raise(up); }
    function ayn(woke: bool): void { root.ayn(woke); }
    // Home and Back while a full-screen Android app has the controller, see android-windows.
    function home(): void { root.padAsked("home"); }
    function back(): void { root.padAsked("back"); }
    // Presses keys together, from helium-extensions: a shortcut's Linux key codes.
    function keys(codes: string): void {
      const all = codes.split(" ").map(Number);
      for (const code of all) VirtualInput.key(code, true);
      for (const code of all.reverse()) VirtualInput.key(code, false);
    }
    // From thor-screenshot: what it saved, or nothing to put the card away.
    function screenshot(about: string): void { root.shot = about ? JSON.parse(about) : null; }
  }
}
