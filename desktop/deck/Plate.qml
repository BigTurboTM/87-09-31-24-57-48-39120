import QtQuick
import "." as Deck
import ".." as Shell

// A card, as light as the keys when it is in their place.
Shell.Card {
  id: root
  color: !Deck.State.hasOwnScreen ? Shell.Theme.translucent ? Shell.Theme.sidebarCardFill : classicColor
      : Qt.rgba(1, 1, 1, 0.09)
  border.width: Deck.State.hasOwnScreen ? 0 : Shell.Theme.translucent ? 1 : 0
}
