# PaperWM: notes for agents

Scrollable tiling GNOME Shell extension (GJS, ES modules). See `README.md` for features and
`CONTRIBUTING.md` for upstream rules. Upstream is `origin` (paperwm/PaperWM); my fork is `fork`.

## Workflow

- Work on the `own` branch: local fixes and features on top of `release`, which tracks upstream.
  Upstream PRs go from a clean branch off `origin`'s `develop`, without
  `AGENTS.md` and `tools/live-test/`: those are local tooling for this fork.
- The installed extension is a symlink to this checkout (`make install`), so any change loads at the
  next login. GNOME caches ES modules: there is no reload without logging out and in. The user is
  fine logging out/in to test; ask for it rather than building around it. To check a change
  without a re-login, use the headless tier below, or the manual walkthrough in
  [dev/headless-testing.md](dev/headless-testing.md).
- No eslint is installed. Syntax-check a changed file with `node --check` on a copy named `*.mjs`.

## Testing changes live

The scripts in `tools/live-test/` drive and inspect the running shell. They need Looking Glass unsafe
mode, which resets at each login: the user runs Alt+F2, `lg`, `global.context.unsafe_mode = true`.

- `ev.sh FILE.js` / `ev.sh -e 'JS'`: evaluate JS in the shell (org.gnome.Shell.Eval). Code is sent
  base64-encoded, so any JS works; `Main`, `global` and `imports` are in scope.
- `load.js`: run once per login; puts PaperWM's live module instances in `globalThis.pwm`
  (`pwm.Tiling.spaces` is the real state). Async: query in a later call.
- `state.js`: JSON snapshot of monitors, spaces, windows, plus `problems`: invariant checks for
  every bug fixed so far. An empty `problems` after each step is the pass criterion.
- `vmon.py [--view] [--pidfile F] W H`: virtual monitor in the live session (Mutter ScreenCast).
  Killing it is an unplug. `--view` shows its content in a window so the user can watch and drag.
- `unplug-on-lock.sh PIDFILE`: kill the virtual monitor a few seconds after the screen locks
  (an unplug while PaperWM is disabled for the lock screen).

Window geometry for X11 clients (e.g. VLC 3): Mutter has `xwayland-native-scaling`, so X11 pixels are
logical pixels × ceil(max scale); `xprop -id <xid>` (xid from `metaWindow.get_description()`).

### Scenarios verified on 2026-12-08 (commits cdc5552, 239a726)

Each ran on a real internal screen plus a `vmon.py --view` virtual monitor; the user did the input,
`state.js`-style checks ran after each step:

1. Drag a window onto the other monitor's (already visible) space: same workspace in Mutter and in
   PaperWM's layout, sized to that monitor's work area.
2. Fullscreen VLC (X11) on the second monitor: no clip cropping it, no selection border or window
   position bar over or behind it. Then window it, fullscreen again.
3. Close VLC, then drag another window: no dead entry left in any space, selection widgets intact
   (a dead entry used to destroy the selection widget and segfault gnome-shell on the next drag).
4. Totem fullscreen on the second monitor, lock, unplug (`unplug-on-lock.sh`), unlock: Totem comes
   back tiled on its workspace, not scratch, not always-on-top.

## Automated tests

Every fix gets a test, written to fail on the code before the fix: a unit test if the logic can
be called alone, otherwise a headless scenario. Run both tiers before committing.

### Unit tests (`tests/unit/`, CI job `unit`)

`tests/unit/run` (Node 22+, no GNOME needed). `setup.mjs` preloads a loader that turns every
`gi://` and `resource://` import into permissive stubs (`stub.mjs`), with the named exports of
shell modules found by scanning the sources. `paperwm.mjs` imports `imports.js` and
`enableSettings()` serves the gschema defaults. `fakes.mjs` builds real `Tiling.Space`/`Spaces`
objects without their constructors, plus fake windows and workspaces. Good for pure logic
(allocators, `spaceOfWindow`, `addAll` restore, flag cleanup); anything touching actors, signals
or layout belongs in the headless tier.

### Headless gnome-shell (`tools/headless-test/`, CI job `headless`, informational)

`tools/headless-test/run [-k PATTERN] [--extension-dir DIR] [--keep-failed] [--repeat N]`. Each
test starts its own `gnome-shell --headless` (about 10 s) with virtual monitors (default
2560x1440 + 1920x1200 side by side), private session and system buses, keyfile settings and a
private runtime dir: it never touches the desktop session, so it runs while you work. The
companion extension `pwtest@local` turns on unsafe mode; `harness.py` drives the shell over
`Shell.Eval`, `input.js` sends real pointer and keyboard events through Clutter virtual devices,
`client.py` opens GTK4 windows (Wayland, or X11 with `x11=True`; `--dialog` opens a transient
dialog on SIGUSR1), `companion.py` a GTK3 X11 window with an app-positioned side panel (the
Android emulator's toolbar).

- `Shell` API: `open_window(script=, args=)` (its process in `client_of[id]`), `find_window(title)`
  (any mapped window), `close_window`, `drag` (Super+drag), `key`, `plug(w, h)` →
  `unplug()` (hot-plug through `vmon.py`), `lock()`/`unlock()` (session mode `unlock-dialog`,
  which disables and re-enables PaperWM as the real lock screen does), `state()` (the
  `tools/live-test/state.js` snapshot), `wait_settled()`, `assert_sane()` (its invariants).
- New scenario: subclass `ShellTestCase` in `test_multimonitor.py` (or a new `test_*.py`), act,
  `wait_settled()`, assert specifics, end with `assert_sane()`.
- To prove a test catches its bug, run it against the parent of the fix:
  `git worktree add --detach .claude/worktrees/agent-<hex> <commit>` then
  `run --extension-dir .claude/worktrees/agent-<hex>` (and copy `tests/` there for the unit tier).
- Pitfalls already handled: the overview opens at startup and on the top-left hot corner (the
  virtual pointer starts at 0,0), so hot corners and the overlay key are off; entering a monitor
  activates its workspace, so a drag across monitors syncs the window's workspace on the way.
  That is also why the `grab.js` drop fix of 239a726 (a drop onto a space already showing
  elsewhere) has no failing scenario yet: the live trigger was not reproduced headlessly.
- Failure output ends with the tail of `shell.log`; `--keep-failed` keeps `/tmp/pwtest-*`.
