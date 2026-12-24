pragma ComponentBehavior: Bound
import QtQuick
import "." as Deck
import ".." as Shell
import "../audio" as Audio

Shell.Card {
  id: root
  height: 60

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
}
