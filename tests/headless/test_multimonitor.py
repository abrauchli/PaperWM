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


class LockUnplugTest(ShellTestCase):
    """State restored by PaperWM after it was disabled for the lock screen."""

    monitors = ((2560, 1440),)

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


if __name__ == '__main__':
    unittest.main()
