import {takePicture} from "./pictures.js";

chrome.storage.session.setAccessLevel({accessLevel: "TRUSTED_CONTEXTS"});

// The button is a square with the number of tabs in it.
async function drawButton() {
    const tabs = await chrome.tabs.query({lastFocusedWindow: true, windowType: "normal"});
    if (!tabs.length) return;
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
    if (change.status === "complete" && tab.active) setTimeout(takePicture, 500, tab);
});
chrome.tabs.onRemoved.addListener(id => {
    chrome.storage.session.remove(String(id));
    drawButton();
});
for (const event of [chrome.tabs.onCreated, chrome.tabs.onAttached, chrome.tabs.onDetached,
    chrome.windows.onFocusChanged, chrome.runtime.onStartup, chrome.runtime.onInstalled])
    event.addListener(() => drawButton());
drawButton();
