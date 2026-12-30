pragma ComponentBehavior: Bound
import QtQuick
import Quickshell
import Quickshell.Wayland
import Thor.Input
import "." as Deck
import ".." as Shell

// The keyboard for one thumb over the top screen, while the bottom one is off: see
// Keyboard. What is below keeps its size. The handle moves it.
PanelWindow {
  id: root
  // The sizes here are for the usual 853 x 480. The keys stay as large with another scale.
  readonly property real size: (screen?.width ?? 853) / 853
  readonly property real gap: Shell.Look.gap * size
  readonly property bool shown: Deck.Keyboard.shown
  visible: shown || board.opacity > 0
  color: "transparent"
  anchors { left: true; right: true; top: true; bottom: true }
  WlrLayershell.layer: WlrLayer.Overlay
  WlrLayershell.namespace: "pond-top-keyboard"
  // Taps here must leave the keys with the window.
  WlrLayershell.keyboardFocus: WlrKeyboardFocus.None
  WlrLayershell.exclusionMode: ExclusionMode.Ignore
  BackgroundEffect.blurRegion: Shell.Theme.translucent ? glass : null
  // Everything beside it is for what is below, and all of it while it goes.
  mask: Region {
    id: touched
    Region { item: root.shown ? board : null }
    Region {
      x: root.shown ? Math.round(board.x + handle.x) : 0
      y: root.shown ? Math.round(board.y + handle.y) : 0
      width: root.shown ? Math.round(handle.width) : 0
      height: root.shown ? Math.round(handle.height) : 0
    }
  }
  Region {
    id: glass
    Region { item: board; radius: panel.radius }
    Shell.GlassFade { pane: board; amount: board.opacity }
  }

  Item {
    id: board
    objectName: "topKeyboard"
    width: Math.round(Deck.Keyboard.width * root.size)
    height: Math.round(252 * root.size)
    opacity: root.shown ? 1 : 0
    enabled: root.shown
    Behavior on opacity { NumberAnimation { duration: Shell.Look.fadeTime; easing.type: Shell.Look.ease } }
    onXChanged: glass.changed()
    onYChanged: glass.changed()

    readonly property real mostX: root.width - width - root.gap
    readonly property real mostY: root.height - height - root.gap
    readonly property real restX: Deck.Keyboard.left ? root.gap : mostX
    readonly property real restY: Math.max(root.gap, mostY - Deck.Keyboard.up * root.size)
    onRestXChanged: place()
    onRestYChanged: place()
    Component.onCompleted: place()
    function place() {
      if (handle.pressed) return;
      settling.stop();
      x = restX;
      y = restY;
    }
    // To the nearer side, and all the way down if it was almost there.
    function drop() {
      const from = Qt.point(x, y), up = Math.round((mostY - y) / root.size);
      Deck.Keyboard.moved(x + width / 2 < root.width / 2, up < 40 ? 0 : up);
      x = from.x;
      y = from.y;
      settling.start();
    }
    ParallelAnimation {
      id: settling
      NumberAnimation { target: board; property: "x"; to: board.restX; duration: Shell.Look.moveTime; easing.type: Shell.Look.ease }
      NumberAnimation { target: board; property: "y"; to: board.restY; duration: Shell.Look.moveTime; easing.type: Shell.Look.ease }
    }

    Shell.Shadow {
      anchors.fill: parent
      cornerRadius: panel.radius
      shadows: Shell.PanelStyle.frontShadows
    }
    Shell.PanelBackground {
      id: panel
      anchors.fill: parent
      radius: Shell.Look.panelRadius * root.size
    }

    PadArea {
      id: pad
      anchors.fill: parent
      name: "top"
      small: true
      output: VirtualInput
      words: Quickshell.shellPath("deck/words-en.txt")
      readsText: true
      Connections {
        target: Deck.State
        // Another window has another text.
        function onTargetWindowChanged() { pad.forgetText(); }
      }

      Repeater {
        model: pad.keys
        Rectangle {
          id: slot
          required property var modelData
          required property int index
          readonly property bool lit: pad.isActive(index, pad.revision)
          x: modelData.x
          y: modelData.y
          width: modelData.width
          height: modelData.height
          radius: Shell.Look.rowRadius * root.size
          color: lit ? Qt.rgba(1, 1, 1, 0.86) : Shell.Look.middle
          Accessible.role: Accessible.Button
          Accessible.name: modelData.label || "Space"
          KeyLabel {
            anchors.fill: parent
            keyboard: pad
            index: slot.index
            key: slot.modelData
            lit: slot.lit
            letterSize: 18 * root.size
            symbolSize: Shell.Look.captionSize * root.size
            nameSize: Shell.Look.secondSize * root.size
            softInk: Shell.Look.secondOnGlass
            fontFamily: Shell.Theme.fontFamily
          }
        }
      }
      WordBar {
        keyboard: pad
        textSize: Shell.Look.textSize * root.size
        softInk: Shell.Look.secondOnGlass
        fontFamily: Shell.Theme.fontFamily
      }
    }

    MouseArea {
      id: away
      objectName: "topKeyboardAway"
      x: parent.width - width
      width: 40 * root.size
      height: 45 * root.size
      Accessible.role: Accessible.Button
      Accessible.name: "Hide keyboard"
      Accessible.onPressAction: Deck.Keyboard.putAway()
      onClicked: Deck.Keyboard.putAway()
      Image {
        anchors.horizontalCenter: parent.horizontalCenter
        // In line with the words.
        y: pad.unit * 3.4 + 15 * root.size - height / 2
        width: 20 * root.size
        height: width
        source: Qt.resolvedUrl("icons/keyboard-away.svg")
        sourceSize: Qt.size(60, 60)
        opacity: away.pressed ? 0.6 : 1
      }
    }
    // Reaches above the keyboard, because its line is thin.
    MouseArea {
      id: handle
      objectName: "topKeyboardHandle"
      anchors.horizontalCenter: parent.horizontalCenter
      y: -20 * root.size
      width: 130 * root.size
      height: 36 * root.size
      drag.target: board
      drag.threshold: 4
      drag.minimumX: root.gap
      drag.maximumX: board.mostX
      drag.minimumY: root.gap
      drag.maximumY: board.mostY
      onReleased: board.drop()
      onCanceled: board.drop()
      Rectangle {
        anchors.horizontalCenter: parent.horizontalCenter
        y: 26 * root.size
        width: 44 * root.size
        height: 4 * root.size
        radius: height / 2
        color: Qt.rgba(1, 1, 1, handle.pressed ? 0.9 : 0.5)
      }
    }
  }
}
