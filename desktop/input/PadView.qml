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
  readonly property color softInk: Qt.rgba(1, 1, 1, 0.7)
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

        // The symbol is small above the letter. A swipe pulls it down in the letter's
        // place, as on an iPad.
        readonly property string label: area.shift ? modelData.shifted : modelData.label
        readonly property string symbol: area.shift ? modelData.shiftedSymbol : modelData.symbol
        readonly property bool hasSymbol: symbol !== "" && symbol !== label
        readonly property real swipe: hasSymbol ? area.swipeOn(index, area.revision) : 0

        Text {
          x: parent.width * 0.04
          y: slot.hasSymbol ? (0.1 + 0.3 * slot.swipe) * height : 0
          width: parent.width * 0.92
          height: parent.height
          opacity: 1 - slot.swipe
          text: slot.label
          textFormat: Text.PlainText
          color: slot.lit ? root.inkContrast : root.ink
          horizontalAlignment: Text.AlignHCenter
          verticalAlignment: Text.AlignVCenter
          font.family: root.fontFamily
          font.weight: Font.Medium
          font.pixelSize: Math.max(1, Math.round((slot.modelData.named ? 3 : 5.2 * (1 - 0.4 * slot.swipe)) * area.unit))
          fontSizeMode: Text.HorizontalFit
          minimumPixelSize: 8
        }
        Text {
          visible: slot.hasSymbol
          y: -0.27 * height * (1 - slot.swipe)
          width: parent.width
          height: parent.height
          text: slot.symbol
          textFormat: Text.PlainText
          color: slot.lit ? root.inkContrast : root.softInk
          horizontalAlignment: Text.AlignHCenter
          verticalAlignment: Text.AlignVCenter
          font.family: root.fontFamily
          font.weight: Font.Medium
          font.pixelSize: Math.max(1, Math.round((3 + 2.2 * slot.swipe) * area.unit))
        }
      }
    }

    Repeater {
      model: area.suggestions
      // Only text, so that it stays in the background until it's wanted.
      Text {
        id: suggestion
        required property var modelData
        required property int index
        x: modelData.x
        y: modelData.y
        width: modelData.width
        height: modelData.height
        leftPadding: 2 * area.unit
        rightPadding: 2 * area.unit
        text: modelData.label
        textFormat: Text.PlainText
        color: modelData.active ? root.ink : root.softInk
        horizontalAlignment: Text.AlignHCenter
        verticalAlignment: Text.AlignVCenter
        font.family: root.fontFamily
        font.weight: Font.Medium
        font.pixelSize: Math.max(1, Math.round(4 * area.unit))
        fontSizeMode: Text.HorizontalFit
        minimumPixelSize: 8
        Accessible.role: Accessible.Button
        Accessible.name: modelData.label

        Rectangle {
          visible: suggestion.index > 0
          x: -width / 2
          y: parent.height / 4
          width: Math.max(1, 0.2 * area.unit)
          height: parent.height / 2
          color: Qt.rgba(1, 1, 1, 0.2)
        }
      }
    }

    Text {
      visible: area.refused
      x: area.bar.x
      y: area.bar.y
      width: area.bar.width
      height: area.bar.height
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
