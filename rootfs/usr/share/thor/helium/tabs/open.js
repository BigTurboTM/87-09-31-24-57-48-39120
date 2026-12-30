// The grid is the new tab page, whose address is empty. Opened directly, the
// address bar would have the focus. From here it is the grid.
if (performance.getEntriesByType("navigation")[0].type === "back_forward") chrome.tabs.getCurrent().then(tab => chrome.tabs.remove(tab.id));
else addEventListener("load", () => chrome.tabs.update({url: "chrome://newtab"}));
