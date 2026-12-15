"""Multi-monitor regression scenarios.

Every test runs in its own private headless gnome-shell (harness.Shell) with two
virtual monitors unless stated otherwise: monitor 0 2560x1440 at x=0 (workspace
0), monitor 1 1920x1200 at x=2560 (workspace 1). Each test ends with
`assert_sane()`: the invariant checks in state.js.
"""
import unittest

from harness import ShellTestCase


class MultiMonitorTest(ShellTestCase):

    def space_of_monitor(self, state, monitor):
        return next(s for s in state['spaces'] if s['monitor'] == monitor and s['showing'])

    def drag_to_monitor(self, wid, monitor):
        m = self.shell.monitor(monitor)['rect']
        self.shell.drag(wid, m[0] + m[2] // 2, m[1] + m[3] // 2)
        return self.shell.wait_settled()

    def assert_on_monitor_space(self, state, wid, monitor):
        w = next(w for w in state['windows'] if w['id'] == wid)
        space = self.space_of_monitor(state, monitor)
        self.assertEqual(w['paperSpaces'], [space['workspace']],
                         f'{w["window"]} not tiled in monitor {monitor}\'s space')
        self.assertEqual(w['mutterWorkspace'], space['workspace'],
                         f'{w["window"]} tiled in ws{space["workspace"]} but on mutter '
                         f'ws{w["mutterWorkspace"]}')
        return w, space

    def show_overview(self, show=True):
        self.shell.eval(f'Main.overview.{"show" if show else "hide"}()')
        self.shell.wait_until(f'{"" if show else "!"}Main.overview.visible && '
                              '!Main.overview.animationInProgress')

    def overview_center(self, test):
        """Center of the first mapped overview actor for which JS `test(a)` holds."""
        return self.shell.eval(f'''(() => {{
            const test = {test};
            const find = a => a.mapped && test(a) ? a
                : a.get_children().reduce((r, c) => r ?? find(c), null);
            const a = find(Main.layoutManager.overviewGroup);
            const [x, y] = a.get_transformed_position(), [w, h] = a.get_transformed_size();
            return [Math.round(x + w / 2), Math.round(y + h / 2)];
        }})()''')

    def overview_drop(self, wid, to):
        frm = self.overview_center(
            f'a => a.constructor.name === "WindowPreview" && a.metaWindow === W({wid})')
        self.shell.dnd(*frm, *to)
        self.shell.wait_settled()

    # overview drag and drop of a tiled window onto another monitor's workspace view
    def test_overview_drop_on_other_monitor_moves_window(self):
        a = self.shell.open_window()
        self.shell.open_window()
        self.shell.wait_settled()
        self.show_overview()
        m1 = self.shell.monitor(1)['rect']
        self.overview_drop(a, (m1[0] + m1[2] // 2, m1[1] + m1[3] // 2))
        self.assertEqual(self.shell.eval('global.workspace_manager.get_active_workspace_index()'),
                         0, 'the drop switched the active workspace')
        self.show_overview(False)
        state = self.shell.wait_settled()
        w, _ = self.assert_on_monitor_space(state, a, 1)
        self.assertGreaterEqual(w['frame'][0], m1[0], 'window not on monitor 1')
        self.shell.assert_sane(state)

    # ... leaving nothing behind that moves it again later: GNOME's drop code
    # changes the workspace when the window enters the target monitor, and a
    # handler left waiting for that fires on the next move there
    def test_overview_drop_leaves_no_pending_workspace_change(self):
        a = self.shell.open_window()
        self.shell.open_window()
        self.shell.wait_settled()
        self.show_overview()
        m1 = self.shell.monitor(1)['rect']
        self.overview_drop(a, (m1[0] + m1[2] // 2, m1[1] + m1[3] // 2))
        self.show_overview(False)
        self.shell.wait_settled()
        self.drag_to_monitor(a, 0)
        state = self.drag_to_monitor(a, 1)
        self.assert_on_monitor_space(state, a, 1)
        self.shell.assert_sane(state)

    # ... also one scrolled off its own monitor's edge, which mutter counts as
    # on the monitor it overlaps most
    def test_overview_drop_of_window_scrolled_onto_other_monitor_moves_it(self):
        a, b, _ = (self.shell.open_window(width=1400) for _ in range(3))
        self.shell.wait_settled()
        self.shell.eval(f'W({a}).activate(global.get_current_time())')
        self.shell.wait_settled()
        self.assertEqual(self.shell.eval(f'W({b}).get_monitor()'), 1,
                         'setup: window not scrolled over monitor 1')
        self.show_overview()
        m1 = self.shell.monitor(1)['rect']
        self.overview_drop(b, (m1[0] + m1[2] // 2, m1[1] + m1[3] // 2))
        self.show_overview(False)
        state = self.shell.wait_settled()
        self.assert_on_monitor_space(state, b, 1)
        self.shell.assert_sane(state)

    # ... and onto another monitor's thumbnail of a workspace no monitor shows
    def test_overview_drop_on_other_monitors_thumbnail_moves_window(self):
        a = self.shell.open_window()
        self.shell.open_window()
        self.shell.wait_settled()
        self.show_overview()
        self.overview_drop(a, self.overview_center(
            'a => a.constructor.name === "WorkspaceThumbnail" && a.monitorIndex === 1 && '
            'a.metaWorkspace.index() === 2'))
        self.show_overview(False)
        state = self.shell.wait_settled()
        w = next(w for w in state['windows'] if w['id'] == a)
        self.assertEqual((w['paperSpaces'], w['mutterWorkspace']), ([2], 2),
                         'window not moved to workspace 2')
        self.assertFalse(self.shell.eval(f'Object.hasOwn(W({a}), "get_monitor")'),
                         'get_monitor still shadowed')
        self.shell.assert_sane(state)

    # grab.js drop onto a space already showing on another monitor
    def test_drag_to_visible_space_moves_workspace(self):
        a = self.shell.open_window()
        state = self.drag_to_monitor(a, 1)
        w, space = self.assert_on_monitor_space(state, a, 1)
        # sized to monitor 1's work area, not monitor 0's
        wa = space['workArea']
        self.assertLessEqual(w['frame'][3], wa[3])
        self.assertGreater(w['frame'][3], wa[3] - 100)
        self.shell.assert_sane(state)

    # The window menu's "Move to Monitor Right" calls move_to_monitor(): the
    # tiled window used to snap straight back (Space's position-changed guard)
    def test_move_to_monitor_moves_tiled_window(self):
        a = self.shell.open_window()
        self.shell.wait_settled()
        self.shell.eval(f'W({a}).move_to_monitor(1)')
        state = self.shell.wait_settled()
        w, space = self.assert_on_monitor_space(state, a, 1)
        m1 = self.shell.monitor(1)['rect']
        self.assertGreaterEqual(w['frame'][0], m1[0], 'window not on monitor 1')
        self.shell.assert_sane(state)

    # An overview drop onto another monitor also calls move_to_monitor()
    # (Main.moveWindowToMonitorAndWorkspace): the Move to Monitor override must
    # leave it alone, not activate the other monitor's space mid-overview
    def test_overview_drop_to_other_monitor_does_not_switch_workspace(self):
        a = self.shell.open_window()
        self.shell.open_window()
        self.shell.wait_settled()
        self.shell.eval('Main.overview.show()')
        self.shell.wait_until('Main.overview.visible && !Main.overview.animationInProgress')
        self.shell.eval(f'Main.moveWindowToMonitorAndWorkspace(W({a}), 1, 2)')
        self.shell.wait_settled()
        self.assertEqual(self.shell.eval('global.workspace_manager.get_active_workspace_index()'),
                         0, 'overview drop switched the active workspace')
        self.shell.eval('Main.overview.hide()')
        self.shell.wait_until('!Main.overview.visible && !Main.overview.animationInProgress')
        state = self.shell.wait_settled()
        self.assertEqual(self.space_of_monitor(state, 1)['workspace'], 1,
                         'overview drop changed the space monitor 1 shows')
        self.shell.assert_sane(state)

    # clip, selection, position bar and position watcher with fullscreen (X11 path)
    def test_fullscreen_x11_on_second_monitor(self):
        a = self.shell.open_window(x11=True)
        self.drag_to_monitor(a, 1)
        m1 = self.shell.monitor(1)['rect']
        for _ in range(2):  # fullscreen, window it, fullscreen again
            self.shell.eval(f'W({a}).make_fullscreen()')
            state = self.shell.wait_settled()
            w, space = self.assert_on_monitor_space(state, a, 1)
            self.assertTrue(w['fullscreen'])
            self.assertEqual(w['frame'], m1, 'fullscreen frame not the monitor rect')
            self.assertFalse(space['positionBar'], 'position bar shown over fullscreen window')
            self.assertEqual(space['selection'], 'background-clear')
            self.shell.assert_sane(state)

            self.shell.eval(f'W({a}).unmake_fullscreen()')
            state = self.shell.wait_settled()
            w, _ = self.assert_on_monitor_space(state, a, 1)
            self.assertFalse(w['fullscreen'])
            self.shell.assert_sane(state)  # includes the stale-clip check

    # remove_handler must not re-enable the position bar over a fullscreen window
    def test_position_bar_stays_hidden_when_sibling_closes(self):
        a = self.shell.open_window()
        b = self.shell.open_window()
        self.drag_to_monitor(b, 1)
        self.drag_to_monitor(a, 1)
        self.shell.eval(f'Main.activateWindow(W({a})); W({a}).make_fullscreen()')
        state = self.shell.wait_settled()
        _, space = self.assert_on_monitor_space(state, a, 1)
        self.assertFalse(space['positionBar'])
        self.shell.close_window(b)
        state = self.shell.wait_settled()
        _, space = self.assert_on_monitor_space(state, a, 1)
        self.assertFalse(space['positionBar'], 'position bar came back over the fullscreen window')
        self.shell.assert_sane(state)

    # the crash case: close a window on the other monitor, then drag
    def test_close_then_drag(self):
        a = self.shell.open_window()
        b = self.shell.open_window()
        self.drag_to_monitor(a, 1)
        self.shell.close_window(a)
        self.shell.assert_sane(self.shell.wait_settled())
        state = self.drag_to_monitor(b, 1)  # reparents monitor 1's selection widget
        self.assert_on_monitor_space(state, b, 1)
        self.shell.assert_sane(state)
        state = self.drag_to_monitor(b, 0)
        self.assert_on_monitor_space(state, b, 0)
        self.shell.assert_sane(state)

    def stuck_spaces(self):
        """Spaces on a monitor left in an animation (startAnimate without moveDone):
        clips removed and their background tracked as chrome."""
        return self.shell.eval('''[...pwm.Tiling.spaces.monitors.values()]
            .filter(s => s._isAnimating ||
                Main.layoutManager._trackedActors.some(a => a.actor === s.background))
            .map(s => s.workspace.index())''')

    # closing the overview only finished the active space's animation
    def test_overview_finishes_every_monitor(self):
        self.shell.open_window()
        b = self.shell.open_window()
        self.drag_to_monitor(b, 1)
        self.shell.eval('Main.overview.show()')
        self.shell.wait_until('Main.overview.visible && !Main.overview.animationInProgress')
        self.shell.eval('Main.overview.hide()')
        self.shell.wait_until('!Main.overview.visible && !Main.overview.animationInProgress')
        state = self.shell.wait_settled()
        self.assertEqual(self.stuck_spaces(), [], 'spaces left animating after the overview')
        self.shell.assert_sane(state)

    # the pointer moved to another monitor in the overview: hiding activates
    # that monitor's space, and the previously active one must still finish
    def test_overview_finishes_active_space_when_pointer_moved(self):
        self.shell.open_window()
        b = self.shell.open_window()
        self.drag_to_monitor(b, 1)
        m0 = self.shell.monitor(0)['rect']
        self.shell.pointer_to(m0[0] + m0[2] // 2, m0[1] + m0[3] // 2)
        self.shell.wait_settled()
        self.assertEqual(self.shell.eval('global.workspace_manager.get_active_workspace_index()'), 0)
        self.shell.eval('Main.overview.show()')
        self.shell.wait_until('Main.overview.visible && !Main.overview.animationInProgress')
        m1 = self.shell.monitor(1)['rect']
        self.shell.pointer_to(m1[0] + m1[2] // 2, m1[1] + m1[3] // 2)
        self.shell.eval('Main.overview.hide()')
        self.shell.wait_until('!Main.overview.visible && !Main.overview.animationInProgress')
        state = self.shell.wait_settled()
        self.assertEqual(self.stuck_spaces(), [], 'spaces left animating after the overview')
        self.shell.assert_sane(state)

    # safety nets for a window dropped on another monitor: build the stale state the old drop produced (tiled in
    # monitor 1's space, still on workspace 0) and check what happens next.
    def make_mismatch(self, wid):
        self.shell.eval(f"""(() => {{
            const w = W({wid});
            const from = pwm.Tiling.spaces.spaceOfIndex(0);
            const to = pwm.Tiling.spaces.spaceOfIndex(1);
            from.removeWindow(w);
            to.addWindow(w, to.length);
            to.selectedWindow = w;
            to.layout();
            return true;
        }})()""")
        state = self.shell.wait_settled()
        w = next(w for w in state['windows'] if w['id'] == wid)
        self.assertEqual((w['paperSpaces'], w['mutterWorkspace']), ([1], 0),
                         'failed to construct the mismatch')
        return state

    def test_safety_net_resize_uses_tiling_space(self):
        a = self.shell.open_window()
        self.shell.open_window()  # keep workspace 0 non-empty
        self.make_mismatch(a)
        # a client-side resize must be laid out by the space tiling the window
        self.shell.eval(f'(() => {{ const f = W({a}).get_frame_rect(); '
                        f'W({a}).move_resize_frame(true, f.x, f.y, f.width, 300); return true; }})()')
        state = self.shell.wait_settled()
        w = next(w for w in state['windows'] if w['id'] == a)
        wa = self.space_of_monitor(state, 1)['workArea']
        self.assertGreater(w['frame'][3], wa[3] - 100, 'resize not re-laid out by its tiling space')
        self.assertLessEqual(w['frame'][3], wa[3])

    def test_safety_net_close_removes_from_tiling_space(self):
        a = self.shell.open_window()
        b = self.shell.open_window()
        self.make_mismatch(a)
        self.shell.close_window(a)
        state = self.shell.wait_settled()
        space = self.space_of_monitor(state, 1)
        self.assertEqual(space['columns'], [], 'dead window left in the tiling space')
        self.assertNotEqual(space['selection'], 'DISPOSED')
        # this reparents monitor 1's selection widget: crashed before the fix
        state = self.drag_to_monitor(b, 1)
        self.assert_on_monitor_space(state, b, 1)
        self.shell.assert_sane(state)


class LockUnplugTest(ShellTestCase):
    """State restored by PaperWM after it was disabled for the lock screen."""

    monitors = ((2560, 1440),)  # monitor 1 is hot-plugged (and unplugged) per test

    def test_unplug_fullscreen_window_while_locked(self):
        vmon = self.shell.plug(1920, 1200)
        a = self.shell.open_window()
        m1 = self.shell.monitor(1)['rect']
        self.shell.drag(a, m1[0] + m1[2] // 2, m1[1] + m1[3] // 2)
        self.shell.eval(f'Main.activateWindow(W({a})); W({a}).make_fullscreen()')
        self.shell.wait_until(f'W({a}).fullscreen && W({a}).is_above()')
        self.shell.lock()
        vmon.unplug()
        self.shell.eval(f'W({a}).unmake_fullscreen()')  # e.g. the app leaves fullscreen
        self.shell.unlock()
        state = self.shell.wait_settled()
        w = next(w for w in state['windows'] if w['id'] == a)
        self.assertFalse(w['scratch'], 'window became a scratch window')
        self.assertFalse(w['above'], 'stale fullscreen always-on-top survived')
        self.assertEqual(len(w['paperSpaces']), 1, 'window not tiled')
        self.assertEqual(w['mutterWorkspace'], w['paperSpaces'][0])
        self.shell.assert_sane(state)

    def test_minimized_while_locked_retiles_on_unminimize(self):
        a = self.shell.open_window()
        self.shell.open_window()
        self.shell.lock()
        self.shell.eval(f'W({a}).minimize()')
        self.shell.unlock()
        self.shell.wait_settled()
        self.assertTrue(self.shell.eval(f'W({a})._tiled_on_minimize === true'))
        self.shell.eval(f'W({a}).unminimize()')
        state = self.shell.wait_settled()
        w = next(w for w in state['windows'] if w['id'] == a)
        self.assertEqual(w['paperSpaces'], [0], 'unminimized window did not return to the tiling')
        self.shell.assert_sane(state)

    def test_moved_to_other_workspace_while_locked(self):
        a = self.shell.open_window()
        self.shell.open_window()
        self.shell.lock()
        self.shell.eval(f'W({a}).change_workspace_by_index(1, false)')
        self.shell.unlock()
        state = self.shell.wait_settled()
        w = next(w for w in state['windows'] if w['id'] == a)
        self.assertEqual(w['paperSpaces'], [1], 'restored into its old space')
        self.assertEqual(w['mutterWorkspace'], 1)
        self.shell.assert_sane(state)

    def test_user_above_survives_lock(self):
        a = self.shell.open_window()
        # a scratch window is PaperWM's "always on top" for users
        self.shell.eval(f'pwm.Scratch.makeScratch(W({a}))')
        self.shell.wait_until(f'W({a}).is_above()')
        self.shell.lock()
        self.shell.unlock()
        state = self.shell.wait_settled()
        w = next(w for w in state['windows'] if w['id'] == a)
        self.assertTrue(w['above'])
        self.assertTrue(w['scratch'])
        self.assertEqual(w['paperSpaces'], [])
        self.shell.assert_sane(state)

    # a fullscreen window moved to the scratch layer: the scratch layer, not the
    # fullscreen handling, owns its always-on-top from then on
    def test_fullscreen_scratch_survives_lock(self):
        a = self.shell.open_window()
        self.shell.open_window()
        self.shell.eval(f'Main.activateWindow(W({a})); W({a}).make_fullscreen()')
        self.shell.wait_until(f'W({a}).fullscreen && W({a}).is_above()')
        self.shell.eval(f'pwm.Scratch.makeScratch(W({a}))')
        self.shell.wait_until(f'W({a}).is_on_all_workspaces()')
        self.shell.lock()
        self.shell.unlock()
        state = self.shell.wait_settled()
        w = next(w for w in state['windows'] if w['id'] == a)
        self.assertTrue(w['above'], 'scratch window lost its always-on-top')
        self.assertTrue(w['scratch'], 'not restored as a scratch window')
        self.assertEqual(w['paperSpaces'], [])
        self.shell.assert_sane(state)

        # leaving fullscreen must not drop the scratch layer's always-on-top
        self.shell.eval(f'W({a}).unmake_fullscreen()')
        state = self.shell.wait_settled()
        w = next(w for w in state['windows'] if w['id'] == a)
        self.assertFalse(w['fullscreen'])
        self.assertTrue(w['above'], 'unfullscreen dropped the scratch window\'s always-on-top')
        self.assertTrue(w['scratch'])
        self.shell.assert_sane(state)

    def minimize_moved_while_locked(self, src, dst):
        """Tile a window on workspace `src`, then, while locked, move it to `dst`
        and minimize it. Unminimizing it must return it to the tiling."""
        a = self.shell.open_window()
        self.shell.open_window()  # keeps both workspaces populated
        self.shell.open_window()
        others = [w for w in self.shell.state()['windows'] if w['id'] != a]
        for wid, ws in ((a, src), (others[0]['id'], src), (others[1]['id'], dst)):
            self.shell.eval(f'W({wid}).change_workspace_by_index({ws}, false)')
        state = self.shell.wait_settled()
        w = next(w for w in state['windows'] if w['id'] == a)
        self.assertEqual(w['paperSpaces'], [src], 'failed to tile the window on its workspace')
        self.shell.lock()
        self.shell.eval(f'W({a}).change_workspace_by_index({dst}, false); W({a}).minimize()')
        self.shell.unlock()
        self.shell.wait_settled()
        self.assertTrue(self.shell.eval(f'W({a})._tiled_on_minimize === true'),
                        'minimized tiled window not marked to return to the tiling')
        self.shell.eval(f'W({a}).unminimize()')
        state = self.shell.wait_settled()
        w = next(w for w in state['windows'] if w['id'] == a)
        self.assertFalse(w['scratch'], 'unminimized window stayed a scratch window')
        self.assertEqual(len(w['paperSpaces']), 1, 'unminimized window did not return to the tiling')
        self.assertEqual(w['mutterWorkspace'], w['paperSpaces'][0])
        self.shell.assert_sane(state)

    # restore order: the destination's space is restored before the source's
    def test_minimized_moved_to_earlier_workspace_while_locked(self):
        self.minimize_moved_while_locked(1, 0)

    def test_minimized_moved_to_later_workspace_while_locked(self):
        self.minimize_moved_while_locked(0, 1)


class DynamicWorkspacesTest(ShellTestCase):
    """Multi-monitor scenarios that need dynamic workspaces."""

    mutter = {'dynamic-workspaces': 'true'}
    show_overview = MultiMonitorTest.show_overview
    overview_center = MultiMonitorTest.overview_center
    overview_drop = MultiMonitorTest.overview_drop

    # overview drag and drop of a tiled window between two of another monitor's
    # thumbnails (only offered with dynamic workspaces), into a new workspace
    def test_overview_drop_between_other_monitors_thumbnails_moves_window(self):
        a = self.shell.open_window()
        self.shell.open_window()
        b = self.shell.open_window()  # on workspace 2, to tell the gap from thumbnail 2
        self.shell.eval(f'W({b}).change_workspace_by_index(2, false)')
        self.shell.wait_settled()
        self.show_overview()
        thumb = ('a => a.constructor.name === "WorkspaceThumbnail" && a.monitorIndex === 1 && '
                 'a.metaWorkspace.index() === {}')
        (x1, y), (x2, _) = (self.overview_center(thumb.format(i)) for i in (1, 2))
        self.overview_drop(a, ((x1 + x2) // 2, y))
        self.show_overview(False)
        state = self.shell.wait_settled()
        ws = {w['id']: (w['paperSpaces'], w['mutterWorkspace']) for w in state['windows']}
        self.assertEqual(ws[b], ([3], 3), 'no workspace inserted before workspace 2')
        self.assertEqual(ws[a], ([2], 2), 'window not moved to the new workspace 2')
        self.assertFalse(self.shell.eval(f'Object.hasOwn(W({a}), "get_monitor")'),
                         'get_monitor still shadowed')
        self.shell.assert_sane(state)

if __name__ == '__main__':
    unittest.main()
