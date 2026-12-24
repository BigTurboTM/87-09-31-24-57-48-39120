pragma Singleton
import QtQuick
import Quickshell
import Quickshell.Io
import ".." as Shell

// The deck is the home of the bottom screen. It shows the apps and controls, or
// the keyboard and trackpad while there are windows to use them with. Windows
// moved to that screen cover it, and opening it brings it in front of them.
Singleton {
  id: root
  readonly property string primary: Quickshell.env("ARMADA_PRIMARY_CONNECTOR") || ""
  readonly property string secondary: Quickshell.env("ARMADA_SECONDARY_CONNECTOR") || ""
  readonly property bool hasOwnScreen: Quickshell.screens.some(screen => screen.name === secondary)
  readonly property string outputName: hasOwnScreen ? secondary : Quickshell.screens[0]?.name ?? ""
  property bool raised: false

  readonly property bool hasWindows: Shell.NiriMsg.workspaces.some(w => w.activeWindowId)
  readonly property bool covered: Shell.NiriMsg.workspaces.some(w => w.output === outputName && w.activeWindowId)
  property bool padWanted: false
  readonly property bool padShown: hasOwnScreen && padWanted && (raised || !covered)
  onHasWindowsChanged: padWanted = hasWindows

  function open() { raised = true; showApps(); }
  function close() { raised = false; padWanted = hasWindows; }
  function showApps() { padWanted = false; }
  function showPad() { padWanted = true; }

  function launch(app) {
    if (app.runInTerminal) Quickshell.execDetached(["konsole", "-e"].concat(app.command));
    else app.execute();
    Quickshell.execDetached(["niri", "msg", "action", "close-overview"]);
    raised = false;
    padWanted = true;
  }

  // The pad types on the top screen. Where it can't be, a keyboard that opens
  // by itself for text takes over.
  Process {
    running: !root.hasOwnScreen || (root.covered && !root.raised)
    command: ["systemd-cat", "-t", "wheekboard", "/usr/bin/wheekboard"]
  }

  IpcHandler {
    target: "deck"
    function toggle(): void { root.raised = !root.raised; }
    function open(): void { root.open(); }
    function close(): void { root.close(); }
    function pad(): void { root.showPad(); }
    function apps(): void { root.showApps(); }
  }
}
