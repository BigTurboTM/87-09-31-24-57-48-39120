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
  property alias hasStrip: area.hasStrip
  readonly property alias strip: area.strip
  readonly property alias suggesting: area.suggesting
  property alias panes: area.panes
  property alias paneRadius: area.paneRadius
  readonly property alias letters: area.letters
  readonly property alias trackpad: area.trackpad
  property string fontFamily: "Inter"
  // This key stays lit.
  property string litKey: ""
  readonly property color softInk: Qt.rgba(1, 1, 1, 0.7)

  // What the ground reflects, or null for a plain grey. It is only shown there.
  property Item picture: null
  // Keys were pressed just now.
  readonly property alias typing: area.typing
  signal action(name: string)
  signal textFieldEntered
  signal stripTapped(x: real)
  signal stripSlid(way: real)
  signal stripLeft(speed: real)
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
    onStripTapped: x => root.stripTapped(x)
    onStripSlid: way => root.stripSlid(way)
    onStripLeft: speed => root.stripLeft(speed)

    Rectangle {
      width: area.strip.width
      height: area.strip.height
      visible: height > 0
      color: "black"
    }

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

        KeyLabel {
          anchors.fill: parent
          keyboard: area
          index: slot.index
          key: slot.modelData
          lit: slot.lit
          letterSize: (area.digits ? 5.6 : 5.2) * area.unit
          symbolSize: 3 * area.unit
          softInk: root.softInk
          fontFamily: root.fontFamily
        }
      }
    }

    WordBar {
      keyboard: area
      textSize: 4 * area.unit
      softInk: root.softInk
      fontFamily: root.fontFamily
    }
  }
}
