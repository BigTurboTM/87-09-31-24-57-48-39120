import QtQuick
import Thor.Input

// Turns touches into pointer moves, clicks and scrolling:
// - one finger moves, and a tap clicks
// - a tap followed by a hold drags, and by another tap double-clicks
// - two fingers scroll, and tap for a right click. Three tap for a middle click
QtObject {
  id: root
  // Physical pixels in one of ours, here and on the screen with the pointer.
  property real scale: 1
  property real pointerScale: 1

  readonly property int leftButton: 0x110
  readonly property int rightButton: 0x111
  readonly property int middleButton: 0x112
  // In physical pixels and ms.
  readonly property int tapDistance: 30
  readonly property int tapTime: 230
  readonly property real glideSpeed: 0.8
  readonly property real scrollFactor: 1.5

  property var fingers: ({})
  property int most: 0
  property bool moved: false
  property bool dragging: false
  // The gesture began right after a tap, whose button is still down.
  property bool again: false
  property string scrollAxis: ""
  property double startTime: 0
  property double lastMove: 0
  property real speedX: 0
  property real speedY: 0

  // Holds the button of a tap for a moment, in case it becomes a drag.
  property Timer click: Timer {
    interval: root.tapTime
    onTriggered: VirtualInput.button(root.leftButton, false)
  }
  // The pointer keeps moving after a flick.
  property Timer glide: Timer {
    interval: 8
    repeat: true
    onTriggered: {
      VirtualInput.move(root.speedX * interval / root.pointerScale, root.speedY * interval / root.pointerScale);
      root.speedX *= 0.944;
      root.speedY *= 0.944;
      if (Math.hypot(root.speedX, root.speedY) < 0.05) stop();
    }
  }

  function tap(button) {
    VirtualInput.button(button, true);
    VirtualInput.button(button, false);
  }

  function down(id, x, y) {
    glide.stop();
    const first = Object.keys(fingers).length === 0;
    fingers[id] = {x: x, y: y, startX: x, startY: y};
    if (!first) {
      most = Math.max(most, Object.keys(fingers).length);
      return;
    }
    most = 1;
    moved = false;
    scrollAxis = "";
    startTime = lastMove = Date.now();
    speedX = speedY = 0;
    again = dragging = click.running;
    click.stop();
  }

  function move(id, x, y) {
    const finger = fingers[id];
    if (!finger) return;
    const dx = (x - finger.x) * scale, dy = (y - finger.y) * scale;
    finger.x = x;
    finger.y = y;
    const farX = Math.abs(x - finger.startX) * scale, farY = Math.abs(y - finger.startY) * scale;
    if (Math.max(farX, farY) > tapDistance) moved = true;

    const count = Object.keys(fingers).length;
    if (most === 1 || dragging) {
      movePointer(dx, dy);
    } else if (most === 2 && count === 2 && moved) {
      if (!scrollAxis) scrollAxis = farX > farY ? "x" : "y";
      // Each of the two fingers reports its own movement.
      const factor = -scrollFactor / 2 / pointerScale;
      VirtualInput.scroll(scrollAxis === "x" ? dx * factor : 0, scrollAxis === "y" ? dy * factor : 0);
    }
  }

  function movePointer(dx, dy) {
    const now = Date.now();
    const elapsed = Math.max(4, Math.min(40, now - lastMove));
    lastMove = now;
    // Slow moves are precise and fast ones reach far.
    const gain = Math.max(0.25, Math.cbrt(Math.hypot(dx, dy) / elapsed));
    dx *= gain;
    dy *= gain;
    speedX = speedX * 0.8 + dx / elapsed * 0.2;
    speedY = speedY * 0.8 + dy / elapsed * 0.2;
    VirtualInput.move(dx / pointerScale, dy / pointerScale);
  }

  function up(id) {
    if (!fingers[id]) return;
    delete fingers[id];
    if (Object.keys(fingers).length > 0) return;

    const now = Date.now();
    const tapped = !moved && now - startTime <= tapTime;
    if (dragging) {
      dragging = false;
      VirtualInput.button(leftButton, false);
      if (tapped) tap(leftButton);
    } else if (tapped) {
      if (most === 1) {
        VirtualInput.move(0, 0);
        VirtualInput.button(leftButton, true);
        click.start();
      } else {
        tap(most === 2 ? rightButton : middleButton);
      }
    } else if (scrollAxis) {
      VirtualInput.endScroll();
    } else if (most === 1 && now - lastMove < 50 && Math.hypot(speedX, speedY) > glideSpeed) {
      glide.start();
    }
  }

  // Lets go of everything, so that no button stays down.
  function cancel() {
    glide.stop();
    if (dragging || click.running) VirtualInput.button(leftButton, false);
    click.stop();
    if (scrollAxis) VirtualInput.endScroll();
    dragging = false;
    scrollAxis = "";
    fingers = {};
  }
}
