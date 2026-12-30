pragma ComponentBehavior: Bound
import QtQuick
import Quickshell
import Quickshell.Wayland
import "../notifications" as Notifications
import ".." as Shell

// A new notification in the Glass theme. A black bar comes down from the top edge,
// its text opens from the middle, and later fades. Then the bar closes into the
// middle. The notification stays in the sidebar's card.
PanelWindow {
  id: root
  readonly property var wanted: Notifications.State.transientVisible ? Notifications.State.currentTransient : null
  property var shown: null
  // 0 is above the edge, closed or invisible.
  property real down: 0
  property real wide: 1
  property real opened: 0
  property real ink: 1

  visible: shown !== null
  color: "transparent"
  anchors.top: true
  implicitWidth: 320
  implicitHeight: 42
  WlrLayershell.layer: WlrLayer.Overlay
  WlrLayershell.namespace: "pond-island"
  WlrLayershell.keyboardFocus: WlrKeyboardFocus.None
  WlrLayershell.exclusionMode: ExclusionMode.Ignore
  // A finger can also touch a little below the bar.
  mask: Region { item: root.wanted ? touch : null }

  onWantedChanged: {
    if (wanted && shown && wanted.id === shown.id && !leave.running) {
      shown = wanted;
    } else if (wanted) {
      leave.stop();
      enter.restart();
    } else if (shown) {
      enter.stop();
      leave.restart();
    }
  }
  Component.onCompleted: if (wanted) enter.restart()

  SequentialAnimation {
    id: enter
    // Of the notification before.
    NumberAnimation { target: root; property: "ink"; to: 0; duration: root.shown && root.opened ? 200 : 0 }
    ScriptAction {
      script: {
        root.shown = root.wanted;
        root.opened = 0;
        root.ink = 1;
      }
    }
    ParallelAnimation {
      NumberAnimation { target: root; property: "down"; to: 1; duration: Shell.Look.moveTime * (1 - root.down); easing.type: Shell.Look.ease }
      NumberAnimation { target: root; property: "wide"; to: 1; duration: Shell.Look.moveTime * (1 - root.wide); easing.type: Shell.Look.ease }
    }
    PauseAnimation { duration: 60 }
    NumberAnimation { target: root; property: "opened"; to: 1; duration: Shell.Look.moveTime; easing.type: Shell.Look.ease }
  }
  SequentialAnimation {
    id: leave
    NumberAnimation { target: root; property: "ink"; to: 0; duration: Shell.Look.moveTime; easing.type: Shell.Look.ease }
    NumberAnimation { target: root; property: "wide"; to: 0; duration: Shell.Look.moveTime; easing.type: Shell.Look.ease }
    ScriptAction {
      script: {
        root.shown = null;
        root.down = 0;
        root.wide = 1;
        root.opened = 0;
      }
    }
  }

  Rectangle {
    id: bar
    readonly property int full: root.implicitWidth
    width: full * root.wide
    height: 30
    x: (full - width) / 2
    y: height * (root.down - 1)
    color: "black"
    bottomLeftRadius: Math.min(12, width / 2)
    bottomRightRadius: bottomLeftRadius
    Accessible.role: Accessible.Notification
    Accessible.name: `${name.text} ${message.text}`

    Item {
      id: door
      readonly property int room: bar.full - 32
      readonly property real textWidth: name.width + (message.visible ? 8 + message.width : 0)
      anchors.centerIn: parent
      width: textWidth * root.opened
      height: parent.height
      clip: true
      opacity: root.ink

      Item {
        anchors.centerIn: parent
        width: door.textWidth
        height: parent.height
        Text {
          id: name
          width: Math.min(implicitWidth, message.visible ? Math.max(door.room * 0.55, door.room - 8 - message.implicitWidth) : door.room)
          anchors.verticalCenter: parent.verticalCenter
          text: Notifications.State.title(root.shown).replace(/\s+/g, " ")
          textFormat: Text.PlainText
          elide: Text.ElideRight
          color: "white"
          font.family: Shell.Theme.fontFamily
          font.weight: Shell.Look.chosenWeight
          font.pixelSize: Shell.Look.secondSize
        }
        Text {
          id: message
          visible: text !== ""
          x: name.width + 8
          width: Math.min(implicitWidth, door.room - 8 - name.width)
          anchors.verticalCenter: parent.verticalCenter
          text: String(root.shown?.body ?? "").replace(/\s+/g, " ")
          textFormat: Text.PlainText
          elide: Text.ElideRight
          color: Shell.Look.secondOnGrey
          font.family: Shell.Theme.fontFamily
          font.pixelSize: Shell.Look.secondSize
        }
      }
    }
  }

  MouseArea {
    id: touch
    width: parent.width
    height: parent.height
    property real startY: 0
    onPressed: mouse => startY = mouse.y
    onReleased: mouse => {
      // Pushed back up.
      if (startY - mouse.y > 10) Notifications.State.transientId = "";
      else Notifications.State.activate(root.shown);
    }
  }
}
