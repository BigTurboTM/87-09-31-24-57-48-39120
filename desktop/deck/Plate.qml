import QtQuick
import "." as Deck
import ".." as Shell

// A card. In place of the keys, the pad draws its glass: see `panes` there.
Shell.Card {
  id: root
  color: !Deck.State.hasOwnScreen ? Shell.Theme.translucent ? Shell.Theme.sidebarCardFill : classicColor
      : "transparent"
  border.width: Deck.State.hasOwnScreen ? 0 : Shell.Theme.translucent ? 1 : 0
}
