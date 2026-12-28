pragma Singleton
import QtQuick
import Quickshell
import Quickshell.Io
import "." as Deck
import "../settings" as Settings

// Without the bottom screen, Wheekboard is the keyboard. By itself it shows whenever
// a window has a text field in use, and a terminal or a search page always does. So it
// stays hidden until a finger taps the window, and goes away with the text field, with
// another window, or with the button of KeyboardEdge.
Singleton {
  id: root
  readonly property bool running: !Deck.State.hasOwnScreen
  // Whether Wheekboard may show itself. It still only does for a text field.
  property bool wanted: false
  // What it takes of the screen, from KeyboardEdge.
  property real height: 0
  readonly property bool shown: height > 0

  function tapped(output) {
    if (!running || output !== Deck.State.targetName || closing.running) return;
    wanted = true;
    grace.restart();
  }
  function putAway() {
    grace.stop();
    wanted = false;
  }
  onRunningChanged: putAway()
  // The field was left. Right after a tap, another one may be next.
  onShownChanged: if (!shown && !grace.running) putAway()
  // Some apps take a moment to use the field that was tapped.
  Timer {
    id: grace
    interval: 1000
    onTriggered: if (!root.shown) root.putAway()
  }

  // The tap that closes one of our own panels isn't for the window below it.
  readonly property bool panelOpen: Deck.State.paletteShown || Settings.State.opened
  onPanelOpenChanged: {
    putAway();
    if (!panelOpen) closing.restart();
  }
  Timer {
    id: closing
    interval: 300
  }
  Connections {
    target: Deck.State
    function onTargetWindowChanged() { root.putAway(); }
  }

  readonly property string setting: "gsettings set com.gitlab.CalcProgrammer1.Wheekboard visibility "
  onWantedChanged: if (running) write()
  function write() {
    if (writer.running) return;
    writer.allowed = wanted;
    writer.command = ["sh", "-c", setting + (wanted ? "Auto" : "Hide")];
    writer.running = true;
  }
  Process {
    id: writer
    property bool allowed: false
    // One after the other, so that the last one counts.
    onExited: if (allowed !== root.wanted) Qt.callLater(root.write)
  }
  Process {
    running: root.running
    command: ["sh", "-c", root.setting + "Hide; exec systemd-cat -t wheekboard /usr/bin/wheekboard"]
  }
}
