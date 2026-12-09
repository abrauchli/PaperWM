import { test } from 'node:test';
import assert from 'node:assert/strict';
import { PaperWM } from './paperwm.mjs';

const parser = () => new PaperWM.AcceleratorParse.AcceleratorParse();

test('modifier masks are combined', () => {
    const p = parser();
    const mask = p.accelerator_mask('<Super><Shift>a');
    assert.equal(mask, p.GDK_SUPER_MASK | p.GDK_SHIFT_MASK);
});

test('modifiers are split from the key', () => {
    const p = parser();
    assert.deepEqual(p.accelerator_mods('<Control><Alt>Delete').sort(), ['<Alt>', '<Control>']);
});
