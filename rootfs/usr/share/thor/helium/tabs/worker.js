import {takePicture} from "./pictures.js";

chrome.storage.session.setAccessLevel({accessLevel: "TRUSTED_CONTEXTS"});

const isGrid = tab => /^chrome:\/\/newtab|^chrome-extension:.*\/(open|grid)\.html/.test(tab.pendingUrl || tab.url);

// The grid is a tab too, which is gone once another one is in front.
chrome.action.onClicked.addListener(async tab => {
    if (!isGrid(tab)) {
        await takePicture(tab);
        return chrome.tabs.create({url: "open.html", index: tab.index + 1, windowId: tab.windowId});
    }
    const others = (await chrome.tabs.query({windowId: tab.windowId})).filter(other => !isGrid(other));
    const last = others.sort((one, two) => two.lastAccessed - one.lastAccessed)[0];
    if (last) await chrome.tabs.update(last.id, {active: true});
});
chrome.tabs.onActivated.addListener(async ({tabId, windowId}) => {
    const tabs = await chrome.tabs.query({windowId});
    await chrome.tabs.remove(tabs.filter(tab => tab.id !== tabId && isGrid(tab)).map(tab => tab.id));
});

// The button is a square with the number of tabs in it.
async function drawButton() {
    const all = await chrome.tabs.query({lastFocusedWindow: true, windowType: "normal"});
    const tabs = all.filter(tab => !isGrid(tab));
    if (!all.length) return;
    const text = tabs.length > 99 ? "∞" : String(tabs.length);
    const imageData = {};
    for (const size of [16, 32, 48]) {
        const pen = new OffscreenCanvas(size, size).getContext("2d");
        pen.scale(size / 16, size / 16);
        pen.strokeStyle = pen.fillStyle = "#f2f2f4";
        pen.lineWidth = 1.5;
        pen.beginPath();
        pen.roundRect(1.25, 1.25, 13.5, 13.5, 3.5);
        pen.stroke();
        pen.font = `600 ${text.length > 1 ? 8 : 9}px Inter, sans-serif`;
        pen.textAlign = "center";
        const box = pen.measureText(text);
        pen.fillText(text, 8, 8 + (box.actualBoundingBoxAscent - box.actualBoundingBoxDescent) / 2);
        imageData[size] = pen.getImageData(0, 0, size, size);
    }
    await chrome.action.setIcon({imageData});
}

chrome.tabs.onUpdated.addListener((id, change, tab) => {
    // A new tab counts once it has a page.
    if (change.url) drawButton();
    if (change.status === "complete" && tab.active && !isGrid(tab)) setTimeout(takePicture, 500, tab);
});
chrome.tabs.onRemoved.addListener(id => {
    chrome.storage.session.remove(String(id));
    drawButton();
});
for (const event of [chrome.tabs.onCreated, chrome.tabs.onAttached, chrome.tabs.onDetached,
    chrome.windows.onFocusChanged, chrome.runtime.onStartup, chrome.runtime.onInstalled])
    event.addListener(() => drawButton());
drawButton();
