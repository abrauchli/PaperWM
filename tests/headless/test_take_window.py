"""Taking a window along while navigating (takeWindow): take-window and
move-up/down-workspace. When the navigator closes, the taken windows are
dropped into the space it ends on."""
import unittest

from harness import ShellTestCase


def window(state, wid):
    return next(w for w in state['windows'] if w['id'] == wid)


class TakeWindowTest(ShellTestCase):
    monitors = ((2560, 1440),)

    def assert_dropped(self, state, wid, workspace):
        w = window(state, wid)
        self.assertEqual(w['paperSpaces'], [workspace], 'taken window not tiled after the drop')
        self.assertEqual(w['mutterWorkspace'], workspace)
        self.assertTrue(self.shell.eval(
            f'W({wid}).clone.get_parent() === pwm.Tiling.spaces.spaceOfWindow(W({wid})).cloneContainer'),
            'taken window left at its carry position outside the space')

    # Navigator.destroy() released the take hint before emitting 'destroy', so
    # the drop handler threw on hiding it and never inserted the window.
    def test_move_down_workspace_drops_window_in_space_below(self):
        a = self.shell.open_window()
        self.shell.open_window()
        self.shell.eval(f'Main.activateWindow(W({a}))')
        self.shell.wait_settled()

        self.shell.key('Page_Down', ('Super_L', 'Control_L'))
        state = self.shell.wait_settled()
        self.assertEqual(state['activeWorkspace'], 1)
        self.assert_dropped(state, a, 1)
        self.shell.assert_sane(state)

    def test_take_window_drops_window_back(self):
        a = self.shell.open_window()
        self.shell.open_window()
        self.shell.eval(f'Main.activateWindow(W({a}))')
        self.shell.wait_settled()

        self.shell.key('t', ('Super_L',))
        state = self.shell.wait_settled()
        self.assert_dropped(state, a, 0)
        self.shell.assert_sane(state)


if __name__ == '__main__':
    unittest.main()
