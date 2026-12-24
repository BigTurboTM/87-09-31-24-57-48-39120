pragma ComponentBehavior: Bound
import QtQuick
import Quickshell
import Thor.Input
import "." as Deck
import ".." as Shell
import "keys.js" as Keys

// A keyboard and a trackpad for the top screen. The apps can take the place of
// the letters.
Item {
  id: root
  property string page: "letters"
  readonly property var layout: Keys.arrange(width, height, Deck.State.appsOpen ? "apps" : page)
  readonly property var rows: layout.rows
  readonly property real unit: Math.min(width, height) / 100
  // The key under each finger, by the finger's number. Null on the trackpad.
  property var fingers: ({})
  property var touched: []
  property var active: []
  property bool shifted: false

  readonly property var keyboard: new Keys.Keyboard((code, pressed) => VirtualInput.key(code, pressed))

  function refresh() {
    touched = Object.values(fingers).filter(key => key).map(key => key.label);
    active = [Keys.SHIFT, Keys.CTRL, Keys.ALT].filter(code => keyboard.isActive(code));
    shifted = active.includes(Keys.SHIFT);
  }

  function press(id, x, y) {
    if (Keys.contains(layout.trackpad, x, y)) {
      fingers[id] = null;
      trackpad.down(id, x, y);
      return;
    }
    if (Deck.State.appsOpen && y >= rows.y) return;
    const index = Keys.indexAt(layout.keys, x, y);
    if (index < 0) return;
    const key = layout.keys[index].key;
    fingers[id] = key;
    // Type as the finger lands, so that fast typing with two thumbs keeps its order.
    if (key.kind === "key" || key.kind === "modifier") keyboard.press(key);
    else if (key.kind === "page") page = page === "letters" ? "symbols" : "letters";
  }

  function release(id) {
    const key = fingers[id];
    if (key === undefined) return;
    delete fingers[id];
    if (key === null) trackpad.up(id);
    else if (key.kind === "key" || key.kind === "modifier") keyboard.release(key);
    else if (key.label === "Apps") Deck.State.toggle();
    else if (key.label === "Overview") Quickshell.execDetached(["niri", "msg", "action", "toggle-overview"]);
    else if (key.label === "Resize") Deck.State.act("switch-preset-window-width");
    else if (key.label === "Close") Deck.State.act("close-window");
  }

  function releaseAll() {
    keyboard.releaseAll();
    trackpad.cancel();
    fingers = {};
    refresh();
  }
  onVisibleChanged: if (!visible) releaseAll()
  Component.onDestruction: { keyboard.releaseAll(); trackpad.cancel(); }

  Binding {
    target: VirtualInput
    property: "screen"
    value: Deck.State.targetName
  }

  Deck.Trackpad {
    id: trackpad
    scale: Screen.devicePixelRatio
    pointerScale: Quickshell.screens.find(screen => screen.name === Deck.State.targetName)?.devicePixelRatio ?? 1
  }

  Rectangle {
    x: root.layout.trackpad.x
    y: root.layout.trackpad.y
    width: root.layout.trackpad.width
    height: root.layout.trackpad.height
    radius: 3.2 * root.unit
    color: Shell.Theme.sidebarCardFill
    border.width: 1
    border.color: Shell.Theme.colors.sidebarInnerOutline
  }

  Repeater {
    model: root.layout.keys
    Rectangle {
      id: slot
      required property var modelData
      readonly property var key: modelData.key
      readonly property bool lit: root.touched.includes(key.label) || root.active.includes(key.code)
          || key.label === "Apps" && Deck.State.appsOpen
      x: modelData.x
      y: modelData.y
      width: modelData.width
      height: modelData.height
      radius: 2.1 * root.unit
      color: lit ? Shell.Theme.colors.text : key.named ? Shell.PanelStyle.controlFill : Shell.PanelStyle.controlHover
      Accessible.role: Accessible.Button
      Accessible.name: key.label || "Space"

      Text {
        anchors.fill: parent
        anchors.margins: 2
        text: root.shifted && slot.key.shiftedLabel ? slot.key.shiftedLabel : slot.key.label
        textFormat: Text.PlainText
        color: slot.lit ? "#202020" : Shell.Theme.colors.text
        horizontalAlignment: Text.AlignHCenter
        verticalAlignment: Text.AlignVCenter
        font.family: Shell.Theme.fontFamily
        font.weight: Font.Medium
        font.pixelSize: Math.round((slot.key.named ? 3.2 : 5.2) * root.unit)
        fontSizeMode: Text.HorizontalFit
        minimumPixelSize: 8
      }
    }
  }

  MultiPointTouchArea {
    anchors.fill: parent
    maximumTouchPoints: 10
    onPressed: points => {
      for (const point of points) root.press(point.pointId, point.x, point.y);
      root.refresh();
    }
    onUpdated: points => {
      for (const point of points)
        if (root.fingers[point.pointId] === null) trackpad.move(point.pointId, point.x, point.y);
    }
    onReleased: points => {
      for (const point of points) root.release(point.pointId);
      root.refresh();
    }
    onCanceled: root.releaseAll()
  }
}
