pragma Singleton
import QtQuick
import Quickshell
import Quickshell.Io
import "." as Deck
import "../settings" as Settings

// Without the bottom screen, Wheekboard is the keyboard. By itself it shows whenever
// a window has a text field in use, and a terminal or a search page always does. So it
// only shows once a finger taps the window, and goes away with the text field, with
// another window, or with the button of KeyboardEdge. Docked monitors have a real one.
Singleton {
  id: root
  readonly property bool running: !Deck.State.hasOwnScreen && !Deck.State.docked
  // From niri: whether the focused window uses a text field.
  property bool textField: false
  // Whether a finger asked for the keyboard.
  property bool wanted: false
  readonly property bool shown: running && wanted && (textField || settling.running)
  // What it takes of the screen, from KeyboardEdge.
  property real height: 0

  function tapped(output) {
    // It may have been in use before.
    if (textField || Deck.State.androidField) Deck.State.typeNow();
    if (!running || output !== Deck.State.targetName || closing.running) return;
    wanted = true;
    grace.restart();
  }
  function putAway() {
    grace.stop();
    settling.stop();
    wanted = false;
  }
  onRunningChanged: putAway()
  // Some apps take a moment to use the field that was tapped.
  Timer {
    id: grace
    interval: 1000
    onTriggered: if (!root.textField) root.putAway()
  }
  // Going from one field to the next leaves the first one before.
  onTextFieldChanged: {
    if (textField) Deck.State.textFieldUsed();
    if (textField) settling.stop();
    else if (wanted) settling.restart();
  }
  Timer {
    id: settling
    interval: 300
    onTriggered: if (!grace.running) root.putAway()
  }

  // The tap that closes one of our own panels isn't for the window below it.
  readonly property bool panelOpen: Deck.State.paletteShown || Settings.State.opened || Deck.FilePicker.opened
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

  // Wheekboard draws an empty keyboard if its "visibility" setting is what brings it
  // up, so that only keeps it from flashing when it starts. After that it is told.
  readonly property string tell: "busctl --user call sm.puri.OSK0 /sm/puri/OSK0 sm.puri.OSK0 SetVisible b "
  readonly property string setting: "gsettings set com.gitlab.CalcProgrammer1.Wheekboard visibility "
  onShownChanged: write()
  function write() {
    if (!running || writer.running) return;
    writer.told = shown;
    writer.command = ["sh", "-c", tell + shown];
    writer.running = true;
  }
  Process {
    id: writer
    property bool told: false
    // One after the other, so that the last one counts.
    onExited: if (told !== root.shown) Qt.callLater(root.write)
  }
  // niri tells one on-screen keyboard about text fields, and doesn't say so to a second
  // one. So ours has to wait until Wheekboard is gone.
  readonly property bool inTheWay: program.running || leaving.running
  Timer {
    id: leaving
    interval: 500
  }
  Process {
    id: program
    running: root.running
    onExited: leaving.restart()
    command: ["sh", "-c", root.setting + "Hide; exec systemd-cat -t wheekboard /usr/bin/wheekboard"]
    onStarted: {
      writer.told = false;
      writer.command = ["sh", "-c", "gdbus wait --session --timeout 20 sm.puri.OSK0; " + root.tell + "false; " + root.setting + "Auto"];
      writer.running = true;
    }
  }
}
