/* global Main, W, pwm */ // evaluated in the shell (Shell.Eval), where these are in scope
// Test helpers loaded into the headless shell by harness.py.
//   W(id)                  MetaWindow by stable sequence (or null)
//   pwtest.moveTo(x, y)    stepped pointer motion to stage coordinates
//   pwtest.drag(id, x, y, superDrag)   Super+drag a window's center to (x, y)
//   pwtest.dnd(x0, y0, x1, y1)  press at (x0, y0), move to (x1, y1), release
//   pwtest.key(name, mods) press/release Clutter.KEY_<name> with modifier names
//   pwtest.idle()          true when all queued input has been sent
// Input goes through Clutter virtual devices, i.e. the same path as real devices
// (mutter grab ops, PaperWM's MoveGrab). Actions are queued and sent from GLib
// timeouts so the input thread and the shell process each step.
(() => {
    const Clutter = imports.gi.Clutter;
    const GLib = imports.gi.GLib;

    globalThis.W = id => global.get_window_actors()
        .map(a => a.meta_window)
        .find(w => w.get_stable_sequence() === id) ?? null;

    // Clutter.get_default_backend() on GNOME 45/46, which lack Stage.get_context()
    const seat = (global.stage.get_context?.().get_backend() ??
        Clutter.get_default_backend()).get_default_seat();
    const ptr = seat.create_virtual_device(Clutter.InputDeviceType.POINTER_DEVICE);
    const kbd = seat.create_virtual_device(Clutter.InputDeviceType.KEYBOARD_DEVICE);

    const queue = [];
    let running = false;
    // Where the last queued motion ends (the real pointer lags behind the queue)
    let target = null;

    // An action returning false is retried (every 10 ms, up to 2 s): used to wait
    // until the input thread has caught up (pointer arrived, modifier latched)
    // before the next event, since virtual input is delivered asynchronously.
    // One that never succeeds is recorded in pwtest.error, which the harness
    // checks after every input helper.
    let retries = 0;
    const step = () => {
        const next = queue[0];
        if (!next) {
            running = false;
            return GLib.SOURCE_REMOVE;
        }
        const [action, delay, what] = next;
        if (action() === false) {
            if (retries++ < 200) {
                GLib.timeout_add(GLib.PRIORITY_DEFAULT, 10, step);
                return GLib.SOURCE_REMOVE;
            }
            globalThis.pwtest.error ??= `timed out waiting for ${what ?? 'input'}`;
        }
        retries = 0;
        queue.shift();
        GLib.timeout_add(GLib.PRIORITY_DEFAULT, delay, step);
        return GLib.SOURCE_REMOVE;
    };
    const push = (action, delay = 10, what = undefined) => {
        queue.push([action, delay, what]);
        if (!running) {
            running = true;
            GLib.idle_add(GLib.PRIORITY_DEFAULT, step);
        }
    };

    const keyval = name => {
        const v = Clutter[`KEY_${name}`];
        if (v === undefined)
            throw new Error(`unknown key ${name}`);
        return v;
    };
    const keyEvent = (name, pressed) => push(() => kbd.notify_keyval(0, keyval(name),
        pressed ? Clutter.KeyState.PRESSED : Clutter.KeyState.RELEASED), 20);
    const button = (pressed, b = Clutter.BUTTON_PRIMARY) => push(() => ptr.notify_button(0, b,
        pressed ? Clutter.ButtonState.PRESSED : Clutter.ButtonState.RELEASED), 50);

    const moveTo = (x, y, stepPx = 20) => {
        const [px, py] = target ?? global.get_pointer();
        const n = Math.max(1, Math.ceil(Math.hypot(x - px, y - py) / stepPx));
        for (let i = 1; i <= n; i++) {
            const sx = px + (x - px) * i / n;
            const sy = py + (y - py) * i / n;
            push(() => ptr.notify_absolute_motion(0, sx, sy), 8);
        }
        target = [x, y];
        // wait for the pointer to arrive
        push(() => {
            const [cx, cy] = global.get_pointer();
            return Math.abs(cx - x) <= 1 && Math.abs(cy - y) <= 1;
        }, 20, `the pointer to reach ${x},${y}`);
    };
    const waitMods = (mask, set) => push(() => !!(global.get_pointer()[2] & mask) === set, 20,
        `modifier ${mask} to be ${set ? 'pressed' : 'released'}`);

    // Diagnostics: who opens the overview (tests expect it closed)
    const overviewLog = [];
    const origShow = Main.overview.show;
    Main.overview.show = function (...args) {
        overviewLog.push(new Error().stack.split('\n').slice(1, 8).join(' | '));
        return origShow.apply(this, args);
    };
    const origToggle = Main.overview.toggle;
    Main.overview.toggle = function (...args) {
        overviewLog.push(`toggle: ${new Error().stack.split('\n').slice(1, 8).join(' | ')}`);
        return origToggle.apply(this, args);
    };

    globalThis.pwtest = {
        overviewLog,
        moveTo(x, y) {
            this.error = null;
            moveTo(x, y);
            return true;
        },
        error: null,
        drag(id, x, y, superDrag = true) {
            this.error = null;
            // Press where PaperWM draws the window: its clone. The frame rect
            // can lag behind the clone until the space's moveDone.
            const [cx, cy] = W(id).clone.get_transformed_position();
            const [cw, ch] = W(id).clone.get_transformed_size();
            moveTo(Math.round(cx + cw / 2), Math.round(cy + Math.min(ch / 2, 200)));
            if (superDrag) {
                keyEvent('Super_L', true);
                waitMods(Clutter.ModifierType.MOD4_MASK, true);
            }
            button(true);
            // the press must have started the grab before we move
            let waited = 0;
            push(() => {
                if (pwm.Tiling.inGrab)
                    return true;
                if (++waited < 150)
                    return false;
                const [px, py] = global.get_pointer();
                globalThis.pwtest.error = `press at ${px},${py} started no grab; actor there: ${
                    global.stage.get_actor_at_pos(Clutter.PickMode.REACTIVE, px, py)}, overview ${
                    Main.overview.visible}, focus ${global.display.focus_window?.title}`;
                return true;
            }, 20);
            moveTo(x, y);
            push(() => {}, 100); // let the drop target settle under the pointer
            button(false);
            if (superDrag) {
                keyEvent('Super_L', false);
                waitMods(Clutter.ModifierType.MOD4_MASK, false);
            }
            return true;
        },
        // Plain press, move and release, e.g. GNOME's drag and drop in the overview
        dnd(fromX, fromY, toX, toY) {
            this.error = null;
            moveTo(fromX, fromY);
            button(true);
            moveTo(toX, toY);
            push(() => {}, 100); // let the drop target settle under the pointer
            button(false);
            return true;
        },
        key(name, mods = []) {
            this.error = null;
            mods.forEach(m => keyEvent(m, true));
            keyEvent(name, true);
            keyEvent(name, false);
            mods.slice().reverse().forEach(m => keyEvent(m, false));
            return true;
        },
        idle() {
            return !running && queue.length === 0;
        },
        pointer() {
            return global.get_pointer().slice(0, 2);
        },
    };
    return true;
})();
