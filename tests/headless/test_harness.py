"""Checks of the harness itself: what it reports must be true."""
import unittest

from harness import ShellTestCase


class HarnessTest(ShellTestCase):
    monitors = ((1920, 1200),)

    # GJS logs a critical for a call on a disposed object and returns, it
    # doesn't throw: state.js took the destroyed widget for a live one
    def test_state_reports_disposed_selection(self):
        self.shell.open_window()
        self.shell.wait_settled()
        self.shell.eval('pwm.Tiling.spaces.spaceOfIndex(0).selection.destroy()')
        problems = self.shell.state()['problems']
        self.assertTrue(any('selection widget disposed' in p for p in problems),
                        f'disposed selection not reported: {problems}')

    # unplug() waited for fewer monitors than when that one was plugged:
    # unplugging the first of two hot-plugged monitors timed out
    def test_unplug_out_of_plug_order(self):
        first = self.shell.plug(1280, 800)
        self.shell.plug(1280, 800)
        self.assertEqual(self.shell.eval('Main.layoutManager.monitors.length'), 3)
        first.unplug()
        self.assertEqual(self.shell.eval('Main.layoutManager.monitors.length'), 2)


if __name__ == '__main__':
    unittest.main()
