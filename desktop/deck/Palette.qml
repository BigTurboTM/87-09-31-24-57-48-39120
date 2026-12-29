pragma ComponentBehavior: Bound
import QtQuick
import Quickshell
import Quickshell.Wayland
import "." as Deck
import ".." as Shell

// The apps and a few commands over the windows of a screen: see Deck.State.open.
PanelWindow {
  id: root
  // Not from the screen property, which changes when this shows.
  required property string name
  visible: Deck.State.paletteName === name
  color: "transparent"
  anchors { left: true; right: true; top: true; bottom: true }
  WlrLayershell.layer: WlrLayer.Overlay
  WlrLayershell.namespace: "pond-palette"
  WlrLayershell.keyboardFocus: visible ? WlrKeyboardFocus.Exclusive : WlrKeyboardFocus.None
  WlrLayershell.exclusionMode: ExclusionMode.Ignore
  // Otherwise it would take the taps on the on-screen keyboard.
  margins.bottom: name === Deck.State.targetName ? Deck.Keyboard.height : 0
  BackgroundEffect.blurRegion: Shell.Theme.translucent ? panel.blurRegion : null

  // Apps first. An empty field shows them all.
  readonly property var rows: !visible ? [] : Deck.State.found.map(app => ({app, name: app.name,
      icon: Quickshell.iconPath(app.icon, "application-x-executable"), note: Deck.State.isOpen(app) ? "Open" : ""}))
      .concat(Deck.State.foundCommands.map(command => ({command, name: command.name, icon: command.icon, note: ""})))
  property int current: 0

  function pick(row) {
    if (!row) return;
    if (row.app) Deck.State.launch(row.app);
    else Deck.State.runCommand(row.command);
  }
  function move(by) {
    current = Math.max(0, Math.min(rows.length - 1, current + by));
    list.positionViewAtIndex(current, ListView.Contain);
  }
  onVisibleChanged: {
    current = 0;
    field.text = "";
    if (visible) field.forceActiveFocus();
  }

  MouseArea {
    anchors.fill: parent
    onClicked: Deck.State.close()
  }

  Shell.Shadow {
    anchors.fill: panel
    cornerRadius: panel.radius
    shadows: Shell.PanelStyle.frontShadows
  }
  Shell.PanelBackground {
    id: panel
    anchors.horizontalCenter: parent.horizontalCenter
    y: 20
    width: 400
    height: search.height + (root.rows.length ? list.height + 12 : 0)

    MouseArea { anchors.fill: parent }

    Item {
      id: search
      width: parent.width
      height: 42
      Image {
        x: 19
        anchors.verticalCenter: parent.verticalCenter
        width: 18
        height: 18
        source: Shell.Theme.icon("search.svg")
        sourceSize: Qt.size(54, 54)
        opacity: 0.8
      }
      Text {
        x: 52
        anchors.verticalCenter: parent.verticalCenter
        visible: !field.text
        text: "Search apps and commands"
        color: Shell.Theme.colors.secondText
        font: field.font
      }
      TextInput {
        id: field
        x: 52
        // As high as the row, so that a tap anywhere in it moves the text cursor.
        width: parent.width - x - 16
        height: parent.height
        verticalAlignment: TextInput.AlignVCenter
        clip: true
        color: Shell.Theme.colors.text
        selectionColor: Shell.PanelStyle.accentText
        font.family: Shell.Theme.fontFamily
        font.pixelSize: 15
        // Words that aren't complete yet count too.
        inputMethodHints: Qt.ImhNoPredictiveText | Qt.ImhNoAutoUppercase
        onTextChanged: {
          Deck.State.query = text;
          root.current = 0;
          list.positionViewAtBeginning();
        }
        onAccepted: root.pick(root.rows[root.current])
        Keys.onEscapePressed: Deck.State.close()
        Keys.onUpPressed: root.move(-1)
        Keys.onDownPressed: root.move(1)
      }
    }
    Rectangle {
      y: search.height
      width: parent.width
      height: 1
      color: Shell.PanelStyle.controlHover
      visible: root.rows.length > 0
    }

    ListView {
      id: list
      x: 6
      y: search.height + 6
      width: parent.width - 12
      // The on-screen keyboard leaves room for this.
      height: Math.min(contentHeight, 5 * 38)
      clip: true
      boundsBehavior: Flickable.StopAtBounds
      model: root.rows
      delegate: Deck.Row {
        id: row
        required property var modelData
        required property int index
        width: list.width
        implicitHeight: 38
        label: modelData.name
        icon: modelData.icon
        isApp: !!modelData.app
        note: modelData.note
        current: index === root.current
        onPicked: root.pick(modelData)
      }
    }
  }
}
