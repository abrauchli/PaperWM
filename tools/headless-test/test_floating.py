"""Floating windows that belong to a tiled window: dialogs.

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

    # A dialog of a tiled window scrolled out of view (Transmission's torrent
    # options after a magnet link): Mutter centered it on the parked frame, so
    # it opened half off-screen.
    def test_dialog_of_scrolled_away_window_opens_on_screen(self):
        a = self.shell.open_window(width=1200, args=('--dialog',))
        self.scroll_away(a)
        d = self.open_dialog(a)
        state = self.shell.wait_settled()
        self.assert_inside(window(state, d)['frame'], self.work_area(), 'dialog')
        self.shell.assert_sane(state)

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


if __name__ == '__main__':
    unittest.main()
