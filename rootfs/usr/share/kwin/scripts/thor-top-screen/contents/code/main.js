// KWin opens windows on the screen that was touched last. On the Thor that is
// often the bottom one, as the keyboard is there. Windows can still be moved
// to it afterwards.
workspace.windowAdded.connect(window => {
    const main = workspace.screenOrder[0];

    // Only the built-in screens: leave a monitor's windows alone.
    if (!window.normalWindow || window.transient || window.output === main || !/^(DSI|Virtual)-/.test(window.output.name)) {
        return;
    }
    // An emulator's second window that fills the bottom screen is there on purpose.
    if (window.fullScreen && workspace.windowList().some(other => other !== window && other.normalWindow && other.pid === window.pid)) {
        return;
    }
    workspace.sendClientToScreen(window, main);
});
