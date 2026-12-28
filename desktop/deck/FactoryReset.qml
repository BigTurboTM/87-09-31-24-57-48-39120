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

  color: Qt.alpha(Settings.Style.overlay, 0.6)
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
    width: 344
    height: words.height + 40
    radius: 16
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
        font.family: Shell.Theme.titleFontFamily; font.weight: Settings.Style.titleWeight; font.pixelSize: 17
      }
      Text {
        width: parent.width
        text: root.started ? "This takes a moment. The Thor restarts by itself."
            : "This erases all apps, games, files, accounts and settings here, and restarts.\n\n"
            + "The Thor's own Android and other drives aren't touched."
        wrapMode: Text.Wrap; textFormat: Text.PlainText
        color: Shell.Theme.colors.text; opacity: 0.7
        font.family: Shell.Theme.fontFamily; font.pixelSize: 14; lineHeight: 1.15
      }
      Text {
        width: parent.width; visible: !!root.error
        text: root.error; wrapMode: Text.Wrap
        color: Shell.Theme.colors.errorText
        font.family: Shell.Theme.fontFamily; font.pixelSize: 13
      }
      Item { width: 1; height: 4; visible: !root.started }
      Row {
        visible: !root.started
        spacing: 8
        Choice {
          id: cancel
          objectName: "factoryResetCancel"
          label: "Cancel"
          onChosen: root.leave()
        }
        Choice {
          id: confirm
          objectName: "factoryResetConfirm"
          ready: root.wait === 0
          primary: ready
          label: ready ? "Erase everything" : "Erase everything (" + root.wait + ")"
          onChosen: root.begin()
        }
      }
    }
  }

  component Choice: Rectangle {
    id: choice
    property string label
    property bool ready: true
    property bool primary: false
    signal chosen
    width: (words.width - 8) / 2; height: Settings.Style.rowHeight
    radius: Settings.Style.rowRadius
    color: primary ? Shell.Theme.colors.errorText
        : ready && hover.hovered ? Shell.PanelStyle.drawerHover : Shell.PanelStyle.drawerFill
    activeFocusOnTab: true
    function choose() { if (ready) chosen(); }
    Accessible.role: Accessible.Button
    Accessible.name: label
    Accessible.onPressAction: choose()
    Keys.onReturnPressed: event => { if (!event.isAutoRepeat) choose(); }
    Keys.onEnterPressed: event => { if (!event.isAutoRepeat) choose(); }
    Keys.onSpacePressed: event => { if (!event.isAutoRepeat) choose(); }
    Text {
      anchors.centerIn: parent
      text: choice.label
      color: choice.primary ? Shell.Theme.colors.accentText : Shell.Theme.colors.text
      opacity: choice.ready ? 1 : 0.5
      font.family: Shell.Theme.fontFamily; font.weight: Font.Medium; font.pixelSize: 14
    }
    HoverHandler { id: hover; cursorShape: choice.ready ? Qt.PointingHandCursor : Qt.ArrowCursor }
    TapHandler { onTapped: choice.choose() }
  }
}
