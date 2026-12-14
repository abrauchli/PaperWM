"""Monitor configuration changes (rotation) with PaperWM enabled."""
import time
import unittest

from gi.repository import GLib

from harness import ShellTestCase

STALE_WORK_AREA = 'meta_workspace_get_work_area_for_monitor: assertion'


class MonitorRebuildTest(ShellTestCase):
    monitors = ((1920, 1200),)

    def display_config(self, method, args=None, reply=None):
        return self.shell.bus.call_sync(
            'org.gnome.Mutter.DisplayConfig', '/org/gnome/Mutter/DisplayConfig',
            'org.gnome.Mutter.DisplayConfig', method, args,
            GLib.VariantType(reply) if reply else None, 0, -1, None).unpack()

    def set_transform(self, transform):
        """Apply a transform to every logical monitor, as a sensor rotation does
        (ApplyMonitorsConfig -> rebuild -> notify_monitors_changed)."""
        serial, monitors, logical, _ = self.display_config(
            'GetCurrentState', reply='(ua((ssss)a(siiddada{sv})a{sv})a(iiduba(ssss)a{sv})a{sv})')
        current_mode = {}
        for (connector, *_), modes, _props in monitors:
            current_mode[connector] = next(m[0] for m in modes if m[6].get('is-current'))
        config = [(x, y, scale, transform, primary,
                   [(spec[0], current_mode[spec[0]], {}) for spec in specs])
                  for x, y, scale, _t, primary, specs, _p in logical]
        self.display_config('ApplyMonitorsConfig', GLib.Variant(
            '(uua(iiduba(ssa{sv}))a{sv})', (serial, 1, config, {})))

    def stale_work_area_queries(self):
        return (self.shell.root / 'shell.log').read_text(errors='replace').count(STALE_WORK_AREA)

    # A monitor rebuild emits stage-views-changed on every window actor before
    # mutter drops the workspaces' per-monitor work areas; handling it right
    # away laid out (and moved) windows against stale work areas, which can
    # segfault in meta_workspace_get_onmonitor_region().
    def test_rotation_does_not_lay_out_during_monitor_rebuild(self):
        a = self.shell.open_window()
        self.shell.open_window()
        self.shell.open_window()
        self.shell.eval(f'Main.activateWindow(W({a})); W({a}).make_fullscreen()')
        self.shell.wait_until(f'W({a}).fullscreen')
        self.shell.wait_settled()
        before = self.stale_work_area_queries()
        for i in range(10):
            self.set_transform(2 if i % 2 == 0 else 0)  # 180°, back to normal
            time.sleep(0.5)
        state = self.shell.wait_settled()
        self.assertEqual(self.stale_work_area_queries() - before, 0,
                         'work areas queried while the monitors were being rebuilt')
        self.shell.assert_sane(state)


if __name__ == '__main__':
    unittest.main()
