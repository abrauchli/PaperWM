# PaperWM: notes for agents

Scrollable tiling GNOME Shell extension (GJS, ES modules). See `README.md` for features and
`CONTRIBUTING.md` for upstream rules. Upstream is `origin` (paperwm/PaperWM); my fork is `fork`.

## Workflow

- Work on the `own` branch. Upstream PRs go from a clean branch off `origin`'s `develop`, without
  `AGENTS.md` and `tools/live-test/`: those are local tooling for this fork.
- The installed extension is a symlink to this checkout (`make install`), so any change loads at the
  next login. GNOME caches ES modules: there is no reload without logging out and in. The user is
  fine logging out/in to test; ask for it rather than building around it.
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

## Next step: fully automated tests

Wanted for future changes: the same scenarios with no person in the loop. Plan (not built yet):

- Run a separate shell: `dbus-run-session gnome-shell --headless --virtual-monitor 1920x1200
  --virtual-monitor 2560x1440` (flags exist in GNOME 50; untested here) with private
  `XDG_DATA_HOME` (`gnome-shell/extensions/paperwm@paperwm.github.com` → this checkout),
  `XDG_CONFIG_HOME` (own dconf) and PaperWM enabled via dconf. Unsafe mode: set it at startup
  through Eval if the headless shell allows it, else check for a `--unsafe-mode`-style option.
  This also avoids the login: each run loads the current code.
- Plug/unplug: `vmon.py` against that session's bus for the extra monitor.
- Input: Clutter virtual devices from Eval (`seat.create_virtual_device(...)`, `notify_relative_motion`,
  `notify_button`, `notify_keyval`) for Super+drag, fullscreen keys, focus changes.
- Clients: launch with that session's `WAYLAND_DISPLAY`/`DISPLAY` (a GTK app, an X11 app such as
  VLC or xterm for the X11 paths); lock via `Main.screenShield.lock(true)`.
- Assertions: `state.js` `problems` empty after every step, plus scenario-specific checks; crash =
  shell process gone.
