pragma ComponentBehavior: Bound
import QtQuick
import Quickshell.Io
import ".." as Shell
import "../settings" as Settings

// Asks before the factory reset. Its button only works after three seconds.
Rectangle {
  id: root
  property int wait: 3
  // Once it is running, there is no way back.
  property bool started: false
  property string error
  signal closed

  color: Qt.alpha(Settings.Style.overlay, 0.4)
  Component.onCompleted: { Settings.State.question = root; cancel.forceActiveFocus(); }
  Component.onDestruction: Settings.State.question = null
  // Keeps the arrow keys and Tab away from what is behind this.
  Keys.onPressed: event => {
    event.accepted = true;
    if (started) return;
    if (event.key === Qt.Key_Escape) leave();
    else if ([Qt.Key_Left, Qt.Key_Right, Qt.Key_Tab, Qt.Key_Backtab].includes(event.key))
      (cancel.activeFocus ? confirm : cancel).forceActiveFocus();
  }

  function leave() { if (!started) closed(); }
  function begin() {
    if (wait > 0 || started) return;
    started = true;
    error = "";
    root.forceActiveFocus();
    reset.running = true;
  }

  Timer {
    interval: 1000
    repeat: true
    running: root.wait > 0
    onTriggered: root.wait--
  }
  Process {
    id: reset
    command: ["systemctl", "start", "thor-factory-reset.service"]
    // If it worked, the Thor restarts now.
    onExited: code => {
      if (code === 0) return;
      root.started = false;
      root.error = "The reset didn't work. Restart and try again.";
      cancel.forceActiveFocus();
    }
  }

  MouseArea { anchors.fill: parent; acceptedButtons: Qt.AllButtons; hoverEnabled: true }

  Rectangle {
    anchors.centerIn: parent
    width: 320
    height: words.height + 40
    radius: Shell.Look.menuRadius
    color: Shell.PanelStyle.menuSurface
    Accessible.role: Accessible.Dialog
    Accessible.name: title.text

    Column {
      id: words
      x: 20; y: 20
      width: parent.width - 40
      spacing: 8
      Text {
        id: title
        text: root.started ? "Resetting" : "Factory reset?"
        color: Shell.Theme.colors.text
        font.family: Shell.Theme.titleFontFamily; font.weight: Shell.Look.titleWeight; font.pixelSize: Shell.Look.titleSize
      }
      Text {
        width: parent.width
        text: root.started ? "The Thor restarts by itself."
            : "This erases all apps, games, files, accounts and settings."
        wrapMode: Text.Wrap; textFormat: Text.PlainText
        color: Shell.Theme.colors.secondText; font.family: Shell.Theme.fontFamily; font.pixelSize: Shell.Look.textSize; lineHeight: 1.15
      }
      Text {
        width: parent.width; visible: !!root.error
        text: root.error; wrapMode: Text.Wrap
        color: Shell.Theme.colors.errorText
        font.family: Shell.Theme.fontFamily; font.pixelSize: Shell.Look.secondSize
      }
      Item { width: 1; height: 2; visible: !root.started }
      Row {
        visible: !root.started
        spacing: Shell.Look.gap
        Shell.ActionButton {
          id: cancel
          objectName: "factoryResetCancel"
          width: (words.width - parent.spacing) / 2
          text: "Cancel"
          onClicked: root.leave()
        }
        Shell.ActionButton {
          id: confirm
          objectName: "factoryResetConfirm"
          width: cancel.width
          danger: true
          interactive: root.wait === 0
          // Takes the focus before it works.
          activeFocusOnTab: true
          text: interactive ? "Erase" : "Erase (" + root.wait + ")"
          onClicked: root.begin()
        }
      }
    }
  }
}
