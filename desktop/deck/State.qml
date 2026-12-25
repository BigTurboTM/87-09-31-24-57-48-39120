pragma Singleton
import QtQuick
import QtCore
import Quickshell
import Quickshell.Io
import ".." as Shell
import "share.js" as Share

// The deck is the home of the bottom screen: a keyboard and trackpad for the top
// screen, where all windows are. Its Apps key shows the apps in place of the
// letters. With only one screen, the deck opens over the windows to pick an app.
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
  // The screen that the keys and buttons act on.
  readonly property string targetName: twoScreens && hasScreen(primary) ? primary
      : Quickshell.screens.find(screen => !twoScreens || screen.name !== secondary)?.name ?? ""

  property bool appsOpen: false
  readonly property bool shown: hasOwnScreen || appsOpen

  function hasScreen(name) { return Quickshell.screens.some(screen => screen.name === name); }
  function open() { appsOpen = true; }
  function close() { appsOpen = false; }
  function toggle() { appsOpen = !appsOpen; }
  // The AYN button. "woke" says that it just turned the bottom screen on.
  function ayn(woke) { appsOpen = woke || !appsOpen; }
  function setScreen(name, on) { Quickshell.execDetached(["thor-screen", name, on ? "on" : "off"]); }

  function launch(app) {
    if (app.runInTerminal) Quickshell.execDetached(["kitty"].concat(app.command));
    else app.execute();
    Quickshell.execDetached(["niri", "msg", "action", "close-overview"]);
    close();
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
  onHasOwnScreenChanged: if (!hasOwnScreen) accepted = []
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

  // With one screen, a keyboard that opens by itself for text takes over.
  Process {
    running: !root.hasOwnScreen
    command: ["systemd-cat", "-t", "wheekboard", "/usr/bin/wheekboard"]
  }

  IpcHandler {
    target: "deck"
    function toggle(): void { root.toggle(); }
    function open(): void { root.open(); }
    function close(): void { root.close(); }
    function raise(up: bool): void { root.raise(up); }
    function ayn(woke: bool): void { root.ayn(woke); }
  }
}
