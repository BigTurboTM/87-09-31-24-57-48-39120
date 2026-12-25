pragma ComponentBehavior: Bound
import QtQuick
import Thor.Input

// Draws the keyboard and trackpad. The keys are glass on wet ground, which can
// reflect a picture, such as what the top screen shows.
Item {
  id: root
  property alias output: area.output
  property alias topScale: area.topScale
  property alias words: area.words
  property alias corrects: area.corrects
  property alias readsText: area.readsText
  property alias lettersHidden: area.lettersHidden
  property alias hasActions: area.hasActions
  readonly property alias letters: area.letters
  readonly property alias trackpad: area.trackpad
  property string fontFamily: "Inter"
  // This key stays lit.
  property string litKey: ""
  readonly property color ink: "white"
  readonly property color inkContrast: "#1D1D1F"

  // What the ground reflects, or null.
  property Item picture: null
  // The picture was used, and a newer one is welcome.
  signal looked()
  signal action(name: string)
  function forgetText() { area.forgetText(); }

  ScreenLight {
    id: light
    source: root.picture
    units: Qt.size(area.width / area.unit, area.height / area.unit)
    // Fast typing comes first.
    paused: area.typing
    onLooked: root.looked()
  }

  ImageTexture { id: streaksTexture; image: light.streaks }
  ImageTexture { id: glowTexture; image: light.glow }
  ImageTexture { id: shapeTexture; image: area.shape }
  ShaderEffect {
    anchors.fill: parent
    readonly property size size: Qt.size(Math.max(1, width), Math.max(1, height))
    readonly property real unit: Math.max(0.01, area.unit)
    readonly property real glassKeys: 1
    readonly property real shade: 1
    readonly property vector4d pane: Qt.vector4d(area.trackpad.x, area.trackpad.y, area.trackpad.width, area.trackpad.height)
    readonly property real paneRadius: 3.2 * unit
    readonly property var streaks: streaksTexture
    readonly property var glow: glowTexture
    readonly property var shape: shapeTexture
    blending: false
    fragmentShader: "qrc:/thor/input/glass.frag.qsb"
  }

  PadArea {
    id: area
    anchors.fill: parent
    pixelScale: Screen.devicePixelRatio
    suggestionFont: Qt.font({family: root.fontFamily, weight: Font.Medium})
    onAction: name => root.action(name)

    Rectangle {
      x: area.trackpad.x
      y: area.trackpad.y
      width: area.trackpad.width
      height: area.trackpad.height
      radius: 3.2 * area.unit
      color: "transparent"
      border.width: Math.max(1, 0.22 * area.unit)
      border.color: Qt.rgba(1, 1, 1, 0.14)
    }

    Repeater {
      model: area.keys
      Rectangle {
        id: slot
        required property var modelData
        required property int index
        readonly property bool lit: area.isActive(index, area.revision)
            || root.litKey && modelData.label === root.litKey
        x: modelData.x
        y: modelData.y
        width: modelData.width
        height: modelData.height
        radius: 2.1 * area.unit
        color: lit ? Qt.rgba(1, 1, 1, 0.86) : "transparent"
        Accessible.role: Accessible.Button
        Accessible.name: modelData.label || "Space"

        Text {
          anchors.fill: parent
          anchors.margins: parent.width * 0.04
          text: area.shift ? slot.modelData.shifted : slot.modelData.label
          textFormat: Text.PlainText
          color: slot.lit ? root.inkContrast : root.ink
          horizontalAlignment: Text.AlignHCenter
          verticalAlignment: Text.AlignVCenter
          font.family: root.fontFamily
          font.weight: Font.Medium
          font.pixelSize: Math.max(1, Math.round((slot.modelData.named ? 3 : 5.2) * area.unit))
          fontSizeMode: Text.HorizontalFit
          minimumPixelSize: 8
        }
      }
    }

    Repeater {
      model: area.suggestions
      Rectangle {
        id: suggestion
        required property var modelData
        x: modelData.x
        y: modelData.y
        width: modelData.width
        height: modelData.height
        radius: height / 2
        color: modelData.active ? root.ink : Qt.rgba(0, 0, 0, 0.7)
        border.width: Math.max(1, 0.25 * area.unit)
        border.color: Qt.rgba(1, 1, 1, 0.25)
        Accessible.role: Accessible.Button
        Accessible.name: modelData.label

        Text {
          anchors.fill: parent
          anchors.leftMargin: 2 * area.unit
          anchors.rightMargin: 2 * area.unit
          text: suggestion.modelData.label
          textFormat: Text.PlainText
          color: suggestion.modelData.active ? root.inkContrast : root.ink
          horizontalAlignment: Text.AlignHCenter
          verticalAlignment: Text.AlignVCenter
          font.family: root.fontFamily
          font.weight: Font.Medium
          font.pixelSize: Math.max(1, Math.round(4.4 * area.unit))
          fontSizeMode: Text.HorizontalFit
          minimumPixelSize: 8
        }
      }
    }

    Text {
      visible: area.refused
      x: area.trackpad.x
      y: area.trackpad.y + area.trackpad.height - height
      width: area.trackpad.width
      height: Math.min(11 * area.unit, area.trackpad.height)
      text: "Not corrected. There is other text now."
      color: Qt.rgba(1, 1, 1, 0.8)
      horizontalAlignment: Text.AlignHCenter
      verticalAlignment: Text.AlignVCenter
      font.family: root.fontFamily
      font.pixelSize: Math.max(1, Math.round(4 * area.unit))
      fontSizeMode: Text.HorizontalFit
      minimumPixelSize: 8
    }
  }
}
