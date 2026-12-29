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
  property alias digits: area.digits
  property alias hasActions: area.hasActions
  property alias panes: area.panes
  property alias paneRadius: area.paneRadius
  readonly property alias letters: area.letters
  readonly property alias trackpad: area.trackpad
  property string fontFamily: "Inter"
  // This key stays lit.
  property string litKey: ""
  readonly property color ink: "white"
  readonly property color softInk: Qt.rgba(1, 1, 1, 0.7)
  readonly property color inkContrast: "#1D1D1F"

  // What the ground reflects, or null for a plain grey. It is only shown there.
  property Item picture: null
  // Keys were pressed just now.
  readonly property alias typing: area.typing
  signal action(name: string)
  signal textFieldEntered
  function forgetText() { area.forgetText(); }

  // The light on the ground is worked out on the graphics chip, from the picture to the
  // glass in one go, and only again when the picture changes. See Reflection.
  Rectangle { id: grey; width: 16; height: 9; color: "#3A3D44" }
  ShaderEffectSource {
    id: above
    visible: false
    sourceItem: root.picture ?? grey
    hideSource: true
    // Half of the top screen's own, so that halving it again and again takes every pixel in.
    textureSize: Qt.size(960, 540)
    mipmap: true
  }
  component Light: ShaderEffect {
    id: step
    width: 96
    height: Math.max(8, Math.min(240, Math.round(96 * area.height / Math.max(1, area.width))))
    visible: false
    blending: false
    layer.enabled: true
    layer.smooth: true
    layer.textureSize: Qt.size(step.width, step.height)
  }
  component Gather: Light {
    readonly property var picture: above
    property real reach
    property real nearBlur
    property real farBlur
    fragmentShader: "qrc:/thor/input/gather.frag.qsb"
  }
  component Fall: Light {
    property var rows
    readonly property var bend: bendTexture
    readonly property real share: area.topShare
    property vector2d blur
    property vector3d strength
    property real saturation
    property real wet: 0
    fragmentShader: "qrc:/thor/input/fall.frag.qsb"
  }
  Gather { id: streakRows; reach: 0.94; nearBlur: 0.065; farBlur: 0.16 }
  Fall {
    id: streakLight
    rows: streakRows
    // Softer than a pixel of these 96 first, and one and a half at the end.
    blur: Qt.vector2d(0.4 / 96 / 96, 2.4 / 96 / 96)
    strength: Qt.vector3d(1.5, 0.42, 0.7)
    saturation: 1.4
    wet: 1
  }
  Gather { id: glowRows; height: 48; reach: 0.75; nearBlur: 0.2; farBlur: 0.2 }
  Fall {
    id: glowLight
    width: 32
    height: 48
    rows: glowRows
    blur: Qt.vector2d(0.0072, 0.0072)
    strength: Qt.vector3d(2.6, 0.3, 0.5)
    saturation: 1.6
  }

  ImageTexture { id: bendTexture; image: area.bend }
  ImageTexture { id: shapeTexture; image: area.shape }
  ShaderEffect {
    anchors.fill: parent
    readonly property size size: Qt.size(Math.max(1, width), Math.max(1, height))
    readonly property real unit: Math.max(0.01, area.unit)
    readonly property real glassKeys: 1
    readonly property real shade: 1
    readonly property vector4d pane: Qt.vector4d(area.trackpad.x, area.trackpad.y, area.trackpad.width, area.trackpad.height)
    readonly property real paneRadius: 3.2 * unit
    readonly property var streaks: streakLight
    readonly property var glow: glowLight
    readonly property var shape: shapeTexture
    blending: false
    fragmentShader: "qrc:/thor/input/glass.frag.qsb"
  }

  PadArea {
    id: area
    anchors.fill: parent
    pixelScale: Screen.devicePixelRatio
    onAction: name => root.action(name)
    onTextFieldEntered: root.textFieldEntered()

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
          font.pixelSize: Math.max(1, Math.round((slot.modelData.named ? 3 : (area.digits ? 5.6 : 5.2) * (1 - 0.4 * slot.swipe)) * area.unit))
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
