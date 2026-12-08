import { Extension } from 'resource:///org/gnome/shell/extensions/extension.js';

// Test-only companion extension for tools/headless-test: turns on unsafe mode so the
// harness can drive the private headless shell through org.gnome.Shell.Eval.
// It stays enabled in the unlock-dialog mode (lock simulation) and never turns
// unsafe mode off, so Eval keeps working across simulated locks.
export default class PwTestExtension extends Extension {
    enable() {
        global.context.unsafe_mode = true;
    }

    disable() {}
}
