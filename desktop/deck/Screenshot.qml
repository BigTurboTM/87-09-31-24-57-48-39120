pragma ComponentBehavior: Bound
import QtQuick
import Quickshell
import Quickshell.Wayland
import "." as Deck
import ".." as Shell

// The picture that thor-screenshot just saved, for some seconds in the corner. A
// tap keeps only one of its screens. Pushing it away puts it away sooner.
PanelWindow {
  id: root
  // Its file, a small copy, its size, and where each screen is on it.
  readonly property var shot: Deck.State.shot
  readonly property bool both: Object.keys(shot?.parts ?? {}).length > 1
  property string kept: "both"

  visible: shot !== null
  color: "transparent"
  anchors { right: true; bottom: true }
  // Room for the shadow, and for being pushed.
  implicitWidth: panel.width + 40
  implicitHeight: panel.height + 40
  WlrLayershell.layer: WlrLayer.Overlay
  // thor-screenshot looks for this name.
  WlrLayershell.namespace: "pond-screenshot"
  // A game keeps the keyboard and controller.
  WlrLayershell.keyboardFocus: WlrKeyboardFocus.None
  WlrLayershell.exclusionMode: ExclusionMode.Ignore
  BackgroundEffect.blurRegion: Shell.Theme.translucent ? panel.blurRegion : null
  mask: Region { item: panel }

  onShotChanged: {
    kept = "both";
    panel.pushed = 0;
    if (shot) leave.restart();
    else leave.stop();
  }
  Component.onCompleted: if (shot) leave.restart()

  function keep(what) {
    leave.restart();
    if (what === kept) return;
    kept = what;
    Quickshell.execDetached(["thor-screenshot", "keep", what]);
  }

  Timer {
    id: leave
    interval: 8000
    running: false
    onTriggered: {
      if (push.pressed) restart();
      else Deck.State.shot = null;
    }
  }

  Shell.Shadow {
    anchors.fill: panel
    cornerRadius: panel.radius
    shadows: Shell.PanelStyle.frontShadows
  }
  Shell.PanelBackground {
    id: panel
    property real pushed: 0
    x: 28 + pushed
    y: 28
    width: content.width + 20
    height: content.height + 20
    Accessible.role: Accessible.Grouping
    Accessible.name: "Screenshot saved"

    MouseArea {
      id: push
      anchors.fill: parent
      property real start: 0
      onPressed: mouse => start = mapToItem(null, mouse.x, 0).x
      onPositionChanged: mouse => panel.pushed = Math.max(0, mapToItem(null, mouse.x, 0).x - start)
      onCanceled: panel.pushed = 0
      onReleased: {
        if (panel.pushed > 24) Deck.State.shot = null;
        else panel.pushed = 0;
        leave.restart();
      }
    }

    Row {
      id: content
      x: 10
      y: 10
      spacing: 10

      Item {
        id: picture
        readonly property real scaling: height / (root.shot?.size[1] ?? 1)
        height: root.both ? 3 * Shell.Look.rowHeight : 80
        width: Math.round((root.shot?.size[0] ?? 1) * scaling)
        Image {
          anchors.fill: parent
          source: root.shot ? "file://" + root.shot.small : ""
          // Every picture has the same name.
          cache: false
          mipmap: true
        }
        // What isn't kept.
        Repeater {
          model: Object.entries(root.shot?.parts ?? {})
          delegate: Rectangle {
            required property var modelData
            readonly property var part: modelData[1]
            x: part[0] * picture.scaling
            y: part[1] * picture.scaling
            width: part[2] * picture.scaling
            height: part[3] * picture.scaling
            color: Shell.Look.window
            opacity: root.kept === "both" || root.kept === modelData[0] ? 0 : 0.85
            Behavior on opacity { NumberAnimation { duration: Shell.Look.pressTime } }
          }
        }
      }

      Column {
        visible: root.both
        Repeater {
          model: [
            {what: "both", label: "Both screens"},
            {what: "top", label: "Only top"},
            {what: "bottom", label: "Only bottom"}
          ]
          delegate: Rectangle {
            id: choice
            required property var modelData
            readonly property bool chosen: root.kept === modelData.what
            width: 104
            height: Shell.Look.rowHeight
            radius: Shell.Look.rowRadius
            color: chosen ? Shell.Look.main : press.pressed ? Shell.PanelStyle.drawerHover : "transparent"
            Accessible.role: Accessible.RadioButton
            Accessible.name: modelData.label
            Accessible.checked: chosen
            Accessible.onPressAction: root.keep(modelData.what)
            Text {
              x: 12
              anchors.verticalCenter: parent.verticalCenter
              text: choice.modelData.label
              color: choice.chosen ? Shell.PanelStyle.accentText : Shell.Theme.colors.text
              font.family: Shell.Theme.fontFamily
              font.weight: choice.chosen ? Shell.Look.chosenWeight : Shell.Look.textWeight
              font.pixelSize: Shell.Look.secondSize
            }
            MouseArea {
              id: press
              anchors.fill: parent
              onClicked: root.keep(choice.modelData.what)
            }
          }
        }
      }
      Text {
        visible: !root.both
        anchors.verticalCenter: parent.verticalCenter
        text: "Screenshot saved"
        color: Shell.Theme.colors.text
        font.family: Shell.Theme.fontFamily
        font.pixelSize: Shell.Look.secondSize
        rightPadding: 6
      }
    }
  }
}
