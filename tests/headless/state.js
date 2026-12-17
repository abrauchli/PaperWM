/* global Main */ // evaluated in the shell (Shell.Eval), where these are in scope
// Snapshot of monitors, PaperWM spaces and windows, plus invariant checks.
// Run load.js first. Prints JSON; `problems` is empty when the state is sane.
// Each check below catches a bug that was fixed once.
(() => {
    const T = globalThis.pwm?.Tiling;
    const S = globalThis.pwm?.Scratch;
    if (!T?.spaces)
        return JSON.stringify({ error: 'run load.js first', loadError: globalThis.pwm?.error });

    const rect = r => [r.x, r.y, r.width, r.height];
    const alive = w => !!w.get_compositor_private();
    const name = w => `${w.get_wm_class()}${alive(w) ? '' : '(DEAD)'}`;
    // A call on a disposed object only logs a critical, it doesn't throw.
    // GJS's own toString() (the shell overrides the actors') marks it.
    const disposed = actor => /\((DISPOSED|FINALIZED)\)/.test(
        imports.gi.GObject.Object.prototype.toString.call(actor));
    const problems = [];

    const spaces = [];
    for (const [workspace, space] of T.spaces) {
        const sel = space.selection;
        const selDisposed = disposed(sel);
        const bar = space.windowPositionBar;
        const info = {
            workspace: workspace.index(),
            monitor: space.monitor?.index,
            showing: T.spaces.monitors.get(space.monitor) === space,
            columns: space.map(col => col.map(name)),
            selected: space.selectedWindow ? name(space.selectedWindow) : null,
            animating: !!space._isAnimating,
            selection: selDisposed ? 'DISPOSED' : sel.get_style_class_name(),
            positionBar: !disposed(bar) && !!bar.get_parent(),
            workArea: rect(space.workArea()),
        };
        spaces.push(info);

        if (selDisposed)
            problems.push(`ws${info.workspace}: selection widget disposed (crash on next reparent)`);
        for (const w of space.getWindows()) {
            if (!alive(w)) {
                problems.push(`ws${info.workspace}: dead window ${w.title} still tiled`);
                continue;
            }
            if (w.get_workspace() !== workspace)
                problems.push(`${name(w)}: tiled in ws${info.workspace} but on mutter ws${w.get_workspace()?.index()}`);
            if (S?.isScratchWindow(w))
                problems.push(`${name(w)}: scratch window also tiled in ws${info.workspace}`);
            if (w.is_on_all_workspaces())
                problems.push(`${name(w)}: sticky window tiled in ws${info.workspace}`);
        }
        // Only visible spaces: a hidden one refreshes these when focused
        const fs = info.showing && space.selectedWindow?.fullscreen;
        if (fs && info.positionBar)
            problems.push(`ws${info.workspace}: position bar shown over fullscreen ${name(space.selectedWindow)}`);
        if (fs && !selDisposed && sel.get_style_class_name() !== 'background-clear')
            problems.push(`ws${info.workspace}: selection border shown behind fullscreen ${name(space.selectedWindow)}`);
    }

    const windows = global.get_window_actors().map(actor => {
        const w = actor.meta_window;
        const f = w.get_frame_rect();
        const inSpaces = [...T.spaces].filter(([, s]) => s.indexOf(w) !== -1).map(([ws]) => ws.index());
        const clip = actor.has_clip ? actor.get_clip() : null;
        const info = {
            id: w.get_stable_sequence(),
            window: name(w),
            title: w.title,
            x11: w.get_client_type() === 1,
            mutterWorkspace: w.get_workspace()?.index() ?? null,
            sticky: w.is_on_all_workspaces(),
            monitor: w.get_monitor(),
            paperSpaces: inSpaces,
            frame: rect(f),
            fullscreen: w.fullscreen,
            above: w.is_above(),
            minimized: w.minimized,
            scratch: !!S?.isScratchWindow(w),
            actorVisible: actor.visible,
            cloneShown: !!w.clone?.cloneActor?.visible,
            attachedTo: w._paperwmAttachedTo?.get_stable_sequence() ?? null,
            clip,
        };

        // An attached panel (e.g. the Android emulator's toolbar) hides with its window
        const parent = w._paperwmAttachedTo;
        const parentSpace = parent && T.spaces.spaceOfWindow(parent);
        if (parentSpace && actor.visible && !parentSpace._isAnimating &&
            !parentSpace.visible.includes(parent))
            problems.push(`${info.window}: attached panel shown while its window is out of view`);

        if (inSpaces.length > 1)
            problems.push(`${info.window}: tiled in several spaces ${inSpaces}`);
        if (info.above && !info.fullscreen && !info.scratch && inSpaces.length)
            problems.push(`${info.window}: tiled but always-on-top (stale fullscreen above?)`);
        if (info.fullscreen && clip) {
            // A clip from the windowed frame crops the fullscreen window
            const b = w.get_buffer_rect();
            if (clip[0] > 0 || clip[1] > 0 || clip[0] + clip[2] < b.width || clip[1] + clip[3] < b.height)
                problems.push(`${info.window}: fullscreen but clipped to ${clip}`);
        }
        if (clip && inSpaces.length === 1 && !info.fullscreen) {
            // moveDone clips tiled windows to their space's monitor
            // (Space.applyClipToClone); any other clip is stale and crops the window
            const m = T.spaces.spaceOfIndex(inSpaces[0]).monitor;
            const b = w.get_buffer_rect();
            const want = [m.x - b.x, m.y - b.y, m.width, m.height];
            if (want.some((v, i) => Math.abs(v - clip[i]) > 1))
                problems.push(`${info.window}: stale clip ${clip}, expected ${want}`);
        }
        if (inSpaces.length === 1 && !info.fullscreen && !info.minimized) {
            const space = T.spaces.spaceOfIndex(inSpaces[0]);
            const wa = space.workArea();
            if (f.height > wa.height)
                problems.push(`${info.window}: taller (${f.height}) than its space's work area (${wa.height})`);
        }
        return info;
    });

    return JSON.stringify({
        git: globalThis.pwm.GitVersion?.gitVersion ?? null,
        monitors: Main.layoutManager.monitors.map(m => ({
            index: m.index, rect: rect(m), scale: m.geometry_scale,
        })),
        activeWorkspace: global.workspace_manager.get_active_workspace_index(),
        focus: global.display.focus_window?.get_wm_class() ?? null,
        locked: Main.sessionMode.isLocked,
        spaces,
        windows,
        problems,
    });
})();
