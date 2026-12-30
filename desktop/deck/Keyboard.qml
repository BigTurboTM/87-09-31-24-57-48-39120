pragma Singleton
import QtQuick
import QtCore
import Quickshell
import Quickshell.Io
import "." as Deck
import "../settings" as Settings

// Without the bottom screen, a small keyboard floats on the top one: see TopKeyboard. A
// terminal or a search page always has a text field in use, so that isn't enough to show
// it. It shows once a finger taps the window, and goes away with the text field, with
// another window, or with its own button. Docked monitors have a real one.
Singleton {
  id: root
  readonly property bool running: !Deck.State.hasOwnScreen && !Deck.State.docked
  // From niri: whether the focused window uses a text field.
  property bool textField: false
  // Whether a finger asked for the keyboard.
  property bool wanted: false
  readonly property bool shown: running && wanted && (textField || settling.running)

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
      || Deck.Ask.shown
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

  // How much of its side it takes, on the usual 853 x 480.
  readonly property real width: 392

  // Where it was left: at which side, and how far above the lower edge.
  property bool left: false
  property real up: 0
  function moved(toLeft, toUp) {
    left = toLeft;
    up = toUp;
    file.setText(JSON.stringify({left, up}) + "\n");
  }
  FileView {
    id: file
    path: StandardPaths.writableLocation(StandardPaths.ConfigLocation) + "/pond-interface/top-keyboard.json"
    printErrors: false
    onLoaded: {
      try {
        const saved = JSON.parse(text());
        root.left = saved.left === true;
        root.up = Math.max(0, Number(saved.up) || 0);
      } catch (e) { console.warn("Keyboard:", e); }
    }
  }
}
