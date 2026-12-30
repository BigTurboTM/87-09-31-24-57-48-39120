pragma ComponentBehavior: Bound
import QtQuick
import Quickshell
import Quickshell.Wayland
import "." as Deck
import ".." as Shell
import "../settings" as Settings

// A question or a PIN prompt over everything else on a screen: see Ask.
PanelWindow {
  id: root
  // Stays while it fades out.
  property var request: null
  readonly property bool open: Deck.Ask.shown
  readonly property bool pins: request?.kind === "pin"
  readonly property bool types: request?.kind === "text" || request?.kind === "password"
  // The bottom screen has the digits, and an Enter key.
  readonly property bool padHere: pins && !Deck.State.hasOwnScreen
  readonly property string title: pins || request?.kind === "password" ? Deck.Ask.error || (request?.title ?? "") : request?.title ?? ""

  visible: open || card.opacity > 0
  color: "transparent"
  anchors { left: true; right: true; top: true; bottom: true }
  WlrLayershell.layer: WlrLayer.Overlay
  WlrLayershell.namespace: "pond-ask"
  WlrLayershell.keyboardFocus: open ? WlrKeyboardFocus.Exclusive : WlrKeyboardFocus.None
  WlrLayershell.exclusionMode: ExclusionMode.Ignore
  // What is below gets the taps while this fades out.
  mask: open ? null : nothing
  Region { id: nothing }
  BackgroundEffect.blurRegion: Shell.Theme.translucent ? glass : null
  Region {
    id: glass
    Region { item: card.visible ? card : null; radius: card.radius }
    Shell.GlassFade { pane: card; amount: card.opacity }
  }
  onWidthChanged: glass.changed()
  onHeightChanged: glass.changed()

  Connections {
    target: Deck.Ask
    function onCurrentChanged() { root.take(); }
    function onErrorChanged() { if (Deck.Ask.error) entry.text = ""; }
  }
  Component.onCompleted: take()
  function take() {
    if (!Deck.Ask.current) return;
    request = Deck.Ask.current;
    entry.text = request.value;
    entry.revealed = false;
    guide.used = false;
    // After the window has the keyboard.
    Qt.callLater(() => { if (root.types) entry.focusEditor(); else card.forceActiveFocus(); });
  }
  function press(number) {
    if (pins && number === request.main) Deck.Ask.enter();
    else Deck.Ask.answer(number, types ? entry.text : "");
  }

  Rectangle {
    anchors.fill: parent
    color: "black"
    opacity: root.open ? 0.4 : 0
    Behavior on opacity { NumberAnimation { duration: Shell.Look.fadeTime; easing.type: Shell.Look.ease } }
  }
  // Only the buttons answer.
  MouseArea { anchors.fill: parent; acceptedButtons: Qt.AllButtons; hoverEnabled: true }

  Rectangle {
    id: card
    objectName: "ask"
    // Beside the small keyboard, which is opened after this and so is above it.
    readonly property real beside: Deck.Keyboard.shown ? Deck.Keyboard.width * root.width / 853 : 0
    readonly property real room: root.width - beside - 40
    anchors.centerIn: parent
    anchors.horizontalCenterOffset: (Deck.Keyboard.left ? beside : -beside) / 2
    Behavior on anchors.horizontalCenterOffset { NumberAnimation { duration: Shell.Look.moveTime; easing.type: Shell.Look.ease } }
    width: Math.min(320, room)
    height: parts.height + 40
    radius: Shell.Look.panelRadius
    color: Shell.Theme.colors.modalSurface
    enabled: root.open
    visible: opacity > 0
    opacity: root.open ? 1 : 0
    Behavior on opacity { NumberAnimation { duration: Shell.Look.fadeTime; easing.type: Shell.Look.ease } }
    onXChanged: glass.changed()
    onYChanged: glass.changed()
    focus: true
    Accessible.role: Accessible.Dialog
    Accessible.name: root.title || (root.request?.text ?? "")

    Keys.onPressed: event => {
      if (event.key === Qt.Key_Escape) Deck.Ask.leave();
      else if (root.pins && (event.key === Qt.Key_Backspace || event.key === Qt.Key_Delete)) Deck.Ask.erase();
      else if (root.pins && event.text > " " && event.text <= "~") Deck.Ask.type(event.text);
      else if ([Qt.Key_Return, Qt.Key_Enter, Qt.Key_Space].includes(event.key)) {
        if (event.isAutoRepeat) return;
        const item = guide.used ? root.contentItem.Window.activeFocusItem : null;
        if (item?.tap) item.tap();
        else if (event.key !== Qt.Key_Space) root.press(root.request.main);
      } else { guide.press(event); return; }
      event.accepted = true;
    }
    Deck.Guide { id: guide; area: card; start: buttons }

    Column {
      id: parts
      x: 20; y: 20
      width: parent.width - 40
      spacing: 0
      Text {
        objectName: "askTitle"
        width: parent.width
        visible: text !== ""
        horizontalAlignment: root.pins ? Text.AlignHCenter : Text.AlignLeft
        text: root.title; textFormat: Text.PlainText
        wrapMode: Text.Wrap; maximumLineCount: 3; elide: Text.ElideRight
        color: Shell.Theme.colors.text
        font.family: Shell.Theme.titleFontFamily; font.weight: Shell.Look.titleWeight; font.pixelSize: Shell.Look.titleSize
      }
      Item { width: 1; height: 6; visible: words.visible && root.title !== "" }
      // Programs can say a lot.
      Flickable {
        id: words
        objectName: "askText"
        readonly property string text: Deck.Ask.note || root.request?.text || Deck.Ask.nameOf(root.request?.family ?? [])
        width: parent.width
        height: Math.min(contentHeight, Math.max(60, root.height - 220))
        contentHeight: said.height
        visible: text !== ""
        clip: contentHeight > height
        boundsBehavior: Flickable.StopAtBounds
        Shell.ScrollWheel { view: words }
        Text {
          id: said
          width: parent.width
          horizontalAlignment: root.pins ? Text.AlignHCenter : Text.AlignLeft
          text: words.text; textFormat: Text.PlainText
          wrapMode: Text.Wrap
          color: root.title ? Shell.Theme.colors.secondText : Shell.Theme.colors.text
          font.family: Shell.Theme.fontFamily; font.pixelSize: Shell.Look.textSize
        }
      }

      Item {
        visible: root.pins
        width: parent.width; height: 11 + 18 + 4
        Row {
          objectName: "askDots"
          anchors.horizontalCenter: parent.horizontalCenter
          y: 18
          spacing: 14
          Repeater {
            // The least that it takes is there from the start.
            model: Math.max(Deck.Account.least, Deck.Ask.typed.length)
            delegate: Rectangle {
              required property int index
              width: 11; height: 11; radius: 5.5
              color: index < Deck.Ask.typed.length ? "white" : Shell.Theme.colors.sliderTrack
            }
          }
        }
      }
      Item {
        visible: root.padHere
        width: parent.width; height: digits.height + 16
        Deck.PinPad { id: digits; y: 16; anchors.horizontalCenter: parent.horizontalCenter; account: Deck.Ask }
      }

      Item {
        visible: root.types
        width: parent.width; height: entry.height + (root.title || words.visible ? 14 : 0)
        Shell.Field {
          id: entry
          objectName: "askField"
          anchors.bottom: parent.bottom
          width: parent.width; height: Shell.Look.rowHeight; radius: Shell.Look.rowRadius
          textSize: Shell.Look.textSize
          password: root.request?.kind === "password"
          onAccepted: root.press(root.request.main)
        }
      }

      Item { width: 1; height: root.pins ? 16 : 18 }
      // Side by side if the words fit, otherwise below each other with the main one first.
      Grid {
        id: buttons
        readonly property var numbers: (root.request?.buttons ?? []).map((_, i) => i)
            // Enter is on the bottom screen.
            .filter(i => !root.pins || root.padHere || i !== root.request.main)
        readonly property real part: (parts.width - 8 * (numbers.length - 1)) / Math.max(1, numbers.length)
        readonly property bool beside: numbers.length < 4 && !widths.some(width => width > part)
        readonly property var widths: numbers.map(i => measure.advanceWidth(root.request.buttons[i]) + 28)
        anchors.horizontalCenter: parent.horizontalCenter
        columns: beside ? numbers.length : 1
        spacing: 8
        FontMetrics { id: measure; font.family: Shell.Theme.fontFamily; font.weight: Shell.Look.chosenWeight; font.pixelSize: Shell.Look.textSize }
        Repeater {
          model: buttons.beside ? buttons.numbers : buttons.numbers.slice().reverse()
          delegate: Rectangle {
            id: button
            required property int modelData
            readonly property string label: root.request?.buttons[modelData] ?? ""
            readonly property bool main: modelData === root.request?.main
            function tap() { root.press(modelData); }
            objectName: "askButton" + modelData
            // One button alone isn't as wide as the card.
            width: !buttons.beside ? parts.width : buttons.numbers.length === 1 ? Math.max(136, buttons.widths[0]) : buttons.part
            height: Shell.Look.buttonHeight; radius: height / 2
            color: main ? press.pressed ? Qt.darker(Shell.Look.main, 1.2) : Shell.Look.main
                : press.pressed || press.containsMouse ? Shell.PanelStyle.drawerHover : Shell.PanelStyle.drawerFill
            Behavior on color { ColorAnimation { duration: Shell.Look.pressTime } }
            activeFocusOnTab: true
            Accessible.role: Accessible.Button
            Accessible.name: label
            Accessible.onPressAction: tap()
            Text {
              anchors.centerIn: parent
              width: Math.min(implicitWidth, parent.width - 24)
              text: button.label; textFormat: Text.PlainText; elide: Text.ElideRight
              color: button.main ? Shell.Look.mainText : Shell.Theme.colors.text
              font.family: Shell.Theme.fontFamily; font.pixelSize: Shell.Look.textSize
              font.weight: button.main ? Shell.Look.chosenWeight : Font.Medium
            }
            // The usual ring can't be seen on white.
            Rectangle {
              visible: button.main && guide.used && button.activeFocus
              anchors { fill: parent; margins: -4 }
              radius: height / 2
              color: "transparent"
              border { width: 2; color: "white" }
            }
            // 40 high for a finger.
            MouseArea { id: press; anchors { fill: parent; topMargin: -2; bottomMargin: -2 } hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onClicked: button.tap() }
          }
        }
      }
    }
  }
}
