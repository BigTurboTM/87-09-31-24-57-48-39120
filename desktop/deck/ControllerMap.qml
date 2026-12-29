pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Shapes
import ".." as Shell
import "../settings" as Settings

// The lower half of the Thor, with what each button does on the desktop. State and
// Gamepad decide that, and thor-screenshot's buttons are in build/customize.sh.
// The buttons have the letters and signs that are printed on them.
Item {
  id: root
  readonly property color ink: Shell.Theme.colors.text
  readonly property color quiet: Qt.alpha(ink, 0.6)
  readonly property color line: Qt.alpha(ink, 0.3)
  readonly property color part: Shell.PanelStyle.controlHover

  // On a lower screen the window is lower too.
  readonly property real fit: Math.min(1, height / 318)
  Accessible.role: Accessible.Graphic
  Accessible.name: "Controller"

  readonly property string select: "M3 3H9V9H3Z"
  readonly property string start: "M4 2.7 9.4 6 4 9.3Z"
  readonly property string home: "M2.2 6 6 2.4 9.8 6M3.4 5.2V9.6H8.6V5.2"
  readonly property string back: "M4.6 1.8 2.6 3.9 4.6 6M2.6 3.9H6.6A2.8 2.8 0 0 1 6.6 9.5H3.6"

  Item {
    width: 384; height: 318
    scale: root.fit; transformOrigin: Item.Top
    anchors.horizontalCenter: parent.horizontalCenter

    Shoulder { x: 12; y: 0; name: "L2"; label: "Right click" }
    Shoulder { x: 12; y: 22; name: "L1"; label: "Previous window" }
    Shoulder { x: 308; y: 0; name: "R2"; label: "Left click"; mirrored: true }
    Shoulder { x: 308; y: 22; name: "R1"; label: "Next window"; mirrored: true }

    Rectangle {
      id: body
      y: 46; width: 384; height: 228; radius: 20
      color: Shell.PanelStyle.controlFill

      Rectangle { x: 96; y: 14; width: 192; height: 176; radius: 6; color: Qt.rgba(0, 0, 0, 0.32) }

      Pointer { y: 30; from: 88; label: "Overview" }
      Pointer { y: 72; from: 69; label: "Mouse" }
      Pointer { y: 134; from: 70; label: "Arrow keys" }
      Pointer { y: 176; from: 88; label: "Overview or apps" }
      Pointer { y: 30; from: 296; mirrored: true; label: "Hold to close app" }
      Pointer { y: 134; from: 315; mirrored: true; label: "Scroll" }
      Pointer { y: 176; from: 296; mirrored: true; label: "Go back" }

      Repeater {
        model: [["X", "Apps"], ["Y", "Tab"], ["A", "Escape"], ["B", "Enter"]]
        delegate: Item {
          id: row
          required property var modelData
          required property int index
          y: 54 + index * 17
          Words { x: 262 - width; y: -height / 2; text: row.modelData[1] }
          Words { x: 274 - width / 2; y: -height / 2; text: row.modelData[0]; font.weight: Font.DemiBold; color: root.quiet }
        }
      }

      Round { x: 80; y: 30; sign: root.select }
      Round { x: 80; y: 176; sign: root.home }
      Round { x: 304; y: 30; sign: root.start }
      Round { x: 304; y: 176; sign: root.back }
      Stick { x: 44; y: 72 }
      Stick { x: 340; y: 134 }
      Cross { x: 44; y: 134 }
      Round { x: 340; y: 51; size: 22; letter: "X" }
      Round { x: 321; y: 70; size: 22; letter: "Y" }
      Round { x: 359; y: 70; size: 22; letter: "A" }
      Round { x: 340; y: 89; size: 22; letter: "B" }

      // The speakers.
      Rectangle { x: 24; y: 192; width: 28; height: 3; radius: 1.5; color: Qt.rgba(0, 0, 0, 0.3) }
      Rectangle { x: 332; y: 192; width: 28; height: 3; radius: 1.5; color: Qt.rgba(0, 0, 0, 0.3) }

      Rectangle {
        x: 192 - width / 2; y: 201; width: 36; height: 16; radius: 5
        color: root.part
        Words { anchors.centerIn: parent; text: "AYN"; font.pixelSize: 9; font.weight: Font.DemiBold }
      }
      Words { x: 218; y: 209 - height / 2; text: "Action center" }
    }

    Row {
      anchors.horizontalCenter: parent.horizontalCenter
      y: 288; height: 22; spacing: 7
      Item { width: 22; height: 22; Round { x: 11; y: 11; size: 22; sign: root.back } }
      Words { anchors.verticalCenter: parent.verticalCenter; text: "+"; color: root.quiet }
      Rectangle {
        width: 34; height: 22; radius: 7; color: root.part
        Words { anchors.centerIn: parent; text: "R1"; font.weight: Font.DemiBold }
      }
      Words { anchors.verticalCenter: parent.verticalCenter; leftPadding: 3; text: "Screenshot" }
    }
  }

  component Words: Text {
    textFormat: Text.PlainText
    color: root.ink
    font.family: Shell.Theme.fontFamily; font.pixelSize: 12
  }
  // One of the buttons at the back, and beside it what it does.
  component Shoulder: Rectangle {
    id: shoulder
    property string name
    property string label
    property bool mirrored: false
    width: 64; height: 19; radius: 6
    color: root.part
    Words { anchors.centerIn: parent; text: shoulder.name; font.weight: Font.DemiBold }
    Words { x: shoulder.mirrored ? -width - 10 : shoulder.width + 10; anchors.verticalCenter: parent.verticalCenter; text: shoulder.label }
  }
  // A line from a control into the screen, where it says what it does.
  component Pointer: Item {
    id: pointer
    property real from
    property string label
    property bool mirrored: false
    readonly property real to: mirrored ? 284 : 100
    Rectangle {
      x: Math.min(pointer.from, pointer.to); y: -0.5
      width: Math.abs(pointer.to - pointer.from); height: 1
      color: root.line; antialiasing: true
    }
    Words { x: pointer.mirrored ? pointer.to - width - 5 : pointer.to + 5; y: -height / 2; text: pointer.label }
  }
  // These are placed by their middle.
  component Round: Item {
    id: round
    property real size: 16
    property string letter
    property string sign
    Rectangle {
      x: -width / 2; y: -width / 2; width: round.size; height: width; radius: width / 2
      color: root.part
    }
    Words {
      visible: round.letter
      x: -width / 2; y: -height / 2
      text: round.letter; font.weight: Font.DemiBold
    }
    Shape {
      visible: round.sign
      x: -6; y: -6; width: 12; height: 12
      preferredRendererType: Shape.CurveRenderer
      ShapePath {
        strokeColor: root.ink; strokeWidth: 1.1; fillColor: "transparent"
        capStyle: ShapePath.RoundCap; joinStyle: ShapePath.RoundJoin
        PathSvg { path: round.sign }
      }
    }
  }
  component Stick: Item {
    Rectangle { x: -25; y: -25; width: 50; height: 50; radius: 25; color: "transparent"; border.width: 1; border.color: root.line }
    Rectangle { x: -17; y: -17; width: 34; height: 34; radius: 17; color: root.part }
  }
  component Cross: Item {
    Shape {
      x: -24; y: -24; width: 48; height: 48
      preferredRendererType: Shape.CurveRenderer
      ShapePath {
        strokeWidth: -1; fillColor: root.part
        PathSvg { path: "M20 0H28A4 4 0 0 1 32 4V16H44A4 4 0 0 1 48 20V28A4 4 0 0 1 44 32H32V44A4 4 0 0 1 28 48H20A4 4 0 0 1 16 44V32H4A4 4 0 0 1 0 28V20A4 4 0 0 1 4 16H16V4A4 4 0 0 1 20 0Z" }
      }
    }
  }
}
