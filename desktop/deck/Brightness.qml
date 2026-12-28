pragma Singleton
import QtQuick
import Quickshell
import Quickshell.Io

// One level for both screens. The bottom panel is dimmer, so it is set higher.
// Game Mode has it too, so this may not ask niri, or anything else in the shell that does.
Singleton {
  id: root
  readonly property string helper: Quickshell.shellDir + "/settings/appearance/control.py"
  readonly property string primary: Quickshell.env("ARMADA_PRIMARY_CONNECTOR") || ""
  readonly property string secondary: Quickshell.env("ARMADA_SECONDARY_CONNECTOR") || ""
  readonly property real ratio: Number(Quickshell.env("ARMADA_SECONDARY_BACKLIGHT_SYNC_RATIO")) || 1
  property real value: 1
  property bool pending: false

  function set(level) {
    value = level;
    if (writer.running) { pending = true; return; }
    let levels = primary ? [primary, String(level)] : [];
    if (secondary) levels = levels.concat([secondary, String(Math.min(1, level * ratio))]);
    writer.command = ["sh", "-c", 'helper=$1; shift; while [ $# -gt 1 ]; do python3 "$helper" brightness "$1" "$2"; shift 2; done',
        "sh", helper].concat(levels);
    writer.running = true;
  }

  Process {
    id: writer
    onExited: if (root.pending) { root.pending = false; Qt.callLater(() => root.set(root.value)); }
  }

  // Steam and the brightness keys change it too.
  function refresh() { if (backlight && !writer.running) reader.running = true; }
  readonly property string backlight: Quickshell.env("ARMADA_PRIMARY_BACKLIGHT") || ""
  Component.onCompleted: refresh()
  Process {
    id: reader
    command: ["cat", "brightness", "max_brightness"]
    workingDirectory: "/sys/class/backlight/" + root.backlight
    stdout: StdioCollector {
      onStreamFinished: {
        const [now, most] = text.trim().split("\n").map(Number);
        if (most > 0 && !writer.running) root.value = now / most;
      }
    }
  }
}
