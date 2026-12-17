"""Headless GNOME Shell test harness for PaperWM.

Each `Shell` is a private gnome-shell (`--headless`, virtual monitors) on its own
session *and* system D-Bus, with private XDG dirs and the keyfile GSettings
backend. Nothing reaches the user's desktop session: every child gets a
whitelisted environment (no inherited DISPLAY, WAYLAND_DISPLAY, XAUTHORITY,
DBUS_*), the harness only ever talks to the bus address it created, and it checks
that `org.gnome.Shell` on that bus belongs to its own gnome-shell child.

The shell is driven through org.gnome.Shell.Eval (unsafe mode is switched on by
the companion extension `pwtest@local`). PaperWM state is inspected with
load.js and state.js (which also work in a live session through Looking Glass).
"""

import base64
import json
import os
import shutil
import signal
import subprocess
import tempfile
import time
import unittest
import uuid
from pathlib import Path

import gi
from gi.repository import Gio, GLib

HERE = Path(__file__).resolve().parent
REPO = HERE.parent.parent
PAPERWM_UUID = 'paperwm@paperwm.github.com'
EXT_ACTIVE, EXT_INACTIVE = 1, 2  # ExtensionState in GNOME 45+

# Extension under test: the repo by default; a worktree of another commit via env.
EXTENSION_DIR = Path(os.environ.get('PWTEST_EXTENSION_DIR', REPO)).resolve()
KEEP_FAILED = os.environ.get('PWTEST_KEEP_FAILED') == '1'


class ShellCrashed(AssertionError):
    pass


class EvalError(AssertionError):
    pass


def _base_env(root):
    """Whitelisted environment for everything the harness starts."""
    real_runtime = os.environ.get('XDG_RUNTIME_DIR', f'/run/user/{os.getuid()}')
    env = {
        'PATH': os.environ.get('PATH', '/usr/bin:/bin'),
        'HOME': str(root / 'home'),
        'USER': os.environ.get('USER', 'pwtest'),
        'LANG': 'C.UTF-8',
        'XDG_DATA_HOME': str(root / 'data'),
        'XDG_CONFIG_HOME': str(root / 'config'),
        'XDG_CACHE_HOME': str(root / 'cache'),
        'XDG_STATE_HOME': str(root / 'state'),
        'XDG_RUNTIME_DIR': str(root / 'runtime'),
        'XDG_DATA_DIRS': '/usr/local/share:/usr/share',
        'GSETTINGS_BACKEND': 'keyfile',
        'NO_AT_BRIDGE': '1',
        'GTK_A11Y': 'none',
        # The shell's ScreenCast (virtual monitor plug/unplug) needs a PipeWire
        # daemon; use the user's (or CI's) one through its socket directory.
        'PIPEWIRE_RUNTIME_DIR': os.environ.get('PIPEWIRE_RUNTIME_DIR', real_runtime),
        # Marks every process of this run, for leak-proof teardown.
        'PWTEST_ROOT': str(root),
    }
    return env


def _gvariant_str(v):
    return GLib.Variant('s', v).print_(False)


class Shell:
    """A private headless gnome-shell running PaperWM.

    monitors: list of (width, height) static virtual monitors (left to right).
    settings: extra PaperWM GSettings {key: GVariant-text} on top of test defaults.
    mutter: the same for org.gnome.mutter.
    """

    def __init__(self, monitors=((2560, 1440), (1920, 1200)), settings=None, mutter=None):
        self.monitors = monitors
        self.settings = dict(settings or {})
        self.mutter = dict(mutter or {})
        self.procs = []
        self.clients = []
        self.client_of = {}
        self.vmons = []
        self.failed = False

    # ---------------------------------------------------------------- lifecycle

    def __enter__(self):
        self.root = Path(tempfile.mkdtemp(prefix='pwtest-', dir=os.environ.get('PWTEST_TMP')))
        for d in ('home', 'data/gnome-shell/extensions', 'config/glib-2.0/settings',
                  'cache', 'state', 'runtime'):
            (self.root / d).mkdir(parents=True)
        (self.root / 'runtime').chmod(0o700)
        ext = self.root / 'data/gnome-shell/extensions'
        (ext / PAPERWM_UUID).symlink_to(EXTENSION_DIR)
        shutil.copytree(HERE / 'pwtest@local', ext / 'pwtest@local')
        self._write_settings()
        self.env = _base_env(self.root)
        try:
            self._start()
        except BaseException:
            self.failed = True
            self.__exit__(None, None, None)
            raise
        return self

    def __exit__(self, exc_type, exc, tb):
        if exc_type is not None:
            self.failed = True
        for v in self.vmons:
            v.unplug(wait=False)
        self._kill_all()
        if self.failed:
            print(f'\n--- gnome-shell log tail ({self.root}/shell.log) ---')
            print(self.log_tail())
            if KEEP_FAILED:
                print(f'kept {self.root}')
                return False
        shutil.rmtree(self.root, ignore_errors=True)
        return False

    def _write_settings(self):
        paperwm = {'animation-time': '0.0'}  # fewer timing races; see wait_settled
        paperwm.update(self.settings)
        lines = [
            '[org/gnome/shell]',
            f"enabled-extensions=['{PAPERWM_UUID}', 'pwtest@local']",
            'disable-user-extensions=false',
            "welcome-dialog-last-shown-version='999'",
            '',
            # Super is the drag modifier in tests; it must never open the overview
            '[org/gnome/mutter]',
            "overlay-key=''",
            *[f'{k}={v}' for k, v in self.mutter.items()],
            '',
            # The virtual pointer starts at (0, 0): its first motion would hit the
            # top-left hot corner and open the overview
            '[org/gnome/desktop/interface]',
            'enable-hot-corners=false',
            '',
            '[org/gnome/shell/extensions/paperwm]',
            *[f'{k}={v}' for k, v in paperwm.items()],
            '',
        ]
        (self.root / 'config/glib-2.0/settings/keyfile').write_text('\n'.join(lines))

    def _spawn(self, argv, env=None, log=None, **kw):
        if log:
            with open(self.root / log, 'ab') as out:  # the child keeps its own fd
                p = subprocess.Popen(argv, env=env or self.env, stdout=out,
                                     stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL,
                                     start_new_session=True, **kw)
        else:
            p = subprocess.Popen(argv, env=env or self.env, stdout=subprocess.DEVNULL,
                                 stderr=subprocess.DEVNULL, stdin=subprocess.DEVNULL,
                                 start_new_session=True, **kw)
        self.procs.append(p)
        return p

    def _bus_daemon(self, name):
        p = subprocess.Popen(['dbus-daemon', '--session', '--nofork', '--print-address=1'],
                             env=self.env, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                             stdin=subprocess.DEVNULL, start_new_session=True)
        self.procs.append(p)
        addr = p.stdout.readline().decode().strip()
        p.stdout.close()
        if not addr:
            raise RuntimeError(f'{name} bus did not start')
        return addr

    def _start(self):
        # Private system bus: no logind, GDM, NetworkManager or UPower to reach,
        # so the shell creates no screen shield and never touches the real session.
        self.env['DBUS_SYSTEM_BUS_ADDRESS'] = self._bus_daemon('system')
        self.bus_address = self._bus_daemon('session')
        self.env['DBUS_SESSION_BUS_ADDRESS'] = self.bus_address
        self.wayland_display = f'pwtest-{uuid.uuid4().hex[:8]}'
        argv = ['gnome-shell', '--headless', f'--wayland-display={self.wayland_display}']
        for w, h in self.monitors:
            argv += ['--virtual-monitor', f'{w}x{h}']
        self.shell = self._spawn(argv, log='shell.log')

        self.bus = Gio.DBusConnection.new_for_address_sync(
            self.bus_address,
            Gio.DBusConnectionFlags.AUTHENTICATION_CLIENT |
            Gio.DBusConnectionFlags.MESSAGE_BUS_CONNECTION, None, None)

        deadline = time.monotonic() + 30
        while True:
            self._check_alive()
            if self._name_owner_pid('org.gnome.Shell') is not None:
                try:
                    if self.eval(
                            '!Main.layoutManager._startingUp && '
                            f"Main.extensionManager.lookup('{PAPERWM_UUID}')?.state === {EXT_ACTIVE}",
                            check_owner=False):
                        break
                except EvalError:
                    pass  # unsafe mode not on yet
            if time.monotonic() > deadline:
                raise RuntimeError('gnome-shell did not become ready:\n' + self.log_tail())
            time.sleep(0.2)
        self._assert_owner()
        # GNOME starts in the overview, which hides the window group: windows are
        # never painted, so PaperWM's first-frame insertion never runs. Leave it.
        # The startup animation can re-open it after an early hide: require it to
        # stay closed for a second.
        deadline = time.monotonic() + 15
        closed_since = None
        while True:
            if self.eval('Main.overview.visible || Main.overview.animationInProgress'):
                self.eval('Main.overview.hide()')
                closed_since = None
            elif closed_since is None:
                closed_since = time.monotonic()
            elif time.monotonic() - closed_since >= 1.0:
                break
            if time.monotonic() > deadline:
                raise RuntimeError('overview keeps opening')
            time.sleep(0.1)
        self.load()
        self.eval((HERE / 'input.js').read_text())

    def load(self):
        """(Re)load PaperWM's live modules into globalThis.pwm."""
        # Right after startup the dynamic import can reject (seen as `null`); retry.
        for attempt in range(5):
            self.eval((HERE / 'load.js').read_text())
            ready = self.wait_until(
                '(globalThis.pwm?.Tiling?.spaces && globalThis.pwm?.Scratch) ? "ok" : '
                '(globalThis.pwm && "error" in globalThis.pwm ? "error:" + globalThis.pwm.error : "")',
                10)
            if ready == 'ok':
                return
            time.sleep(0.5)
        raise RuntimeError(f'loading PaperWM modules failed: {ready}')

    def _kill_all(self):
        for p in self.clients + self.procs:
            try:
                os.killpg(p.pid, signal.SIGTERM)
            except (ProcessLookupError, PermissionError):
                pass
        deadline = time.monotonic() + 5
        for p in self.clients + self.procs:
            try:
                p.wait(max(0.1, deadline - time.monotonic()))
            except subprocess.TimeoutExpired:
                try:
                    os.killpg(p.pid, signal.SIGKILL)
                except ProcessLookupError:
                    pass
        # Anything else of this run (Xwayland, bus-activated services, ...)
        for pid in self.leftover_pids():
            try:
                os.kill(pid, signal.SIGKILL)
            except ProcessLookupError:
                pass

    def leftover_pids(self):
        marker = f'PWTEST_ROOT={self.root}'.encode()
        pids = []
        for d in Path('/proc').iterdir():
            if not d.name.isdigit() or int(d.name) == os.getpid():
                continue
            try:
                if marker in (d / 'environ').read_bytes().split(b'\0'):
                    pids.append(int(d.name))
            except OSError:
                pass
        return pids

    def log_tail(self, n=40):
        try:
            lines = (self.root / 'shell.log').read_text(errors='replace').splitlines()
        except OSError:
            return '(no log)'
        return '\n'.join(lines[-n:])

    # ------------------------------------------------------------- D-Bus / Eval

    def _check_alive(self):
        if self.shell.poll() is not None:
            self.failed = True
            raise ShellCrashed(f'gnome-shell exited ({self.shell.returncode}):\n' + self.log_tail())

    def _name_owner_pid(self, name):
        try:
            pid, = self.bus.call_sync(
                'org.freedesktop.DBus', '/org/freedesktop/DBus', 'org.freedesktop.DBus',
                'GetConnectionUnixProcessID', GLib.Variant('(s)', (name,)),
                GLib.VariantType('(u)'), Gio.DBusCallFlags.NONE, 2000, None).unpack()
            return pid
        except GLib.Error:
            return None

    def _assert_owner(self):
        pid = self._name_owner_pid('org.gnome.Shell')
        if pid != self.shell.pid:
            raise RuntimeError(f'org.gnome.Shell on the test bus is pid {pid}, '
                               f'not our gnome-shell {self.shell.pid}: refusing to drive it')

    def eval(self, js, check_owner=True):
        """Evaluate JS in the test shell; return the JSON-decoded result."""
        self._check_alive()
        if check_owner:
            self._assert_owner()
        b64 = base64.b64encode(js.encode()).decode()
        wrapper = ("(()=>{const G=imports.gi.GLib;"
                   f"const src=new TextDecoder().decode(G.base64_decode('{b64}'));"
                   "const r=eval(src);return r===undefined?null:r;})()")
        try:
            ok, out = self.bus.call_sync(
                'org.gnome.Shell', '/org/gnome/Shell', 'org.gnome.Shell', 'Eval',
                GLib.Variant('(s)', (wrapper,)), GLib.VariantType('(bs)'),
                Gio.DBusCallFlags.NONE, 10000, None).unpack()
        except GLib.Error as e:
            self._check_alive()
            raise EvalError(f'Eval call failed: {e.message}') from e
        if not ok:
            raise EvalError(f'Eval failed: {out or "(empty: unsafe mode off?)"}\n--- code ---\n{js[:500]}')
        # Shell.Eval JSON-encodes the value itself
        return json.loads(out) if out else None

    def wait_until(self, js, timeout=5.0, interval=0.05, msg=None):
        deadline = time.monotonic() + timeout
        while True:
            v = self.eval(js)
            if v:
                return v
            if time.monotonic() > deadline:
                raise AssertionError(msg or f'timed out waiting for: {js}')
            time.sleep(interval)

    # ------------------------------------------------------------------ state

    def state(self):
        raw = self.eval((HERE / 'state.js').read_text())
        s = json.loads(raw) if isinstance(raw, str) else raw
        if not isinstance(s, dict) or 'error' in s or 'problems' not in s:
            raise AssertionError(f'state.js did not produce a snapshot: {s}')
        return s

    def wait_settled(self, quiet=1.2, timeout=8.0):
        """Wait until the snapshot stops changing for `quiet` seconds.

        PaperWM has delayed fix-ups (e.g. the 10x100 ms resize loop after a
        workspace change), so checking right after an action can pass early.
        """
        deadline = time.monotonic() + timeout
        last, since, previous = None, time.monotonic(), None
        while True:
            cur = json.dumps(self.state(), sort_keys=True)
            now = time.monotonic()
            if cur != last:
                previous, last, since = last, cur, now
            elif now - since >= quiet:
                return json.loads(cur)
            if now > deadline:
                raise AssertionError(
                    f'layout did not settle within {timeout} s; last two snapshots:\n'
                    f'{previous}\n{cur}')
            time.sleep(0.1)

    def assert_sane(self, state=None):
        s = state or self.wait_settled()
        if s['problems']:
            raise AssertionError('PaperWM invariants violated:\n  ' + '\n  '.join(s['problems']))
        return s

    # ---------------------------------------------------------------- clients

    def x11_env(self):
        """DISPLAY/XAUTHORITY of the test shell's Xwayland (never the real ones)."""
        disp, auth = self.eval("[imports.gi.GLib.getenv('DISPLAY'), imports.gi.GLib.getenv('XAUTHORITY')]")
        if not disp:
            raise AssertionError('test shell has no X11 display')
        return disp, auth

    def open_window(self, title=None, x11=False, width=600, height=400,
                    script='client.py', args=(), tiled=True):
        """Start a test client window with a unique title; return its stable id once tiled.

        `tiled=False`: once mapped instead (a dialog, or a window opened while
        locked), without waiting for the layout to settle.

        `script` is the client in this directory (client.py, companion.py), `args`
        extra arguments after TITLE WIDTH HEIGHT. `self.client_of[id]` is its process.
        """
        title = title or f'pwtest-{uuid.uuid4().hex[:6]}'
        env = dict(self.env)
        if x11:
            disp, auth = self.x11_env()
            env.update(DISPLAY=disp, GDK_BACKEND='x11')
            if auth:
                env['XAUTHORITY'] = auth
        else:
            env.update(WAYLAND_DISPLAY=self.wayland_display, GDK_BACKEND='wayland')
        p = subprocess.Popen(
            [str(HERE / script), title, str(width), str(height), *args],
            env=env, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL, start_new_session=True)
        self.clients.append(p)
        wid = self.wait_until(
            f"(()=>{{const w=global.get_window_actors().map(a=>a.meta_window)"
            f".find(w=>w.title==={json.dumps(title)});"
            f"return w && (!{json.dumps(tiled)} || pwm.Tiling.isTiled(w) && pwm.Tiling.spaces.spaceOfWindow(w).indexOf(w) !== -1) ? w.get_stable_sequence() : 0;}})()",
            15, msg=f'window {title} did not map')
        actual_x11 = self.eval(f'W({wid}).get_client_type() === 1')
        if actual_x11 != x11:
            raise AssertionError(f'window {title}: expected x11={x11}, got x11={actual_x11}')
        self.client_of[wid] = p
        if tiled:
            self.wait_settled(quiet=0.5)
        return wid

    def find_window(self, title, timeout=10):
        """Stable id of the mapped window titled `title` (tiled or not)."""
        return self.wait_until(
            f"global.get_window_actors().map(a => a.meta_window)"
            f".find(w => w.title === {json.dumps(title)})?.get_stable_sequence() ?? 0",
            timeout, msg=f'window {title} did not map')

    def title(self, wid):
        return self.eval(f'W({wid}).title')

    def window(self, wid):
        return next(w for w in self.state()['windows'] if w['id'] == wid)

    def close_window(self, wid):
        self.eval(f'W({wid}).delete(global.get_current_time())')
        self.wait_until(f'!W({wid})', 10, msg=f'window {wid} did not close')

    # ------------------------------------------------------------------ input

    def _check_input(self, what):
        error = self.eval('pwtest.error')
        if error:
            raise AssertionError(f'{what} failed: {error}')

    def pointer_to(self, x, y):
        self.eval(f'pwtest.moveTo({x}, {y})')
        self.wait_until('pwtest.idle()', 10)
        self._check_input(f'pointer move to {x},{y}')

    def drag(self, wid, to_x, to_y, super_drag=True):
        """Super+drag window `wid` from its center to (to_x, to_y) with real input."""
        # the press point comes from the window's frame: let layout animations end
        # (Space._isAnimating can stay set on idle empty spaces: check transitions)
        still = f'''(() => {{
            const w = W({wid}), sp = pwm.Tiling.spaces.spaceOfWindow(w);
            const busy = a => a && ['x', 'y', 'scale-x', 'scale-y'].some(p => a.get_transition(p));
            const f = w.get_frame_rect();
            return busy(w.clone) || busy(sp?.cloneContainer) ? null : [f.x, f.y, f.width, f.height];
        }})()'''
        deadline = time.monotonic() + 10
        last = None
        while True:
            cur = self.eval(still)
            if cur is not None and cur == last:
                break
            if time.monotonic() > deadline:
                raise AssertionError(f'window {wid} kept moving before the drag')
            last = cur
            time.sleep(0.15)
        self.eval(f'pwtest.drag({wid}, {to_x}, {to_y}, {json.dumps(super_drag)})')
        self.wait_until('pwtest.idle() && !pwm.Tiling.inGrab && !pwtest.grabbing()', 15,
                        msg='drag did not finish')
        self._check_input(f'drag of window {wid}')

    def dnd(self, from_x, from_y, to_x, to_y):
        """Press at (from_x, from_y), move to (to_x, to_y) and release, with real input."""
        self.eval(f'pwtest.dnd({from_x}, {from_y}, {to_x}, {to_y})')
        self.wait_until('pwtest.idle()', 15, msg='drag and drop did not finish')
        self._check_input(f'drag and drop to {to_x},{to_y}')

    def key(self, keysym_name, mods=()):
        self.eval(f'pwtest.key({json.dumps(keysym_name)}, {json.dumps(list(mods))})')
        self.wait_until('pwtest.idle()', 5)
        self._check_input(f'key {keysym_name}')

    # --------------------------------------------------------------- monitors

    def monitor(self, index):
        return self.state()['monitors'][index]

    def plug(self, width, height):
        """Hot-plug a virtual monitor (Mutter ScreenCast); returns a handle with unplug()."""
        before = self.eval('Main.layoutManager.monitors.length')
        v = _VirtualMonitor(self, width, height)
        self.vmons.append(v)
        self.wait_until(f'Main.layoutManager.monitors.length > {before}', 15,
                        msg='virtual monitor did not appear')
        self.wait_settled(quiet=0.5)
        return v

    # ------------------------------------------------------------------- lock

    def lock(self):
        """Enter the lock screen's session mode (what ScreenShield.activate does).

        With the private system bus there is no screen shield; pushing the mode
        disables PaperWM through the extension system exactly like a real lock.
        """
        self.eval("Main.sessionMode.pushMode('unlock-dialog')")
        self.wait_until(f"Main.extensionManager.lookup('{PAPERWM_UUID}').state !== {EXT_ACTIVE}", 5,
                        msg='PaperWM was not disabled by the lock')

    def unlock(self):
        self.eval("Main.sessionMode.popMode('unlock-dialog')")
        self.wait_until(f"Main.extensionManager.lookup('{PAPERWM_UUID}').state === {EXT_ACTIVE}", 10,
                        msg='PaperWM was not re-enabled after unlock')
        self.wait_until('!!pwm.Tiling.spaces', 5)


class _VirtualMonitor:
    def __init__(self, shell, width, height):
        self.shell = shell
        env = dict(shell.env)
        self.proc = shell._spawn([str(HERE / 'vmon.py'), str(width), str(height)],
                                 env=env, log='vmon.log')

    def unplug(self, wait=True):
        if self.proc.poll() is not None:
            return  # gone already
        # count now, not at plug time: other monitors may have come and gone since
        before = self.shell.eval('Main.layoutManager.monitors.length') if wait else None
        self.proc.send_signal(signal.SIGTERM)
        try:
            self.proc.wait(5)
        except subprocess.TimeoutExpired:
            self.proc.kill()
        if wait:
            # Monitor count straight from the shell: state.js needs PaperWM enabled,
            # and unplugs are tested while it is disabled (locked).
            self.shell.wait_until(
                f'Main.layoutManager.monitors.length < {before}', 10,
                msg='virtual monitor did not go away')


class ShellTestCase(unittest.TestCase):
    """unittest base: `self.shell` is a fresh Shell per test (see `monitors`)."""

    monitors = ((2560, 1440), (1920, 1200))
    settings = None
    mutter = None

    def setUp(self):
        self._cm = Shell(self.monitors, self.settings, self.mutter)
        self.shell = self._cm.__enter__()

    def tearDown(self):
        # _outcome.success is reset for the tearDown part itself: look at the result
        result = self._outcome.result
        if any(t is self for t, _ in result.failures + result.errors):
            self._cm.failed = True
        self._cm.__exit__(None, None, None)
