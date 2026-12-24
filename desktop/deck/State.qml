pragma Singleton
import QtQuick
import Quickshell
import Quickshell.Io

// The deck is the home of the bottom screen: apps and controls. Windows moved
// to that screen cover it, and opening it brings it in front of them.
Singleton {
  id: root
  readonly property string secondary: Quickshell.env("ARMADA_SECONDARY_CONNECTOR") || ""
  readonly property bool hasOwnScreen: Quickshell.screens.some(screen => screen.name === secondary)
  readonly property string outputName: hasOwnScreen ? secondary : Quickshell.screens[0]?.name ?? ""
  property bool raised: false

  function open() { raised = true; }
  function close() { raised = false; }

  function launch(app) {
    if (app.runInTerminal) Quickshell.execDetached(["konsole", "-e"].concat(app.command));
    else app.execute();
    Quickshell.execDetached(["niri", "msg", "action", "close-overview"]);
    close();
  }

  function toggleKeyboard() {
    Quickshell.execDetached(["/usr/libexec/thor/toggle-keyboard"]);
  }

  IpcHandler {
    target: "deck"
    function toggle(): void { root.raised = !root.raised; }
    function open(): void { root.open(); }
    function close(): void { root.close(); }
  }
}
