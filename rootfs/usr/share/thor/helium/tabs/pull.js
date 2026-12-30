// A finger that pulls the top of a page down loads it again. Helium's own
// Chromium only does that on Android.
(() => {
    const far = 110;
    let start, sign, face, pulled = 0;

    // Whatever is under the finger may scroll by itself, or use the pull.
    function atTop(item) {
        for (; item; item = item.parentElement ?? item.getRootNode().host) {
            if (item.scrollTop > 0) return false;
            const style = getComputedStyle(item);
            if (style.overscrollBehaviorY !== "auto" || !/auto|manipulation|pan-y|pan-down/.test(style.touchAction)) return false;
        }
        return scrollY <= 0;
    }

    function draw() {
        if (!sign) {
            sign = document.createElement("div");
            const root = sign.attachShadow({mode: "closed"});
            root.innerHTML = `<style>
                div { position: fixed; z-index: 2147483647; top: -48px; left: calc(50% - 20px); width: 40px; height: 40px;
                    display: grid; place-items: center; border-radius: 20px; background: #2e2e30; color: #bfc1c4; pointer-events: none; }
                .ready { background: #fff; color: #1c1d1f; }
                </style><div><svg width="20" viewBox="0 0 20 20" fill="none" stroke="currentColor" stroke-width="2"
                stroke-linecap="round" stroke-linejoin="round"><path d="M16 10a6 6 0 1 1-1.800-4.300L16 7.500M16 3.500v4h-4"/></svg></div>`;
            face = root.querySelector("div");
        }
        if (!sign.isConnected) document.documentElement.append(sign);
        const part = Math.min(pulled / far, 1);
        face.className = part === 1 ? "ready" : "";
        face.style.transform = `translateY(${part * 72}px) rotate(${part * 270}deg)`;
    }

    function end(event) {
        if (start && event.type === "touchend" && pulled >= far) location.reload();
        else sign?.remove();
        start = undefined;
        pulled = 0;
    }

    addEventListener("touchstart", event => {
        const [finger] = event.touches;
        start = event.touches.length === 1 && atTop(event.composedPath()[0]) ? {x: finger.clientX, y: finger.clientY} : undefined;
        if (!start) sign?.remove();
    }, {passive: true, capture: true});
    addEventListener("touchmove", event => {
        if (!start) return;
        const down = event.touches[0].clientY - start.y, aside = Math.abs(event.touches[0].clientX - start.x);
        // Sideways is another page, and up is scrolling.
        if (event.defaultPrevented || scrollY > 0 || down < -10 || (!pulled && aside > 10 && aside > down)) return end(event);
        pulled = down;
        if (down > 10) draw();
    }, {passive: true});
    addEventListener("touchend", end, {passive: true, capture: true});
    addEventListener("touchcancel", end, {passive: true, capture: true});
})();
