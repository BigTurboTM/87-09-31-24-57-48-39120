pragma Singleton
import QtQuick

// What plates are on.
QtObject {
  // The keyboard's own ground, which draws their glass: see `panes` in PadView.
  property bool drawsGlass: true
}
