// Preload for `node --import`: GNOME Shell globals + the stub module loader.
import { register } from 'node:module';
import { stub } from './stub.mjs';

globalThis.__pwStub = stub;

// GNOME Shell's `global` (Shell.Global). Under Node `global` is globalThis, so its
// properties become globals. Module-level code reads several of them at import.
for (const name of ['stage', 'display', 'workspace_manager', 'window_group', 'backend',
    'window_manager', 'workspace', 'compositor', 'context'])
    globalThis[name] ??= stub(`global.${name}`);
Object.assign(globalThis, {
    get_pointer: () => [0, 0, 0],
    get_current_time: () => 0,
    get_window_actors: () => [],
    screen_width: 1920,
    screen_height: 1080,
    _: s => s, // gettext
    imports: stub('imports'), // legacy imports (imports.signals)
});

register('./loader.mjs', import.meta.url);
