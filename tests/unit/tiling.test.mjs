import { test, describe, before } from 'node:test';
import assert from 'node:assert/strict';
import { PaperWM, enableSettings } from './paperwm.mjs';
import { FakeWorkspace, fakeWindow, fakeSpace, fakeSpaces } from './fakes.mjs';

const { Tiling } = PaperWM;

before(() => {
    enableSettings();
    // module-level `display` in tiling.js is the global.display stub
    globalThis.display.sort_windows_by_stacking = windows => windows;
    globalThis.display.get_tab_list = () => [];
});

describe('Spaces.spaceOfWindow (239a726)', () => {
    const wsA = new FakeWorkspace(0);
    const wsB = new FakeWorkspace(1);

    test('returns the workspace\'s space when it tiles the window', () => {
        const w = fakeWindow({ workspace: wsA });
        const a = fakeSpace(wsA, [[w]]);
        const b = fakeSpace(wsB);
        assert.equal(fakeSpaces(a, b).spaceOfWindow.call(fakeSpaces(a, b), w), a);
    });

    test('prefers the space tiling the window over its workspace\'s space', () => {
        const w = fakeWindow({ workspace: wsA }); // stale: tiled in B, lives on A
        const a = fakeSpace(wsA);
        const b = fakeSpace(wsB, [[w]]);
        const spaces = fakeSpaces(a, b);
        assert.equal(spaces.spaceOfWindow(w), b);
    });

    test('keeps a floating window with its workspace\'s space', () => {
        const w = fakeWindow({ workspace: wsA });
        const a = fakeSpace(wsA);
        a._floating.push(w);
        const spaces = fakeSpaces(a, fakeSpace(wsB));
        assert.equal(spaces.spaceOfWindow(w), a);
    });

    test('falls back to the workspace\'s space for untiled windows', () => {
        const w = fakeWindow({ workspace: wsB });
        const spaces = fakeSpaces(fakeSpace(wsA), fakeSpace(wsB));
        assert.equal(spaces.spaceOfWindow(w).workspace, wsB);
    });
});

describe('Space.addAll restoring a saved layout (cdc5552)', () => {
    const restore = (windows, ws) => {
        const space = fakeSpace(ws);
        const prev = [windows.map(w => w)]; // one column holding all saved windows
        Tiling.Space.prototype.addAll.call(space, prev);
        return space;
    };

    test('restores plain windows still on the workspace', () => {
        const ws = new FakeWorkspace(0);
        const w = fakeWindow({ workspace: ws });
        assert.deepEqual(restore([w], ws).getWindows(), [w]);
    });

    test('skips closed, moved, sticky and always-on-top windows', () => {
        const ws = new FakeWorkspace(0);
        const other = new FakeWorkspace(1);
        const skipped = [
            fakeWindow({ workspace: ws, closed: true }),
            fakeWindow({ workspace: other }),
            fakeWindow({ workspace: ws, sticky: true }),
            fakeWindow({ workspace: ws, above: true }), // e.g. stale fullscreen "above"
        ];
        const kept = fakeWindow({ workspace: ws });
        const space = restore([...skipped, kept], ws);
        assert.deepEqual(space.getWindows(), [kept]);
    });

    test('skips minimized windows but returns them to the tiling on unminimize', () => {
        const ws = new FakeWorkspace(0);
        const w = fakeWindow({ workspace: ws, minimized: true });
        const space = restore([w], ws);
        assert.deepEqual(space.getWindows(), []);
        assert.equal(w._tiled_on_minimize, true);
    });
});

describe('removePaperWMFlags (cdc5552)', () => {
    test('drops the always-on-top PaperWM added for fullscreen', () => {
        const w = fakeWindow({ above: true, _fullscreen_above: false });
        Tiling.removePaperWMFlags(w);
        assert.equal(w.above, false);
        assert.equal('_fullscreen_above' in w, false);
    });

    test('keeps an always-on-top the window had before fullscreen', () => {
        const w = fakeWindow({ above: true, _fullscreen_above: true });
        Tiling.removePaperWMFlags(w);
        assert.equal(w.above, true);
        assert.deepEqual(w.calls, []);
    });

    test('leaves untracked windows alone', () => {
        const w = fakeWindow({ above: true });
        Tiling.removePaperWMFlags(w);
        assert.equal(w.above, true);
    });
});

describe('column height allocation', () => {
    test('a single window gets all available height', () => {
        assert.deepEqual(Tiling.allocateDefault([fakeWindow()], 1000), [1000]);
    });

    test('equal heights leave room for the gaps', () => {
        const gap = PaperWM.Settings.prefs.window_gap;
        const col = [fakeWindow(), fakeWindow(), fakeWindow()];
        const heights = Tiling.allocateEqualHeight(col, 1000);
        assert.equal(heights.length, 3);
        assert.ok(heights.every(h => h === heights[0]));
        assert.ok(heights.reduce((a, b) => a + b) + 2 * gap <= 1000);
    });

    test('default allocation keeps the selected window\'s height and fills the column', () => {
        const gap = PaperWM.Settings.prefs.window_gap;
        const sel = fakeWindow({ height: 500 });
        const col = [fakeWindow({ height: 300 }), sel, fakeWindow({ height: 100 })];
        const heights = Tiling.allocateDefault(col, 1200, sel);
        assert.equal(heights[1], 500);
        assert.equal(heights.reduce((a, b) => a + b) + 2 * gap, 1200);
        assert.ok(heights[0] > heights[2], 'others keep their proportions');
    });
});

describe('Space.viewportMoveToX', () => {
    test('finishes the animation right away when not animating', () => {
        const calls = [];
        const space = fakeSpace(new FakeWorkspace(0), [], {
            cloneContainer: { x: 0 },
            startAnimate: () => calls.push('startAnimate'),
            moveDone: () => calls.push('moveDone'),
        });
        Tiling.Space.prototype.viewportMoveToX.call(space, 120, false);
        assert.equal(space.cloneContainer.x, 120);
        assert.equal(space.targetX, 120);
        assert.deepEqual(calls, ['startAnimate', 'moveDone']);
    });
});
