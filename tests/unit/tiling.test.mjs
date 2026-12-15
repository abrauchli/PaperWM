import { test, describe, before } from 'node:test';
import assert from 'node:assert/strict';
import { PaperWM, enableSettings } from './paperwm.mjs';
import { FakeWorkspace, fakeWindow, fakeSpace } from './fakes.mjs';

const { Tiling } = PaperWM;

before(() => {
    enableSettings();
    // module-level `display` in tiling.js is the global.display stub
    globalThis.display.sort_windows_by_stacking = windows => windows;
    globalThis.display.get_tab_list = () => [];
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
