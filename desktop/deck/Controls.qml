pragma ComponentBehavior: Bound
import QtQuick
import Quickshell
import "." as Deck
import ".." as Shell
import "../audio" as Audio
import "../settings" as Settings

Shell.Card {
  id: root
  height: 124

  readonly property var actions: [
    {name: "Overview", icon: "icons/overview.svg", niri: ["toggle-overview"]},
    {name: "Resize", icon: "icons/resize.svg", niri: ["switch-preset-column-width"]},
    {name: "Full screen", icon: "icons/fullscreen.svg", niri: ["fullscreen-window"]},
    {name: "Close", icon: "icons/close.svg", niri: ["close-window"]},
    {name: "Keyboard", icon: "icons/keyboard.svg", run: () => Deck.State.toggleKeyboard()},
    // Leaving closes every app, so it takes a second tap.
    {name: "Game Mode", icon: "icons/gamepad.svg", confirm: true, run: () => Settings.State.requestSessionAction("gamemode")}
  ]

  Row {
    x: 14
    y: 10
    spacing: 18
    Repeater {
      model: [
        {icon: "../assets/sound.svg", name: "Volume"},
        {icon: "../assets/brightness.svg", name: "Brightness"}
      ]
      Item {
        id: level
        required property var modelData
        required property int index
        readonly property bool volume: index === 0
        width: (root.width - 28 - 18) / 2
        height: 40

        Image {
          anchors.verticalCenter: parent.verticalCenter
          width: 18
          height: 18
          source: level.modelData.icon
          sourceSize: Qt.size(36, 36)
          fillMode: Image.PreserveAspectFit
          opacity: 0.8
        }
        Shell.Slider {
          id: slider
          // Leaves room for the handle at both ends.
          readonly property int overhang: 17
          x: 22 + overhang
          // Pond's slider is drawn for a mouse.
          scale: 1.25
          transformOrigin: Item.TopLeft
          width: (level.width - x - overhang) / scale
          height: 32
          externalValue: level.volume ? Audio.State.outputVolume : Deck.Brightness.value
          muted: level.volume && Audio.State.outputMuted
          Accessible.name: level.modelData.name
          onMoved: {
            if (level.volume) Audio.State.setOutputVolume(value);
            else Deck.Brightness.set(value);
          }
        }
      }
    }
  }

  Row {
    x: 8
    y: 58
    Repeater {
      model: root.actions
      Item {
        id: button
        required property var modelData
        property bool confirming: false
        width: (root.width - 16) / root.actions.length
        height: 58
        Accessible.role: Accessible.Button
        Accessible.name: modelData.name
        Accessible.onPressAction: activate()

        function activate() {
          if (modelData.confirm && !confirming) {
            confirming = true;
            forget.restart();
            return;
          }
          confirming = false;
          if (modelData.run) modelData.run();
          else Quickshell.execDetached(["niri", "msg", "action"].concat(modelData.niri));
        }

        Timer {
          id: forget
          interval: 3000
          onTriggered: button.confirming = false
        }
        Rectangle {
          anchors.fill: parent
          anchors.margins: 3
          radius: 12
          color: press.pressed ? Shell.PanelStyle.controlHover : Shell.PanelStyle.controlFill
          border.width: button.confirming ? 1 : 0
          border.color: Shell.PanelStyle.accent
        }
        Image {
          anchors.horizontalCenter: parent.horizontalCenter
          y: 11
          width: 20
          height: 20
          source: button.modelData.icon
          sourceSize: Qt.size(40, 40)
        }
        Text {
          y: 36
          width: parent.width
          text: button.confirming ? "Tap again" : button.modelData.name
          color: Shell.Theme.colors.text
          opacity: 0.8
          horizontalAlignment: Text.AlignHCenter
          font.family: Shell.Theme.fontFamily
          font.weight: Font.Medium
          font.pixelSize: 11
        }
        MouseArea {
          id: press
          anchors.fill: parent
          onClicked: button.activate()
        }
      }
    }
  }
}
