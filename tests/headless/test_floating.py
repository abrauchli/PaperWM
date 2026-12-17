"""Floating windows that belong to a tiled window.

One 2560x1440 monitor. A tiled window scrolled out of view is parked at the
screen edge with `stack_margin` (75 px) showing, and only its clone is drawn:
anything Mutter or the app places relative to the real window lands there.
"""
import signal
import unittest

from harness import ShellTestCase


def window(state, wid):
    return next(w for w in state['windows'] if w['id'] == wid)


class FloatingTest(ShellTestCase):
    monitors = ((2560, 1440),)

    def work_area(self):
        return self.shell.eval('(r => [r.x, r.y, r.width, r.height])'
                               '(Main.layoutManager.getWorkAreaForMonitor(0))')

    def is_visible(self, wid):
        return self.shell.eval(f'pwm.Tiling.spaces.spaceOfWindow(W({wid})).isVisible(W({wid}))')

    def scroll_away(self, wid):
        """Open wide windows next to `wid` until it is out of view."""
        for _ in range(4):
            if not self.is_visible(wid):
                return
            self.shell.open_window(width=1400)
        self.assertFalse(self.is_visible(wid), 'window still in view')

    def assert_inside(self, frame, area, what):
        x, y, w, h = frame
        ax, ay, aw, ah = area
        self.assertTrue(ax <= x and ay <= y and x + w <= ax + aw and y + h <= ay + ah,
                        f'{what} {frame} not inside the work area {area}')

    def open_dialog(self, wid):
        self.shell.client_of[wid].send_signal(signal.SIGUSR1)
        return self.shell.find_window(f'{self.shell.title(wid)}-dialog')

    # Dialogs that Mutter placed on screen keep their place, and stay shown
    # when their window scrolls away (they do not move with it).
    def test_dialog_of_visible_window_stays_over_it(self):
        a = self.shell.open_window(width=1200, args=('--dialog',))
        state = self.shell.wait_settled()
        parent = window(state, a)['frame']
        d = self.open_dialog(a)
        state = self.shell.wait_settled()
        frame = window(state, d)['frame']
        self.assert_inside(frame, self.work_area(), 'dialog')
        center = frame[0] + frame[2] / 2
        self.assertTrue(parent[0] <= center <= parent[0] + parent[2],
                        f'dialog {frame} not over its window {parent}')

        self.scroll_away(a)
        state = self.shell.wait_settled()
        self.assertTrue(window(state, d)['actorVisible'], 'dialog hidden with its window')
        self.shell.assert_sane(state)

    # A password prompt of no window (gnome-ssh-askpass for `sudo -A`) that
    # opened on the lock screen, while PaperWM was disabled: after unlocking,
    # the next tiled window raised covered it for good.
    def test_dialog_opened_while_locked_stays_above_the_tiling(self):
        a = self.shell.open_window(width=1200)
        self.shell.lock()
        d = self.shell.open_window(args=('--modal',), tiled=False)
        self.assertEqual(self.shell.eval(f'W({d}).window_type'),
                         self.shell.eval('imports.gi.Meta.WindowType.MODAL_DIALOG'),
                         'the client did not open a modal dialog')
        self.shell.unlock()
        self.shell.eval(f'Main.activateWindow(W({a}))')
        state = self.shell.wait_settled()
        self.assertTrue(window(state, d)['above'], 'dialog not kept above the tiling')
        stacked = self.shell.eval(
            f'global.display.sort_windows_by_stacking([W({a}), W({d})])'
            f'.map(w => w.get_stable_sequence())')
        self.assertEqual(stacked, [a, d], 'dialog stacked below a tiled window')
        self.shell.assert_sane(state)

    # Same, but the prompt is on all workspaces: it is not floated, so it
    # must not be made always-on-top either (the next workspace's space would
    # take it for a scratch window).
    def test_sticky_dialog_opened_while_locked_does_not_become_scratch(self):
        self.shell.open_window(width=1200)
        self.shell.lock()
        d = self.shell.open_window(args=('--modal',), tiled=False)
        self.shell.eval(f'W({d}).stick()')
        self.shell.unlock()
        state = self.shell.wait_settled()
        self.assertGreater(self.shell.eval('global.workspace_manager.get_n_workspaces()'), 1)
        self.assertTrue(window(state, d)['sticky'])
        self.assertFalse(window(state, d)['scratch'], 'sticky dialog made a scratch window')
        self.assertFalse(window(state, d)['above'], 'sticky dialog made always-on-top')
        self.shell.assert_sane(state)

    # Mutter keeps a transient dialog above its parent: one opened while
    # locked is left as it is, and stays out of the scratch layer after the
    # next lock and unlock.
    def test_transient_dialog_opened_while_locked_is_left_alone(self):
        a = self.shell.open_window(width=1200, args=('--dialog',))
        self.shell.lock()
        self.shell.client_of[a].send_signal(signal.SIGUSR1)
        d = self.shell.find_window(f'{self.shell.title(a)}-dialog')
        self.shell.unlock()
        state = self.shell.wait_settled()
        self.assertFalse(window(state, d)['above'], 'transient dialog made always-on-top')
        self.shell.lock()
        self.shell.unlock()
        state = self.shell.wait_settled()
        self.assertFalse(window(state, d)['scratch'], 'transient dialog made a scratch window')
        stacked = self.shell.eval(
            f'global.display.sort_windows_by_stacking([W({a}), W({d})])'
            f'.map(w => w.get_stable_sequence())')
        self.assertEqual(stacked, [a, d], 'transient dialog stacked below its window')
        self.shell.assert_sane(state)


if __name__ == '__main__':
    unittest.main()
