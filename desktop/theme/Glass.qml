import QtQuick
import ".." as Shell

// Grey liquid glass: white text and no outlines. Solid white means that something
// is on or chosen.
Unthemed {
  glass: true
  translucent: true

  readonly property color grey: Shell.Look.glass
  // niri draws the glass itself, with the grey in it: see `liquid` in its config.
  readonly property color pane: clear
  readonly property color low: Shell.Look.low
  readonly property color middle: Shell.Look.middle
  readonly property color high: Shell.Look.high
  readonly property color clear: Qt.rgba(1, 1, 1, 0)

  accent: "white"
  accentText: grey
  secondText: Shell.Look.secondOnGlass
  errorText: Shell.Look.danger
  good: "white"

  surface: grey
  backSurface: "#1F1F20"
  border: clear
  panelSurface: pane
  panelBorder: clear
  outline: middle
  hover: "#363638"
  pressed: "#444446"

  controlFill: low
  controlHover: middle
  rowHover: low
  settingsRow: low
  weekFill: low
  sliderTrack: Qt.rgba(1, 1, 1, 0.28)
  sliderFill: "white"
  sliderBubble: "white"
  todayFill: "white"

  drawerFill: middle
  drawerHover: high
  drawerRowHover: low
  drawerToggleAlpha: 0.28
  fieldFocus: middle
  checkFill: middle
  checkHover: high
  menuSurface: Shell.Look.menu
  menuBorder: clear
  closeFill: Qt.tint(grey, high)
  closeHover: "white"
  closeBorder: clear
  closeHoverGlyph: grey

  overlayOpacity: 0.35
  card: grey
  modalSurface: panelSurface
  modalBorder: clear
  menuCard: pane
  menuControl: middle
  menuCardHover: Qt.alpha("#363638", 0.8)
  sessionControl: middle
  trayHover: middle

  notificationHover: low
  notificationText: "white"
  notificationCloseFill: "#48484A"
  notificationCloseHover: "white"
  dismissGlyph: "white"
  dismissHoverGlyph: grey
  inlineFill: low
  inlineHoverFill: middle

  sidebarCardFill: pane
  sidebarCardHoverFill: Qt.rgba(1, 1, 1, 0.04)
  sidebarCardOutline: clear
  sidebarHoverFill: low
  sidebarInnerOutline: clear
  sidebarForeground: "white"
  sidebarSliderTrack: sliderTrack
  sidebarDivider: middle
  sidebarButtonSelected: high
  sidebarButtonHover: middle
  sidebarButtonRest: clear
  feedbackDotOff: sliderTrack
  installHover: low

  workspaceActiveIndicatorColor: middle
  workspaceLauncherActive: clear
  workspaceActiveRing: clear
  workspaceIconOutline: clear
  workspaceControlHover: middle
  workspacePlaceholderColor: Qt.rgba(1, 1, 1, 0.05)
  workspaceDropFill: middle
  workspaceDropStroke: clear
  workspaceNumberText: "white"
  workspaceNumberBackground: "#5B5B5D"
  workspaceNumberDragBackground: "#787878"
  workspaceDragBackground: "#48484A"
}
