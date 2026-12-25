pragma ComponentBehavior: Bound
import QtQuick
import Quickshell
import Quickshell.Wayland
import Thor.Input
import "." as Deck
import ".." as Shell

// A keyboard and a trackpad for the top screen. The keys are glass on wet
// ground, which reflects what the top screen shows. The apps can take the place
// of the letters.
Item {
  id: root
  readonly property alias letters: area.letters
  readonly property color ink: "white"
  readonly property color inkContrast: "#1D1D1F"
  readonly property var topScreen: Quickshell.screens.find(screen => screen.name === Deck.State.targetName) ?? null

  // Under the ground, which covers it.
  Item {
    id: top
    width: 480
    height: 270
    layer.enabled: true
    layer.mipmap: true
    layer.smooth: true
    ScreencopyView {
      id: view
      anchors.fill: parent
      captureSource: Deck.State.hasOwnScreen && root.visible ? root.topScreen : null
    }
  }
  ScreenLight {
    id: light
    source: view.hasContent ? top : null
    units: Qt.size(area.width / area.unit, area.height / area.unit)
    // Fast typing comes first.
    paused: area.typing
    // Comes once something has changed there.
    onLooked: if (view.hasContent) view.captureFrame()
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

  Binding {
    target: VirtualInput
    property: "screen"
    value: Deck.State.targetName
  }
  Connections {
    target: Deck.State
    // Another window has another text.
    function onTargetWindowChanged() { area.forgetText(); }
  }

  PadArea {
    id: area
    anchors.fill: parent
    output: VirtualInput
    pixelScale: Screen.devicePixelRatio
    topScale: root.topScreen?.devicePixelRatio ?? 1
    words: Quickshell.shellPath("deck/words-en.txt")
    readsText: Deck.State.hasOwnScreen
    lettersHidden: Deck.State.appsOpen
    suggestionFont: Qt.font({family: Shell.Theme.fontFamily, weight: Font.Medium})
    onAction: name => {
      if (name === "Apps") Deck.State.toggle();
      else if (name === "Overview") Quickshell.execDetached(["niri", "msg", "action", "toggle-overview"]);
      else if (name === "Resize") Deck.State.act("switch-preset-window-width");
      else if (name === "Close") Deck.State.act("close-window");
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
            || modelData.label === "Apps" && Deck.State.appsOpen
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
          font.family: Shell.Theme.fontFamily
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
          font.family: Shell.Theme.fontFamily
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
      font.family: Shell.Theme.fontFamily
      font.pixelSize: Math.max(1, Math.round(4 * area.unit))
      fontSizeMode: Text.HorizontalFit
      minimumPixelSize: 8
    }
  }
}
