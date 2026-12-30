pragma Singleton
import QtQuick
import Quickshell
import Thor.Files
import "." as Deck
import ".." as Shell
import "../settings" as Settings

// Which file a program wants, and on which screen Files asks for it. Programs ask the
// desktop portal, which asks this.
Singleton {
  id: root
  // What is wanted, see FilePortal, or null.
  property var request: null
  readonly property bool opened: request !== null
  // The screen that was in use. Without it, the main one.
  property string wantedName: ""
  // It fades out after the answer.
  readonly property bool leaving: fading.running
  Timer {
    id: fading
    interval: Shell.Look.fadeTime
    onTriggered: Qt.callLater(root.ask)
  }
  readonly property string outputName: !opened && !leaving ? ""
      : Deck.State.takesPalette(wantedName) ? wantedName : Deck.State.targetName
  // Where each program was last, for those that don't say where to start.
  property var last: ({})

  // The controller: Back, the shoulder buttons, and the right stick.
  signal back
  signal stepped(int by)
  signal turned(real dy)

  function answer(paths, folder, filter, choices) {
    if (!opened) return;
    if (request.app && folder) last = Object.assign({}, last, {[request.app + request.kind]: folder});
    const id = request.id;
    leave();
    portal.answer(id, paths, filter, choices);
  }
  function cancel() {
    if (!opened) return;
    const id = request.id;
    leave();
    portal.cancel(id);
  }

  function leave() {
    if (!opened) return;
    // First, or the window would go at once.
    fading.restart();
    request = null;
  }

  FilePortal {
    id: portal
    // Also when the program closes its question itself.
    onRequestChanged: {
      root.leave();
      Qt.callLater(root.ask);
    }
    Component.onCompleted: if (!listen()) console.warn("Files: the desktop portal can't ask this shell for files")
  }
  function ask() {
    // The window of the last question goes first.
    if (opened || leaving || portal.request.id === undefined) return;
    wantedName = Shell.NiriMsg.focusedOutputName;
    Settings.State.close();
    Deck.State.close();
    request = portal.request;
    // Only the screen with the focus gets the keys.
    if (outputName !== Shell.NiriMsg.focusedOutputName) Deck.State.niri(["focus-monitor", outputName]);
  }
}
