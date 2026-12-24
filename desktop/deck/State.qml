pragma Singleton
import QtQuick
import Quickshell
import Quickshell.Io
import ".." as Shell

// The deck is the home of the bottom screen: a keyboard and trackpad for the top
// screen, where all windows are. Its Apps key shows the apps in place of the
// letters. With only one screen, the deck opens over the windows to pick an app.
Singleton {
  id: root
  readonly property string primary: Quickshell.env("ARMADA_PRIMARY_CONNECTOR") || ""
  readonly property string secondary: Quickshell.env("ARMADA_SECONDARY_CONNECTOR") || ""
  readonly property bool hasOwnScreen: Quickshell.screens.length > 1
      && Quickshell.screens.some(screen => screen.name === secondary)
  readonly property string outputName: hasOwnScreen ? secondary : Quickshell.screens[0]?.name ?? ""
  // The screen that the keys and buttons act on.
  readonly property string targetName: hasOwnScreen && hasScreen(primary) ? primary
      : Quickshell.screens.find(screen => !hasOwnScreen || screen.name !== secondary)?.name ?? ""

  property bool appsOpen: false
  readonly property bool shown: hasOwnScreen || appsOpen

  function hasScreen(name) { return Quickshell.screens.some(screen => screen.name === name); }
  function open() { appsOpen = true; }
  function close() { appsOpen = false; }
  function toggle() { appsOpen = !appsOpen; }

  function launch(app) {
    if (app.runInTerminal) Quickshell.execDetached(["konsole", "-e"].concat(app.command));
    else app.execute();
    Quickshell.execDetached(["niri", "msg", "action", "close-overview"]);
    close();
  }

  // The window that the target screen shows.
  readonly property var targetWindow: Shell.NiriMsg.workspaces.find(w => w.output === targetName && w.isActive)?.activeWindowId ?? null
  function act(action) {
    if (targetWindow) Quickshell.execDetached(["niri", "msg", "action", action, "--id", String(targetWindow)]);
  }

  // A window on the bottom screen would be stuck behind the keyboard. That
  // happens when the top screen was off, or a window is dragged there.
  readonly property var strayWindow: hasOwnScreen
      ? Shell.NiriMsg.workspaces.find(w => w.output === outputName && w.activeWindowId)?.activeWindowId : undefined
  Timer {
    interval: 300
    repeat: true
    running: !!root.strayWindow && !!root.targetName && !Shell.NiriMsg.dragOrigin
    onTriggered: Quickshell.execDetached(["niri", "msg", "action", "move-window-to-monitor",
      "--id", String(root.strayWindow), root.targetName])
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
  }
}
