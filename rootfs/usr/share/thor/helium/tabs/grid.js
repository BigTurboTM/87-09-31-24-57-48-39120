const grid = document.getElementById("grid");
const add = (parent, tag, name, more = {}) =>
    parent.appendChild(Object.assign(document.createElement(tag), {className: name, ...more}));

const me = await chrome.tabs.getCurrent();
const tabs = (await chrome.tabs.query({windowId: me.windowId})).filter(tab => tab.id !== me.id);
const last = Math.max(...tabs.map(tab => tab.lastAccessed));
const pictures = await chrome.storage.session.get(tabs.map(tab => String(tab.id)));

// The worker closes this tab as soon as another one is in front.
const go = card => chrome.tabs.update(card.tab, {active: true});
const back = () => grid.firstElementChild && go(grid.querySelector(".current"));

function show(tab) {
    const card = add(grid, "div", "card", {tab: tab.id});
    const open = add(card, "button", "open", {onclick: () => go(card)});
    const title = add(open, "div", "title");
    const icon = new URL(chrome.runtime.getURL("/_favicon/"));
    icon.search = new URLSearchParams({pageUrl: tab.url || tab.pendingUrl || "", size: 64});
    add(title, "img", "", {src: icon, alt: ""});
    add(title, "span", "", {textContent: tab.title || "New tab"});
    const picture = add(open, "div", "picture");
    if (pictures[tab.id]) picture.style.backgroundImage = `url(${pictures[tab.id]})`;
    else add(picture, "img", "", {src: icon, alt: ""});
    const close = add(card, "button", "close", {ariaLabel: "Close", tabIndex: -1});
    close.innerHTML = '<svg viewBox="0 0 14 14" stroke="currentColor" stroke-width="1.5" stroke-linecap="round"><path d="M3 3l8 8M11 3l-8 8"/></svg>';
    close.onclick = async () => {
        const next = card.nextElementSibling ?? card.previousElementSibling;
        await chrome.tabs.remove(tab.id);
        card.remove();
        if (card.classList.contains("current")) next?.classList.add("current");
        next?.querySelector(".open").focus();
    };
    return card;
}

for (const tab of tabs) {
    const card = show(tab);
    if (tab.lastAccessed !== last) continue;
    card.classList.add("current");
    card.querySelector(".open").focus({focusVisible: false});
}
grid.querySelector(".current")?.scrollIntoView({block: "center"});

for (const button of document.querySelectorAll("nav button"))
    button.onclick = async () => {
        const {open} = button.dataset;
        if (open !== "private") return chrome.tabs.create(open ? {url: open} : {});
        await chrome.windows.create({incognito: true});
        await back();
    };

// The gamepad's arrows go to the nearest button in their direction.
const ways = {ArrowLeft: [-1, 0], ArrowRight: [1, 0], ArrowUp: [0, -1], ArrowDown: [0, 1]};
addEventListener("keydown", event => {
    if (event.key === "Delete") document.activeElement.parentElement.querySelector(".close")?.click();
    if (event.key === "Escape" || event.key === "BrowserBack") back();
    const way = ways[event.key];
    if (!way) return;
    event.preventDefault();
    const middle = item => {
        const box = item.getBoundingClientRect();
        return [box.x + box.width / 2, box.y + box.height / 2];
    };
    const from = middle(document.activeElement);
    let best, least = Infinity;
    for (const item of document.querySelectorAll(".open, nav button")) {
        const to = middle(item);
        const along = (to[0] - from[0]) * way[0] + (to[1] - from[1]) * way[1];
        const aside = Math.abs((to[0] - from[0]) * way[1]) + Math.abs((to[1] - from[1]) * way[0]);
        // Sideways stays in the row; up and down take the next row, whatever is in it.
        const far = way[0] ? along + aside * 4 : along * 4 + aside;
        if (along > 5 && far < least) [best, least] = [item, far];
    }
    best?.focus({focusVisible: true});
    best?.scrollIntoView({block: "nearest"});
});
