import QtQuick

// Grey glass: one dark grey over the blurred background, white text and no
// outlines. Solid white means that something is on or chosen.
Unthemed {
  glass: true
  translucent: true

  readonly property color grey: "#282829"
  // Over a blurred background that niri makes more colorful, this looks like
  // half-dark glass with the grey on it.
  readonly property color pane: Qt.alpha("#1E1E1F", 0.79)
  readonly property color low: Qt.rgba(1, 1, 1, 0.07)
  readonly property color middle: Qt.rgba(1, 1, 1, 0.12)
  readonly property color high: Qt.rgba(1, 1, 1, 0.2)
  readonly property color clear: Qt.rgba(1, 1, 1, 0)

  accent: "white"
  accentText: grey
  secondText: "#BFC1C4"
  errorText: "#FFB4AB"
  good: "white"

  surface: grey
  backSurface: "#1F1F20"
  border: clear
  panelSurface: Qt.alpha(pane, 0.84)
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
  menuSurface: "#2E2E30"
  menuBorder: clear
  closeFill: "#48484A"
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
  sidebarCardHoverFill: Qt.alpha("#262628", 0.79)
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
