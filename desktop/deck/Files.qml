pragma ComponentBehavior: Bound
import QtQuick
import Quickshell
import Quickshell.Wayland
import Thor.Files
import "." as Deck
import ".." as Shell

// Asks for a file, a folder, or a name and a place to save, for any program: see
// FilePicker. Touch, the controller, the trackpad and a keyboard all do.
PanelWindow {
  id: root
  // Stays while the window fades out, which ends the binding.
  property var request: Deck.FilePicker.request
  Component.onCompleted: { request = Deck.FilePicker.request; start(); }
  readonly property bool opened: Deck.FilePicker.opened
  readonly property bool saves: request.kind === "save"
  // A folder is the answer, or where several files go.
  readonly property bool wantsFolder: request.kind === "folder" || request.kind === "files"

  color: "transparent"
  anchors { left: true; right: true; top: true; bottom: true }
  WlrLayershell.layer: WlrLayer.Overlay
  WlrLayershell.namespace: "pond-files"
  WlrLayershell.keyboardFocus: opened ? WlrKeyboardFocus.Exclusive : WlrKeyboardFocus.None
  WlrLayershell.exclusionMode: ExclusionMode.Ignore
  // Otherwise it would take the taps on the on-screen keyboard.
  margins.bottom: screen?.name === Deck.State.targetName ? Deck.Keyboard.height : 0
  // What is below gets the taps while this fades out.
  mask: opened ? null : nothing
  Region { id: nothing }
  BackgroundEffect.blurRegion: glass
  onWidthChanged: glass.changed()
  onHeightChanged: glass.changed()
  Region {
    id: glass
    regions: [panel.blurRegion, fade]
  }
  Shell.GlassFade { id: fade; pane: panel; amount: panel.opacity }

  // --- Where it is ---
  // The folders on the way to the open one, from one of the places at the side. An
  // empty path stands for what was used last.
  property var trail: [""]
  readonly property string folder: trail[trail.length - 1]
  readonly property var places: [{kind: "recent", name: "Recent", path: ""}].concat(model.places())
  // "files", "option" (one of the choices below the places), "name" (of a new folder)
  // or "replace".
  property string view: "files"
  property int option: 0
  property int filter: request.filter
  property var choices: ({})
  property var picked: []

  function start() {
    const chosen = request.filters[filter];
    const subject = chosen ? model.subject(chosen.globs, chosen.types) : "";
    const named = kind => places.find(place => place.kind === kind)?.path;
    const usual = request.kind === "open" ? named({image: "pictures", video: "videos"}[subject]) ?? ""
        : request.kind === "folder" ? named("home") : named("downloads") ?? named("home");
    // Programs name the desktop if they don't know better, but ours shows no files.
    const asked = [request.folder, Deck.FilePicker.last[request.app + request.kind]]
        .find(path => path && path.replace(/\/+$/, "") !== named("home") + "/Desktop" && model.kindOf(path) === "folder");
    trail = asked ? trailTo(asked) : [usual];
    const before = {};
    for (const choice of request.choices) before[choice.id] = choice.value;
    choices = before;
    if (saves) rename(request.name);
    toStart();
  }
  function trailTo(path) {
    path = path.length > 1 ? path.replace(/\/+$/, "") : path;
    const within = place => path === place || path.startsWith(place === "/" ? "/" : place + "/");
    const place = places.map(place => place.path).filter(place => place && within(place))
        .sort((a, b) => b.length - a.length)[0] ?? "/";
    const all = [place];
    for (const part of path.slice(place.length).split("/").filter(part => part))
      all.push((all[all.length - 1] + "/" + part).replace("//", "/"));
    return all;
  }
  function open(path) { go(trail.concat(path), ""); }
  function go(next, land) {
    view = "files";
    trail = next;
    model.search = "";
    grid.settle(land);
  }
  // One step back, or nothing if there is none.
  function stepBack() {
    if (view !== "files") {
      const zone = {option: "side", name: "head"}[view] ?? (saves ? "name" : "list");
      view = "files";
      enter(zone);
    } else if (model.search) {
      model.search = "";
    } else if (trail.length > 1) {
      go(trail.slice(0, -1), folder);
      if (zone === "head") enter("list");
    } else {
      return false;
    }
    return true;
  }

  FolderModel {
    id: model
    readonly property var wanted: root.wantsFolder ? null : root.request.filters[root.filter] ?? null
    folder: root.folder
    globs: wanted?.globs ?? []
    types: wanted?.types ?? []
    foldersOnly: root.wantsFolder || root.saves && root.folder === ""
  }

  // --- What the program lets the person choose besides ---
  readonly property var options: {
    const all = request.filters.length > 1
        ? [{id: "", label: "File type", value: filter, items: request.filters.map((item, i) => ({id: i, label: item.name}))}] : [];
    return all.concat(request.choices.map(choice => ({id: choice.id, label: choice.label, value: choices[choice.id], items: choice.options})));
  }
  function setOption(option, value) {
    if (option.id === "") filter = value;
    else choices = Object.assign({}, choices, {[option.id]: value});
  }
  function openOption(index) {
    const chosen = options[index];
    if (!chosen.items.length) {
      setOption(chosen, chosen.value === "true" ? "false" : "true");
      return;
    }
    option = index;
    view = "option";
    zone = "list";
    at.list = Math.max(0, chosen.items.findIndex(item => item.id === chosen.value));
  }

  // --- Answers ---
  function answer(paths) { Deck.FilePicker.answer(paths, folder, filter, choices); }
  function rename(name) {
    field.text = name;
    suggested = true;
    chooseName();
  }
  // Nothing was typed yet, and the text cursor wasn't placed.
  property bool suggested: false
  function chooseName() {
    const name = field.text;
    // Typing keeps what comes after the dot.
    const dot = name.lastIndexOf(".");
    if (dot > 0) field.select(0, dot);
    else field.selectAll();
  }
  readonly property string typed: {
    const name = field.text.trim();
    const dot = request.name.lastIndexOf(".");
    // The program may only be able to open it again with that.
    return view !== "name" && name && !name.includes(".") && dot > 0 ? name + request.name.slice(dot) : name;
  }
  readonly property bool named: typed !== "" && typed !== "." && typed !== ".." && !typed.includes("/")
  function tap(row) {
    const item = model.at(row);
    if (!item.path) return;
    if (item.kind === "folder") open(item.path);
    else if (saves) rename(item.name);
    else if (!request.several) answer([item.path]);
    else picked = picked.includes(item.path) ? picked.filter(path => path !== item.path) : picked.concat(item.path);
  }
  readonly property string mainLabel: view === "name" ? "Create" : view !== "files" ? ""
      : request.kind === "folder" ? "Choose" : saves || request.kind === "files" ? "Save"
      : picked.length ? `Add ${picked.length}` : ""
  readonly property bool ready: view === "name" ? named
      : request.kind === "open" || folder !== "" && (request.kind === "folder" || model.writable && (!saves || named))
  function finish() {
    if (!mainLabel || !ready) return;
    const path = (folder === "/" ? "" : folder) + "/" + typed;
    if (view === "name") {
      const made = model.kindOf(path) === "folder" ? path : model.makeFolder(folder, typed);
      if (!made) { field.selectAll(); return; }
      open(made);
      toStart();
    } else if (request.kind === "folder") {
      answer([folder]);
    } else if (request.kind === "files") {
      answer(model.freePaths(folder, request.names));
    } else if (!saves) {
      answer(picked);
    } else {
      const there = model.kindOf(path);
      if (there === "folder") {
        open(path);
      } else if (there) {
        view = "replace";
        zone = "ask";
        at.ask = 0;
        panel.forceActiveFocus();
      } else {
        answer([path]);
      }
    }
  }
  // The name to save while the field is for a new folder.
  property string kept: ""
  readonly property bool canMake: view === "files" && request.kind !== "open" && folder !== "" && model.writable
  function nameFolder() {
    kept = field.text;
    view = "name";
    model.search = "";
    rename("New folder");
    enter("name");
  }
  onViewChanged: if (view === "files" && kept) { rename(kept); kept = ""; }

  // --- The arrow keys and the controller ---
  // "list", "side", "head" (the buttons above), "name" (the field) or "ask".
  property string zone: "list"
  readonly property QtObject at: QtObject {
    property int list: 0
    property int side: 0
    property int head: 0
    property int ask: 0
  }
  // Nothing is marked before the first key.
  property bool used: false
  readonly property bool hasField: saves && view === "files" || view === "name"
  readonly property var heads: [backButton, makeButton, mainButton, closeButton].filter(button => button.visible && button.enabled)
  readonly property var sides: places.concat(options)
  readonly property int rows: view === "option" ? options[option].items.length : model.count

  function toStart() {
    at.side = Math.max(0, places.findIndex(place => place.path === trail[0]));
    enter(saves ? "name" : "list");
  }
  function enter(next) {
    if (next === "name" && !hasField) next = "list";
    if (next === "list" && view === "name") next = "name";
    if (next === "head") at.head = Math.max(0, heads.indexOf(mainButton.visible && mainButton.enabled ? mainButton : heads[0]));
    if (next === "side") at.side = Math.max(0, view === "option" ? places.length + option : places.findIndex(place => place.path === trail[0]));
    zone = next;
    if (next === "name") field.forceActiveFocus();
    else panel.forceActiveFocus();
  }
  function moveList(to) {
    at.list = Math.max(0, Math.min(rows - 1, to));
    (view === "option" ? items : grid).positionViewAtIndex(at.list, GridView.Contain);
  }
  function move(dx, dy) {
    if (zone === "ask") {
      at.ask = Math.max(0, Math.min(1, at.ask + dx));
    } else if (zone === "side") {
      if (dx > 0) enter("list");
      else if (dy < 0 && at.side === 0) enter("head");
      else at.side = Math.max(0, Math.min(sides.length - 1, at.side + dy));
      side.reveal(at.side);
    } else if (zone === "head") {
      if (dy > 0) enter("name");
      else at.head = Math.max(0, Math.min(heads.length - 1, at.head + dx));
    } else if (zone === "name") {
      if (dx < 0) enter("side");
      else if (dy) enter(dy < 0 ? "head" : "list");
    } else {
      const columns = view === "option" ? 1 : grid.columns;
      if (dx < 0 && at.list % columns === 0 || !rows && dx < 0) enter("side");
      else if (dy < 0 && at.list < columns) enter(hasField ? "name" : "head");
      // Down from the last full row still reaches what is left below.
      else if (dy > 0 && at.list + columns >= rows && Math.floor(at.list / columns) === Math.floor((rows - 1) / columns)) return;
      else if (dx > 0 && columns === 1) return;
      else moveList(at.list + dx + dy * columns);
    }
  }
  function activate() {
    if (zone === "ask") replaceButtons.itemAt(at.ask).clicked();
    else if (zone === "side") side.pick(at.side);
    else if (zone === "head") heads[Math.min(at.head, heads.length - 1)].clicked();
    else if (view === "option") items.pick(at.list);
    else tap(at.list);
  }
  function key(event) {
    const by = {[Qt.Key_Left]: [-1, 0], [Qt.Key_Right]: [1, 0], [Qt.Key_Up]: [0, -1], [Qt.Key_Down]: [0, 1]}[event.key];
    const enters = event.key === Qt.Key_Return || event.key === Qt.Key_Enter;
    const page = {[Qt.Key_PageUp]: -1, [Qt.Key_PageDown]: 1}[event.key];
    event.accepted = true;
    if (event.key === Qt.Key_Escape) {
      if (view !== "files" || model.search) stepBack();
      else Deck.FilePicker.cancel();
    } else if (event.key === Qt.Key_Left && event.modifiers & Qt.AltModifier || event.key === Qt.Key_Back) {
      stepBack();
    } else if (enters && event.modifiers & Qt.ControlModifier) {
      finish();
    } else if (event.key === Qt.Key_H && event.modifiers & Qt.ControlModifier) {
      model.hidden = !model.hidden;
    } else if (by || enters) {
      // From the field, the way is clear without a mark.
      if (!used && zone !== "name") { used = true; return; }
      used = true;
      if (by) move(by[0], by[1]);
      else activate();
    } else if (event.key === Qt.Key_Tab || event.key === Qt.Key_Backtab) {
      used = true;
      if (zone === "ask") { at.ask = 1 - at.ask; return; }
      const zones = (hasField ? ["name"] : []).concat(view === "name" ? [] : ["list"], "head", "side");
      enter(zones[(zones.indexOf(zone) + (event.key === Qt.Key_Tab ? 1 : zones.length - 1)) % zones.length]);
    } else if (page && zone === "list") {
      used = true;
      moveList(at.list + page * grid.columns * Math.max(1, Math.floor(grid.height / grid.cellHeight)));
    } else if (event.key === Qt.Key_Backspace && view === "files") {
      if (model.search) model.search = model.search.slice(0, -1);
      else stepBack();
    } else if (view === "files" && zone !== "name" && event.text >= " " && event.text !== "\x7f"
        && !(event.modifiers & (Qt.ControlModifier | Qt.AltModifier | Qt.MetaModifier)) && (event.text !== " " || model.search)) {
      if (saves) {
        enter("name");
        field.remove(field.selectionStart, field.selectionEnd);
        field.insert(field.cursorPosition, event.text);
      } else {
        model.search += event.text;
        at.list = 0;
      }
    } else {
      event.accepted = false;
    }
  }
  Connections {
    target: Deck.FilePicker
    function onBack() { if (!root.stepBack()) Deck.FilePicker.cancel(); }
    function onStepped(by) {
      if (root.view === "replace") return;
      const now = root.places.findIndex(place => place.path === root.trail[0]);
      side.pick((now + by + root.places.length) % root.places.length);
    }
    function onTurned(dy) {
      const list = root.view === "option" ? items : grid;
      list.contentY = Math.max(list.originY, Math.min(list.originY + list.contentHeight + list.bottomMargin - list.height, list.contentY + dy));
    }
  }

  // The program below waits for the answer.
  MouseArea {
    anchors.fill: parent
    acceptedButtons: Qt.AllButtons
    onWheel: wheel => wheel.accepted = true
  }

  Shell.Shadow {
    anchors.fill: panel
    opacity: panel.opacity
    cornerRadius: panel.radius
    shadows: Shell.PanelStyle.frontShadows
  }
  Shell.PanelBackground {
    id: panel
    readonly property real freeLeft: root.screen && Shell.Displays.hasSidebar(root.screen.name)
        ? Shell.Theme.sidebarOuterMargin + Shell.Theme.sidebarCardExpandedWidth : 0
    width: Math.min(580, root.width - 24)
    height: Math.min(396, root.height - 24)
    x: Math.round(freeLeft + Math.max(12, root.width - freeLeft - width) / 2)
    y: Math.round((root.height - height) / 2)
    onXChanged: glass.changed()
    onYChanged: glass.changed()
    opacity: 0
    Component.onCompleted: opacity = Qt.binding(() => root.opened ? 1 : 0)
    Behavior on opacity { NumberAnimation { duration: Shell.Look.fadeTime; easing.type: Shell.Look.ease } }
    Keys.onPressed: event => root.key(event)
    Accessible.role: Accessible.Dialog
    Accessible.name: title.text

    // --- Above ---
    Item {
      id: header
      width: parent.width
      height: 60
      visible: root.view !== "replace"

      Deck.RoundButton {
        id: backButton
        x: 14
        y: 12
        visible: root.trail.length > 1 || root.view !== "files" || model.search !== ""
        icon: Qt.resolvedUrl("icons/files/back.svg")
        purpose: "Back"
        current: root.used && root.zone === "head" && root.heads[root.at.head] === backButton
        onClicked: root.stepBack()
      }
      Text {
        id: title
        x: backButton.visible ? 62 : 24
        y: 30 - height / 2
        width: buttons.x - x - 12
        text: root.view === "name" ? "New folder" : root.view === "option" ? root.options[root.option].label
            : model.search ? model.search : root.trail.length > 1 ? root.folder.split("/").pop()
            : ({open: root.request.several ? "Choose files" : "Choose a file", folder: "Choose a folder",
              save: "Save file", files: "Save files"})[root.request.kind]
        textFormat: Text.PlainText
        elide: Text.ElideRight
        color: Shell.Look.text
        font.family: Shell.Look.font
        font.weight: Shell.Look.titleWeight
        font.pixelSize: Shell.Look.titleSize
        font.letterSpacing: -0.2
      }
      Row {
        id: buttons
        x: parent.width - width - 14
        y: 12
        spacing: 10
        Deck.RoundButton {
          id: makeButton
          visible: root.canMake
          icon: Qt.resolvedUrl("icons/files/new-folder.svg")
          purpose: "New folder"
          current: root.used && root.zone === "head" && root.heads[root.at.head] === makeButton
          onClicked: root.nameFolder()
        }
        Deck.RoundButton {
          id: mainButton
          visible: root.mainLabel !== ""
          enabled: root.ready
          main: true
          label: root.mainLabel
          current: root.used && root.zone === "head" && root.heads[root.at.head] === mainButton
          onClicked: root.finish()
        }
        Deck.RoundButton {
          id: closeButton
          icon: Qt.resolvedUrl("icons/files/close.svg")
          purpose: "Cancel"
          current: root.used && root.zone === "head" && root.heads[root.at.head] === closeButton
          onClicked: Deck.FilePicker.cancel()
        }
      }
    }

    // --- At the side ---
    Flickable {
      id: side
      x: 12
      y: 60
      width: 144
      height: parent.height - y
      visible: root.view !== "replace"
      clip: true
      contentHeight: sideRows.height + 12
      boundsBehavior: Flickable.StopAtBounds
      function pick(index) {
        root.at.side = index;
        if (index >= root.places.length) {
          root.openOption(index - root.places.length);
          return;
        }
        root.go([root.places[index].path], "");
        root.enter(root.zone === "side" ? "side" : "list");
      }
      function reveal(index) {
        const row = sideRepeater.itemAt(index);
        if (row) contentY = Math.max(Math.min(contentY, row.y), row.y + row.height + 12 - height, 0);
      }
      Column {
        id: sideRows
        width: parent.width
        spacing: 2
        Repeater {
          id: sideRepeater
          model: root.sides
          delegate: Item {
            id: row
            required property var modelData
            required property int index
            readonly property bool place: index < root.places.length
            readonly property bool chosen: place ? root.view !== "option" && modelData.path === root.trail[0]
                : root.view === "option" && index === root.places.length + root.option
            readonly property bool turns: !place && !modelData.items.length
            width: sideRows.width
            // Some room between the places and the rest.
            height: index === root.places.length ? 52 : 40
            Accessible.role: Accessible.Button
            Accessible.name: name.text
            Accessible.onPressAction: side.pick(index)
            Rectangle {
              y: parent.height - height
              width: parent.width
              height: 40
              radius: Shell.Look.rowRadius
              color: root.used && root.zone === "side" && root.at.side === row.index || press.pressed ? Shell.Look.high
                  : row.chosen ? Shell.Look.middle : press.containsMouse ? Shell.Look.low : "transparent"
              Image {
                id: sign
                visible: !row.turns
                x: 12
                anchors.verticalCenter: parent.verticalCenter
                width: 18
                height: 18
                source: Qt.resolvedUrl(`icons/files/${row.place ? row.modelData.kind : "options"}.svg`)
                sourceSize: Qt.size(54, 54)
              }
              Text {
                id: name
                x: row.turns ? 12 : 40
                width: (on.visible ? on.x - 8 : parent.width - 10) - x
                anchors.verticalCenter: parent.verticalCenter
                text: row.place ? row.modelData.name : row.turns ? row.modelData.label
                    : row.modelData.items.find(item => item.id === row.modelData.value)?.label ?? row.modelData.label
                textFormat: Text.PlainText
                elide: Text.ElideRight
                color: row.chosen ? Shell.Look.text : Shell.Theme.colors.secondText
                font.family: Shell.Look.font
                font.pixelSize: Shell.Look.textSize
                font.weight: row.chosen ? Shell.Look.chosenWeight : Shell.Look.textWeight
              }
              Rectangle {
                id: on
                visible: row.turns
                readonly property bool isOn: row.modelData.value === "true"
                x: parent.width - width - 10
                anchors.verticalCenter: parent.verticalCenter
                width: 20
                height: 20
                radius: 10
                color: isOn ? Shell.Look.main : Shell.Look.middle
                Image {
                  anchors.centerIn: parent
                  visible: on.isOn
                  width: 13
                  height: 13
                  source: Qt.resolvedUrl("icons/files/tick.svg")
                  sourceSize: Qt.size(39, 39)
                }
              }
              MouseArea {
                id: press
                anchors.fill: parent
                hoverEnabled: true
                onClicked: side.pick(row.index)
              }
            }
          }
        }
      }
    }

    // --- The name ---
    Rectangle {
      x: 168
      y: 60
      width: parent.width - x - 12
      height: 40
      visible: root.hasField
      radius: Shell.Look.rowRadius
      color: Shell.Look.middle
      TextInput {
        id: field
        x: 14
        // As high as the row, so that a tap anywhere in it moves the text cursor.
        width: parent.width - 28
        height: parent.height
        verticalAlignment: TextInput.AlignVCenter
        clip: true
        color: Shell.Look.text
        selectionColor: Shell.PanelStyle.accentText
        selectedTextColor: Shell.Look.text
        font.family: Shell.Look.font
        font.pixelSize: Shell.Look.textSize
        inputMethodHints: Qt.ImhNoPredictiveText
        onActiveFocusChanged: if (activeFocus) root.zone = "name"
        onTextEdited: root.suggested = false
        // The first tap is for another name, the next one places the text cursor. After a
        // finger lifts, the field places it itself, a little later than this.
        TapHandler {
          onTapped: {
            if (root.suggested) Qt.callLater(root.chooseName);
            root.suggested = false;
          }
        }
        // Not "accepted", after which the key would go on to the list.
        Keys.onReturnPressed: root.finish()
        Keys.onEnterPressed: root.finish()
        Keys.onPressed: event => {
          // The other arrows move the text cursor.
          const leaves = event.key === Qt.Key_Left && cursorPosition === 0 && !selectedText
              || [Qt.Key_Up, Qt.Key_Down, Qt.Key_Escape, Qt.Key_Tab, Qt.Key_Backtab].includes(event.key)
              || event.key === Qt.Key_Left && event.modifiers & Qt.AltModifier;
          event.accepted = false;
          if (leaves) root.key(event);
        }
      }
    }

    // --- The files ---
    GridView {
      id: grid
      readonly property int columns: model.pictures && !root.saves ? 3 : 1
      // Marks around a picture need some room.
      x: 164
      y: root.hasField ? 104 : 56
      width: parent.width - x - 4
      height: parent.height - y
      topMargin: 4
      bottomMargin: 12
      leftMargin: 4
      visible: root.view === "files"
      clip: true
      boundsBehavior: Flickable.StopAtBounds
      cellWidth: Math.floor((width - 4) / columns)
      cellHeight: columns > 1 ? 94 : 44
      model: model
      delegate: Item {
        id: cell
        required property int index
        required property string name
        required property string path
        required property string kind
        required property string thumbnail
        required property string day
        width: grid.cellWidth
        height: grid.cellHeight
        Deck.FileCell {
          width: parent.width - 8
          height: parent.height - (grid.columns > 1 ? 8 : 4)
          label: cell.name
          kind: cell.kind
          thumbnail: cell.thumbnail
          note: cell.day
          tile: grid.columns > 1
          picked: root.picked.includes(cell.path)
          current: root.used && root.zone === "list" && root.at.list === cell.index
          onTapped: {
            root.at.list = cell.index;
            root.tap(cell.index);
          }
        }
      }

      // What to stay at when the folder has been read, or read again.
      property string land: ""
      property real keptY: 0
      function settle(path) {
        land = path;
        keptY = -topMargin;
        root.at.list = 0;
      }
      Connections {
        target: model
        function onModelAboutToBeReset() {
          if (!model.ready) return;
          grid.keptY = grid.contentY - grid.originY;
          if (!grid.land) grid.land = model.at(root.at.list).path ?? "";
        }
        function onListed() {
          if (!model.ready) return;
          const there = model.indexOf(grid.land);
          root.at.list = Math.max(0, there);
          grid.forceLayout();
          grid.contentY = Math.max(-grid.topMargin, Math.min(grid.keptY, grid.contentHeight + grid.bottomMargin - grid.height)) + grid.originY;
          if (there > 0 && root.used) grid.positionViewAtIndex(there, GridView.Contain);
          grid.land = "";
        }
      }
    }
    Text {
      visible: grid.visible && model.ready && !model.count
      anchors.centerIn: grid
      text: model.search ? "No match" : model.foldersOnly ? "No folders" : "No files"
      color: Shell.Theme.colors.secondText
      font.family: Shell.Look.font
      font.pixelSize: Shell.Look.textSize
    }

    // --- What to choose from ---
    ListView {
      id: items
      x: 168
      y: 60
      width: parent.width - x - 12
      height: parent.height - y
      visible: root.view === "option"
      clip: true
      spacing: 4
      bottomMargin: 12
      boundsBehavior: Flickable.StopAtBounds
      model: visible ? root.options[root.option].items : []
      function pick(index) {
        const option = root.options[root.option];
        root.setOption(option, option.items[index].id);
        root.stepBack();
      }
      delegate: Deck.FileCell {
        id: item
        required property var modelData
        required property int index
        width: items.width
        label: modelData.label
        picked: modelData.id === root.options[root.option]?.value
        current: root.used && root.zone === "list" && root.at.list === index
        onTapped: items.pick(index)
      }
    }

    // --- A file with that name is there ---
    Column {
      anchors.centerIn: parent
      width: 320
      spacing: 18
      visible: root.view === "replace"
      Text {
        width: parent.width
        text: `Replace “${root.typed}”?`
        textFormat: Text.PlainText
        horizontalAlignment: Text.AlignHCenter
        wrapMode: Text.WrapAtWordBoundaryOrAnywhere
        maximumLineCount: 3
        elide: Text.ElideRight
        color: Shell.Look.text
        font.family: Shell.Look.font
        font.weight: Shell.Look.titleWeight
        font.pixelSize: Shell.Look.titleSize
      }
      Row {
        width: parent.width
        spacing: 8
        Repeater {
          id: replaceButtons
          model: ["Cancel", "Replace"]
          delegate: Deck.RoundButton {
            required property string modelData
            required property int index
            width: (parent.width - 8) / 2
            label: modelData
            main: index === 1
            current: root.used && root.zone === "ask" && root.at.ask === index
            onClicked: {
              if (index === 1) root.answer([(root.folder === "/" ? "" : root.folder) + "/" + root.typed]);
              else root.stepBack();
            }
          }
        }
      }
    }
  }
}
