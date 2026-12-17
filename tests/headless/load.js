/* global Main */ // evaluated in the shell (Shell.Eval), where these are in scope
// Load PaperWM's live module instances into globals for later Shell.Eval calls:
//   globalThis.pwm.Tiling, globalThis.pwm.Scratch
// Importing the extension's own file URL returns the instance the shell already
// loaded (same module cache), so `pwm.Tiling.spaces` is the real state.
// The import is async: run this once, then query in a second Eval call.
(() => {
    const ext = Main.extensionManager.lookup('paperwm@paperwm.github.com');
    if (!ext)
        return 'PaperWM is not installed';
    const base = ext.dir.get_uri();
    globalThis.pwm = {};
    Promise.all([
        import(`${base}/tiling.js`).then(m => { globalThis.pwm.Tiling = m; }),
        import(`${base}/scratch.js`).then(m => { globalThis.pwm.Scratch = m; }),
        // own branch only: absent before it and on PR branches
        import(`${base}/gitversion.js`).then(m => { globalThis.pwm.GitVersion = m; }, () => {}),
    ]).catch(e => { globalThis.pwm.error = String(e); });
    return `loading from ${base}`;
})();
