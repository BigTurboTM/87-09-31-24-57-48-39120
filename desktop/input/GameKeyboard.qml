import QtQuick
import Thor.Input

// The bottom screen in Game Mode. It has nothing to open or close there: the
// Thor has buttons for Steam's menus.
PadView {
  output: KernelInput
  hasActions: false
  words: "/usr/share/pond-interface/shell/deck/words-en.txt"
}
