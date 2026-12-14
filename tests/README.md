# Tests

Two tiers, both run by `.github/workflows/tests.yml`. A fix should come with a test that
fails on the code before the fix: a unit test if the logic can be called on its own,
otherwise a headless scenario.

## Unit tests (`tests/unit/`)

```bash
tests/unit/run                                   # all
tests/unit/run --test-name-pattern=spaceOfWindow # a subset
```

Node 22 or later, no GNOME needed. `setup.mjs` preloads a loader that turns every `gi://`
and `resource://` import into permissive stubs (`stub.mjs`), with the named exports of shell
modules found by scanning the sources. `paperwm.mjs` imports PaperWM through `imports.js`,
as the extension does, and `enableSettings()` serves the gschema defaults. `fakes.mjs` builds
real `Tiling.Space`/`Spaces` objects without their constructors, plus fake windows and
workspaces.

Good for pure logic: allocators, `spaceOfWindow`, restoring a saved layout, flag cleanup.
Anything that needs actors, signals or a real layout belongs in the headless tier.

## Headless GNOME Shell (`tests/headless/`)

```bash
tests/headless/run [-k PATTERN] [--extension-dir DIR] [--keep-failed] [--repeat N]
```

Needs `gnome-shell`, `dbus-daemon`, PipeWire (for hot-plugging monitors), Python 3 with
PyGObject and GTK 4, and Xwayland for the X11 scenarios. The CI job runs it in a Fedora
container; it is informational there until it has proven stable on hosted runners.

Each test starts its own `gnome-shell --headless` (about 10 s) with virtual monitors
(default 2560x1440 and 1920x1200 side by side), private session and system buses, keyfile
settings and a private runtime dir. It never touches your desktop session, so it runs while
you work.

- `pwtest@local` is a test-only companion extension that turns on unsafe mode, so the
  harness can drive the shell over `org.gnome.Shell.Eval`.
- `input.js` sends real pointer and keyboard events through Clutter virtual devices.
- `client.py` opens GTK 4 windows (Wayland, or X11 with `x11=True`); `--dialog` opens a
  transient dialog on SIGUSR1, `--on-close=ignore|minimize|hide` refuses close requests.
  `companion.py` opens a GTK 3 X11 window with an app-positioned side panel (like the
  Android emulator's toolbar).
- `load.js` puts PaperWM's live module instances in `globalThis.pwm`; `state.js` returns a
  JSON snapshot of monitors, spaces and windows plus `problems`, invariant checks for bugs
  fixed before. Both also work in a live session from Looking Glass.
- `vmon.py WIDTH HEIGHT` adds a virtual monitor through Mutter's ScreenCast API while it
  runs; killing it is an unplug.

`Shell` API: `open_window(script=, args=)` (its process in `client_of[id]`),
`find_window(title)`, `close_window`, `drag` (Super+drag), `key`, `plug(w, h)` → `unplug()`,
`lock()`/`unlock()` (session mode `unlock-dialog`, which disables and re-enables PaperWM as
the real lock screen does), `state()`, `wait_settled()`, `assert_sane()` (the `state.js`
invariants).

A new scenario subclasses `ShellTestCase` in a `test_*.py` file, acts, calls
`wait_settled()`, asserts the specifics and ends with `assert_sane()`.

To prove a test catches its bug, run it against the parent of the fix:

```bash
git worktree add --detach /tmp/pwm-before <fix>^
tests/headless/run -k my_test --extension-dir /tmp/pwm-before
```

Pitfalls the harness already handles: the overview opens at startup and on the top-left
hot corner (the virtual pointer starts at 0,0), so hot corners and the overlay key are off;
entering a monitor activates its workspace, so a drag across monitors syncs the window's
workspace on the way. Failure output ends with the tail of `shell.log`; `--keep-failed`
keeps `/tmp/pwtest-*`.
