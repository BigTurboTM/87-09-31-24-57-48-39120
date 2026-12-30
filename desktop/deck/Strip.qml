pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Effects
import Quickshell
import Quickshell.Io
import "." as Deck
import ".." as Shell
import "../battery" as Battery
import "../settings/system" as System

// The strip above the trackpad: a line for each window of the current row on the target
// screen, with the one in view lit. A finger slides the lit part and the windows with it.
Item {
  id: root
  property bool linesShown: true

  readonly property int linesX: 78
  readonly property int linesWidth: 340
  readonly property real part: linesWidth / Math.max(1, count)

  readonly property var workspace: Shell.NiriMsg.workspaces.find(w => w.output === Deck.State.targetName && w.isActive) ?? null
  // The window to go to in each column of the row. Windows above each other share a line.
  readonly property var columns: {
    const found = [];
    if (workspace) {
      for (const w of Object.values(Shell.NiriMsg._windows)) {
        const column = w.workspaceId === workspace.id && !w.isFloating && w.layout?.pos_in_scrolling_layout?.[0];
        if (column && (!found[column - 1] || w.id === workspace.activeWindowId || found[column - 1].hidden))
          found[column - 1] = {id: w.id, hidden: !!w.layout.is_behind_tab};
      }
    }
    return found.filter(Boolean).map(w => w.id);
  }
  readonly property int count: columns.length
  readonly property int workspaceId: workspace?.id ?? -1
  readonly property int active: columns.indexOf(workspace?.activeWindowId ?? null)

  // Which column is in view, also between two of them.
  property real place: 0
  property real slidFrom: 0
  property bool sliding: false

  onActiveChanged: follow()
  // A floating window in front has no column, but the others stay where they are.
  onCountChanged: {
    if (active >= 0) follow();
    else place = Math.max(0, Math.min(count - 1, place));
  }
  onWorkspaceIdChanged: {
    sliding = false;
    spring.stop();
    place = Math.max(0, active);
  }
  Component.onCompleted: place = Math.max(0, active)

  function follow() {
    if (active >= 0 && !sliding && !(spring.running && spring.to === active)) spring.go(active, 0);
  }

  function tap(x) {
    const at = Math.floor((x - linesX) / part);
    if (linesShown && at >= 0 && at < count) Shell.NiriMsg.focusWindow(columns[at]);
  }
  function slide(way) {
    if (!count) return;
    if (!sliding) {
      spring.stop();
      slidFrom = place;
      sliding = true;
    }
    const wanted = slidFrom + way / part, last = count - 1;
    // Past the ends it only gives a little.
    place = wanted < 0 ? wanted * 0.12 : wanted > last ? last + (wanted - last) * 0.12 : wanted;
    niri.send(place, null);
  }
  function letGo(speed) {
    if (!sliding) return;
    sliding = false;
    const columnsPerSecond = speed / part;
    const ahead = Math.max(-0.6, Math.min(0.6, columnsPerSecond * 0.1));
    const to = Math.max(0, Math.min(count - 1, Math.round(place + ahead)));
    niri.send(to, columnsPerSecond);
    spring.go(to, columnsPerSecond);
  }

  // The same as niri's horizontal-view-movement, so that both arrive together.
  FrameAnimation {
    id: spring
    readonly property real rate: Math.sqrt(900)
    property int to
    property real away
    property real push
    function go(target, speed) {
      to = target;
      away = root.place - target;
      push = speed + rate * away;
      restart();
    }
    onTriggered: {
      const t = elapsedTime, off = (away + push * t) * Math.exp(-rate * t);
      root.place = to + off;
      if (t > 0.1 && Math.abs(off) < 0.001) {
        root.place = to;
        stop();
      }
    }
  }

  Socket {
    id: niri
    path: Quickshell.env("NIRI_SOCKET")
    // Only the newest place counts, and the one that the finger left at must arrive.
    property var next: null
    property bool waiting: false
    function send(position, speed) {
      next = {SlideWindows: {output: Deck.State.targetName, position: position, speed: speed}};
      if (connected) pass();
      else connected = true;
    }
    function pass() {
      if (waiting || !next) return;
      waiting = true;
      write(JSON.stringify(next) + "\n");
      flush();
      next = null;
    }
    onConnectedChanged: {
      waiting = false;
      if (connected) pass();
    }
    parser: SplitParser {
      onRead: line => {
        if (line.includes('"Err"')) console.warn("Strip:", line);
        niri.waiting = false;
        niri.pass();
      }
    }
  }

  SystemClock { id: clock; precision: SystemClock.Minutes }
  Text {
    x: 14
    height: root.height
    verticalAlignment: Text.AlignVCenter
    text: System.DateTime.time(clock.date).split(" ")[0]
    color: Shell.Look.stripText
    font.family: Shell.Theme.fontFamily
    font.pixelSize: Shell.Look.textSize
    font.features: { "tnum": 1 }
  }
  Text {
    x: root.width - width - 14
    height: root.height
    verticalAlignment: Text.AlignVCenter
    visible: Battery.State.present
    text: Battery.State.level + " %"
    color: Shell.Look.stripSecond
    font.family: Shell.Theme.fontFamily
    font.pixelSize: Shell.Look.textSize
    font.features: { "tnum": 1 }
  }

  component Lines: Item {
    id: lines
    property bool lit: false
    width: root.linesWidth
    height: 3
    Repeater {
      model: root.count
      Rectangle {
        id: line
        required property int index
        x: index * root.part
        width: root.part - (index < root.count - 1 ? 1.5 : 0)
        height: 3
        radius: 1
        color: lines.lit ? Shell.Look.stripText : Shell.Look.stripLine
        RectangularShadow {
          anchors.fill: parent
          visible: lines.lit
          z: -1
          radius: 1
          blur: 10
          color: Qt.alpha(Shell.Look.stripText, 0.47)
        }
      }
    }
  }
  Item {
    x: root.linesX
    y: 23
    opacity: root.linesShown ? 1 : 0
    visible: opacity > 0
    Behavior on opacity { NumberAnimation { duration: 150 } }

    Lines {}
    // The same lines lit, seen through a gap as wide as one of them.
    Item {
      x: Math.max(0, root.place * root.part)
      y: -12
      width: Math.max(0, Math.min(root.linesWidth, (root.place + 1) * root.part) - x)
      height: 27
      clip: true
      Lines { x: -parent.x; y: 12; lit: true }
    }
  }
}
