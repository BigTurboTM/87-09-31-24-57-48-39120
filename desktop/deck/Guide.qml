import QtQuick
import "." as Deck

// Lets the arrow keys go to the nearest thing in their direction, with a ring
// around it. Without this, only Tab moves between the parts of a window.
Item {
  id: root
  // What it moves in, and the part of that to start in.
  required property Item area
  required property Item start
  // Only shows the ring once the keys are used.
  property bool used: false
  readonly property Item current: Window.activeFocusItem

  // For Keys.onPressed of the area, which gets the keys that nothing in it wanted.
  function press(event) {
    const dx = event.key === Qt.Key_Right ? 1 : event.key === Qt.Key_Left ? -1 : 0;
    const dy = event.key === Qt.Key_Down ? 1 : event.key === Qt.Key_Up ? -1 : 0;
    if (!dx && !dy) return;
    event.accepted = true;
    const items = all(area, item => item.activeFocusOnTab);
    const next = items.includes(current) ? nearest(items, current, dx, dy)
        : all(start, item => item.activeFocusOnTab)[0] ?? items[0];
    if (!next) return;
    used = true;
    next.forceActiveFocus(Qt.TabFocusReason);
    reveal(next);
  }

  function all(item, fits) {
    if (!item || !item.visible || !item.enabled || item.opacity === 0) return [];
    let found = fits(item) ? [item] : [];
    for (const child of item.children) found = found.concat(all(child, fits));
    return found;
  }

  function nearest(items, from, dx, dy) {
    const place = item => item.mapToItem(area, 0, 0, item.width, item.height);
    const a = place(from);
    let best = null, least = Infinity;
    for (const item of items) {
      if (item === from) continue;
      const b = place(item);
      const right = b.x - a.x - a.width, left = a.x - b.x - b.width;
      const below = b.y - a.y - a.height, above = a.y - b.y - b.height;
      const ahead = dx ? (dx > 0 ? right : left) : dy > 0 ? below : above;
      const aside = Math.max(0, ...(dx ? [below, above] : [right, left]));
      // Down from the last row stays there, and doesn't go to the power buttons beside it.
      if (ahead < -4 || dy && aside > 0) continue;
      const off = dx ? b.y + b.height / 2 - a.y - a.height / 2 : b.x + b.width / 2 - a.x - a.width / 2;
      const far = ahead + 3 * aside + Math.abs(off) / 10;
      if (far < least) { least = far; best = item; }
    }
    // From elsewhere, go to the tab or option that is chosen.
    if (best?.chosen === false && best.parent !== from.parent)
      return items.find(item => item.parent === best.parent && item.chosen) ?? best;
    return best;
  }

  function reveal(item) {
    for (let view = item.parent; view && view !== area; view = view.parent) {
      if (view.contentItem === undefined || view.contentY === undefined) continue;
      const top = item.mapToItem(view.contentItem, 0, 0).y - 8;
      const bottom = top + item.height + 16;
      if (top < view.contentY) view.contentY = Math.max(view.originY, top);
      else if (bottom > view.contentY + view.height)
        view.contentY = Math.min(Math.max(0, view.originY + view.contentHeight - view.height), bottom - view.height);
      return;
    }
  }

  // The right stick scrolls the list or page that is shown.
  Connections {
    target: Deck.State
    function onTurned(dy) {
      const view = root.all(root.start, item => item.contentY !== undefined && item.contentHeight > item.height).pop();
      if (view) view.contentY = Math.max(view.originY,
          Math.min(view.originY + view.contentHeight - view.height, view.contentY + dy));
    }
  }

  // Some show it very clearly themselves.
  readonly property Item target: used && current?.activeFocusOnTab && current.highlighted !== true
      // Around the whole field, not only its text.
      ? (current.cursorPosition === undefined ? current.ringed ?? current : current.parent) : null
  Deck.Ring {
    parent: root.target ?? root
    visible: root.target !== null
  }
}
