"""Closing windows from the overview (WindowPreview._deleteAll, patched for #608) and what
PaperWM does when the overview hides."""
import time
import unittest

from harness import EXT_ACTIVE, PAPERWM_UUID, ShellTestCase

# Press the close button of window `id`'s overview preview: call the preview's
# _deleteAll(), which is what the button does.
DELETE_FROM_OVERVIEW = '''(() => {
    const find = a => {
        if (a.metaWindow === W(%d) && typeof a._deleteAll === 'function')
            return a;
        for (const c of a.get_children()) {
            const r = find(c);
            if (r)
                return r;
        }
        return null;
    };
    const preview = find(Main.layoutManager.uiGroup);
    if (!preview)
        return false;
    preview._deleteAll();
    return true;
})()'''


class OverviewCloseTest(ShellTestCase):
    monitors = ((1920, 1200),)

    def close_from_overview(self, wid):
        self.shell.eval('Main.overview.show()')
        self.shell.wait_until('Main.overview.visible && !Main.overview.animationInProgress')
        self.assertTrue(self.shell.eval(DELETE_FROM_OVERVIEW % wid), 'no overview preview found')
        self.shell.eval('Main.overview.hide()')
        self.shell.wait_until('!Main.overview.visible && !Main.overview.animationInProgress')
        return self.shell.wait_settled()

    def test_window_refusing_close_returns_to_tiling(self):
        a = self.shell.open_window(args=('--on-close=ignore',))
        self.shell.open_window()
        state = self.close_from_overview(a)
        self.assertTrue(self.shell.eval(f'W({a}) !== null'), 'window closed after all')
        self.assertFalse(self.shell.eval(f'W({a}).is_on_all_workspaces()'),
                         'window left stuck on all workspaces')
        w = next(w for w in state['windows'] if w['id'] == a)
        self.assertEqual(w['paperSpaces'], [0], 'window not tiled')
        self.shell.assert_sane(state)

    def test_window_minimizing_on_close_retiles_on_unminimize(self):
        a = self.shell.open_window(args=('--on-close=minimize',))
        self.shell.open_window()
        self.close_from_overview(a)
        self.shell.wait_until(f'W({a}).minimized')
        self.shell.eval(f'W({a}).unminimize()')
        state = self.shell.wait_settled()
        self.assertFalse(self.shell.eval(f'W({a}).is_on_all_workspaces()'),
                         'window left stuck on all workspaces')
        w = next(w for w in state['windows'] if w['id'] == a)
        self.assertEqual(w['paperSpaces'], [0], 'unminimized window did not return to the tiling')
        self.shell.assert_sane(state)

    # activating the minimized window from the overview unminimizes it before the
    # overview has hidden: it stayed in the scratch layer
    def test_window_minimizing_on_close_retiles_when_activated_from_overview(self):
        a = self.shell.open_window(args=('--on-close=minimize',))
        self.shell.open_window()
        self.shell.eval('Main.overview.show()')
        self.shell.wait_until('Main.overview.visible && !Main.overview.animationInProgress')
        self.assertTrue(self.shell.eval(DELETE_FROM_OVERVIEW % a), 'no overview preview found')
        self.shell.wait_until(f'W({a}).minimized')
        # what clicking its preview does: activate, then hide the overview
        self.shell.eval(f'Main.activateWindow(W({a}))')
        self.shell.wait_until('!Main.overview.visible && !Main.overview.animationInProgress')
        state = self.shell.wait_settled()
        self.assertFalse(self.shell.eval(f'W({a}).minimized'))
        self.assertFalse(self.shell.eval(f'W({a}).is_on_all_workspaces()'),
                         'window left stuck on all workspaces')
        w = next(w for w in state['windows'] if w['id'] == a)
        self.assertEqual(w['paperSpaces'], [0], 'activated window did not return to the tiling')
        self.shell.assert_sane(state)

    # unstick() puts the window on the active workspace: switching workspaces in
    # the overview moved the survivor there
    def test_window_refusing_close_returns_to_its_workspace(self):
        a = self.shell.open_window(args=('--on-close=ignore',))
        self.shell.open_window()
        self.shell.eval('Main.overview.show()')
        self.shell.wait_until('Main.overview.visible && !Main.overview.animationInProgress')
        self.assertTrue(self.shell.eval(DELETE_FROM_OVERVIEW % a), 'no overview preview found')
        self.shell.eval('global.workspace_manager.get_workspace_by_index(1)'
                        '.activate(global.get_current_time())')
        self.shell.wait_until('global.workspace_manager.get_active_workspace_index() === 1')
        self.shell.eval('Main.overview.hide()')
        self.shell.wait_until('!Main.overview.visible && !Main.overview.animationInProgress')
        state = self.shell.wait_settled()
        self.assertFalse(self.shell.eval(f'W({a}).is_on_all_workspaces()'),
                         'window left stuck on all workspaces')
        w = next(w for w in state['windows'] if w['id'] == a)
        self.assertEqual((w['paperSpaces'], w['mutterWorkspace']), ([0], 0),
                         'window not back in its own workspace')
        self.shell.assert_sane(state)

    # PaperWM disabled (lock screen) while the surviving window waits for the
    # overview to hide: the pending unstick was dropped with the signals
    def test_window_refusing_close_unstuck_when_disabled_in_overview(self):
        a = self.shell.open_window(args=('--on-close=ignore',))
        self.shell.open_window()
        self.shell.eval('Main.overview.show()')
        self.shell.wait_until('Main.overview.visible && !Main.overview.animationInProgress')
        self.assertTrue(self.shell.eval(DELETE_FROM_OVERVIEW % a), 'no overview preview found')
        self.shell.lock()
        self.shell.unlock()
        if self.shell.eval('Main.overview.visible'):
            self.shell.eval('Main.overview.hide()')
        self.shell.wait_until('!Main.overview.visible && !Main.overview.animationInProgress')
        state = self.shell.wait_settled()
        self.assertTrue(self.shell.eval(f'W({a}) !== null'), 'window closed after all')
        self.assertFalse(self.shell.eval(f'W({a}).is_on_all_workspaces()'),
                         'window left stuck on all workspaces')
        w = next(w for w in state['windows'] if w['id'] == a)
        self.assertEqual(w['paperSpaces'], [0], 'window not tiled')
        self.shell.assert_sane(state)


class OverviewHiddenSpaceTest(ShellTestCase):
    """Two monitors: workspace 0 on monitor 0, 1 on monitor 1, the empty workspaces
    after them hidden behind monitor 0's space."""

    def right_overlay_target(self):
        return self.shell.eval('Main.layoutManager.primaryMonitor.clickOverlay.right.target'
                               '?.get_stable_sequence() ?? null')

    # finishing a hidden space's animation reset the click overlays of the monitor
    # it shares with the visible space
    def test_hidden_space_keeps_visible_space_overlays(self):
        a = self.shell.open_window(width=1600)
        b = self.shell.open_window(width=1600)
        self.shell.eval(f'Main.activateWindow(W({a}))')
        self.shell.wait_settled()
        self.assertEqual(self.right_overlay_target(), b, 'no right overlay target to start with')
        self.shell.eval('Main.overview.show()')
        self.shell.wait_until('Main.overview.visible && !Main.overview.animationInProgress')
        self.shell.eval('Main.overview.hide()')
        self.shell.wait_until('!Main.overview.visible && !Main.overview.animationInProgress')
        state = self.shell.wait_settled()
        self.assertEqual(self.right_overlay_target(), b,
                         'visible space lost its right click overlay target')
        self.shell.assert_sane(state)

    def js_errors(self):
        log = (self.shell.root / 'shell.log').read_text(errors='replace')
        return [line for line in log.splitlines() if 'JS ERROR' in line]

    # the spaces finish their overview animation on idle: PaperWM disabled in
    # between (the lock screen hides the overview) left them a destroyed space
    def test_disable_right_after_overview_hides(self):
        self.shell.open_window()
        self.shell.eval('Main.overview.show()')
        self.shell.wait_until('Main.overview.visible && !Main.overview.animationInProgress')
        before = self.js_errors()
        # connected after PaperWM's own handlers: runs after they queued their work
        self.shell.eval('''(() => {
            const id = Main.overview.connect('hidden', () => {
                Main.overview.disconnect(id);
                Main.sessionMode.pushMode('unlock-dialog');
            });
            Main.overview.hide();
            return true;
        })()''')
        self.shell.wait_until("Main.sessionMode.currentMode === 'unlock-dialog'")
        self.shell.wait_until(f"Main.extensionManager.lookup('{PAPERWM_UUID}').state !== {EXT_ACTIVE}")
        time.sleep(1)
        self.assertEqual(self.js_errors()[len(before):], [], 'errors after PaperWM was disabled')
        self.shell.unlock()
        self.shell.assert_sane()


if __name__ == '__main__':
    unittest.main()
