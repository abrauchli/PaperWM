"""Floating windows that belong to a tiled window: dialogs and attached panels.

One 2560x1440 monitor. A tiled window scrolled out of view is parked at the
screen edge with `stack_margin` (75 px) showing, and only its clone is drawn:
anything Mutter or the app places relative to the real window lands there.
"""
import signal
import unittest

from harness import ShellTestCase


def window(state, wid):
    return next(w for w in state['windows'] if w['id'] == wid)


class FloatingBase(ShellTestCase):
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

    def wait_flush(self, wid, panel):
        """Wait until the app has moved `panel` flush against `wid`'s right edge."""
        self.shell.wait_until(
            f'(() => {{ const f = W({wid}).get_frame_rect(), g = W({panel}).get_frame_rect();'
            f' return Math.abs(g.x - (f.x + f.width)) <= 4; }})()',
            5, msg='the app did not move its panel next to its window')


class FloatingTest(FloatingBase):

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

    # A dialog the user drags flush against a tiled window that has just moved
    # (PaperWM moves tiled windows on every layout change) is not an attached
    # panel: it stayed attached and vanished once that window scrolled away.
    def test_dialog_dragged_next_to_a_window_is_not_attached(self):
        a = self.shell.open_window(width=1200, args=('--dialog',))
        d = self.open_dialog(a)
        state = self.shell.wait_settled()
        ax, _, aw, _ = window(state, a)['frame']
        dx = window(state, d)['frame'][0]
        px, py = self.shell.eval(f'pwtest.pressPoint({d})')
        # as if `a` had just moved, for the whole drag
        self.shell.eval(f'W({a})._paperwmMovedAt = imports.gi.GLib.get_monotonic_time() + 60e6')
        self.shell.drag(d, px + ax + aw - dx, py)
        state = self.shell.wait_settled()
        self.assertLessEqual(abs(window(state, d)['frame'][0] - (ax + aw)), 4,
                             'dialog not dropped flush against its window')
        self.assertIsNone(window(state, d)['attachedTo'], 'dragged dialog attached to a window')

        self.scroll_away(a)
        state = self.shell.wait_settled()
        self.assertTrue(window(state, d)['actorVisible'], 'dragged dialog hidden with its window')
        self.shell.assert_sane(state)

    # The Android emulator's toolbar: a separate always-on-top window the app
    # keeps flush against its main window. With the main window scrolled out of
    # view, it followed it to the parked spot and floated over other windows.
    def test_attached_panel_hidden_while_its_window_is_scrolled_away(self):
        a = self.shell.open_window(x11=True, width=1200, script='companion.py')
        panel = self.shell.find_window(f'{self.shell.title(a)}-panel')
        self.wait_flush(a, panel)
        state = self.shell.wait_settled()
        self.assertTrue(window(state, panel)['actorVisible'], 'panel hidden next to its window')

        self.scroll_away(a)
        self.wait_flush(a, panel)
        state = self.shell.wait_settled()
        self.assertFalse(window(state, panel)['actorVisible'],
                         'panel shown over other windows while its window is scrolled away')
        self.shell.assert_sane(state)

        self.shell.eval(f'Main.activateWindow(W({a}))')
        self.shell.wait_until(f'pwm.Tiling.spaces.spaceOfWindow(W({a})).isFullyVisible(W({a}))', 5)
        self.wait_flush(a, panel)
        state = self.shell.wait_settled()
        self.assertTrue(window(state, panel)['actorVisible'],
                        'panel still hidden after its window came back into view')
        self.shell.assert_sane(state)

    # Disabling PaperWM (the lock screen does) drops the attachment and the
    # handlers' flags of floating windows too, not only of tiled ones.
    def test_disable_drops_attached_panel_tracking(self):
        a = self.shell.open_window(x11=True, width=1200, script='companion.py')
        panel = self.shell.find_window(f'{self.shell.title(a)}-panel')
        self.wait_flush(a, panel)
        # the panel is attached when it follows a move of its window; the
        # window's first placement may not count (Mutter 50.6 maps the panel
        # first), so move the window
        self.scroll_away(a)
        self.wait_flush(a, panel)
        self.assertEqual(window(self.shell.wait_settled(), panel)['attachedTo'], a)

        self.shell.lock()
        flags = ('_paperwmAttachedTo', '_paperwmMovedAt', '_positionHandlerAdded', '_resizeHandlerAdded')
        left = self.shell.eval(f'[W({a}), W({panel})].flatMap(w => {list(flags)}'
                               f'.filter(f => w[f] !== undefined).map(f => `${{w.title}}.${{f}}`))')
        self.assertEqual(left, [], 'flags left after disable')
        self.shell.unlock()
        self.shell.assert_sane()

    # Mutter keeps the panel on screen, so the app cannot put it flush against
    # a window at the right screen edge, nor against one scrolled out of view
    # to the right (parked at that edge). The panel stays attached all the
    # same, and hidden while its window is parked.
    def test_attached_panel_hidden_while_its_window_is_parked_at_the_right_edge(self):
        # the window last in its space: open it first, then move it to the end
        a = self.shell.open_window(x11=True, width=600, script='companion.py')
        panel = self.shell.find_window(f'{self.shell.title(a)}-panel')
        self.wait_flush(a, panel)
        first = self.shell.open_window(width=1400)
        self.shell.open_window(width=1400)
        for _ in range(2):
            self.shell.eval(f'pwm.Tiling.spaces.spaceOfWindow(W({a}))'
                            f'.swap(imports.gi.Meta.MotionDirection.RIGHT, W({a}))')
            self.shell.wait_settled()
        state = self.shell.wait_settled()
        self.assertEqual(window(state, panel)['attachedTo'], a)

        self.shell.eval(f'Main.activateWindow(W({first}))')
        self.shell.wait_until(f'!pwm.Tiling.spaces.spaceOfWindow(W({a})).isVisible(W({a}))', 5,
                              msg='window still in view')
        state = self.shell.wait_settled()
        self.assertGreater(window(state, a)['frame'][0], 2560 / 2, 'window not parked on the right')
        self.assertFalse(window(state, panel)['actorVisible'],
                         'panel shown over other windows while its window is parked on the right')
        self.shell.assert_sane(state)

        self.shell.eval(f'Main.activateWindow(W({a}))')
        self.shell.wait_until(f'pwm.Tiling.spaces.spaceOfWindow(W({a})).isFullyVisible(W({a}))', 5)
        state = self.shell.wait_settled()
        self.assertTrue(window(state, panel)['actorVisible'],
                        'panel still hidden after its window came back into view')
        self.shell.assert_sane(state)

class FloatingOpenLeftTest(FloatingBase):
    """New windows open left of the focused one."""
    settings = {'open-window-position': '1'}

    # A panel the app showed after its window last moved isn't attached yet.
    # If the window's next move parks it at the right edge, Mutter keeps the
    # panel from sitting flush against it: it was never recognized and floated
    # over the other windows.
    def test_panel_first_seen_when_its_window_parks_at_the_right_edge(self):
        a = self.shell.open_window(x11=True, width=600, script='companion.py')
        panel = self.shell.find_window(f'{self.shell.title(a)}-panel')
        self.wait_flush(a, panel)
        # as if the app had shown the panel only now
        self.shell.eval(f'delete W({panel})._paperwmAttachedTo; delete W({a})._paperwmMovedAt')

        # opens left of `a`, too wide to leave it in view: parks it in one move
        self.shell.open_window(width=2500)
        state = self.shell.wait_settled()
        self.assertGreater(window(state, a)['frame'][0], 2560 - 200, 'window not parked on the right')
        self.assertEqual(window(state, panel)['attachedTo'], a, 'panel not attached')
        self.assertFalse(window(state, panel)['actorVisible'],
                         'panel shown over other windows while its window is parked on the right')
        self.shell.assert_sane(state)

if __name__ == '__main__':
    unittest.main()
