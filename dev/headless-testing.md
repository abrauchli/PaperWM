# Testing PaperWM in a headless GNOME Shell

The extension under `~/.local/share/gnome-shell/extensions/` is symlinked to this
repo, but a Wayland session loads changed code only after a re-login. To check a
change without touching the live session, run a throwaway GNOME Shell with a
virtual monitor, its own session bus and its own settings, then drive it over
D-Bus (`org.gnome.Shell.Eval`). Fresh settings mean schema defaults (20px
margins and gap).

## 1. Set up a harness directory

```bash
H=$(mktemp -d)   # everything lives here; delete it when done
mkdir -p $H/config $H/cache $H/data/gnome-shell/extensions/probe@test
ln -s "$PWD" $H/data/gnome-shell/extensions/paperwm@paperwm.github.com

# Probe extension: turns on unsafe mode so Eval works
cat > $H/data/gnome-shell/extensions/probe@test/metadata.json <<'EOF'
{"uuid": "probe@test", "name": "probe", "description": "test probe", "shell-version": ["50"]}
EOF
cat > $H/data/gnome-shell/extensions/probe@test/extension.js <<'EOF'
import {Extension} from 'resource:///org/gnome/shell/extensions/extension.js';
export default class Probe extends Extension {
    enable() { global.context.unsafe_mode = true; }
    disable() {}
}
EOF

# Shell launcher: isolated config, data and session bus
cat > $H/run.sh <<EOF
#!/bin/bash
export XDG_CONFIG_HOME=$H/config XDG_DATA_HOME=$H/data XDG_CACHE_HOME=$H/cache
unset DISPLAY WAYLAND_DISPLAY
exec dbus-run-session -- bash -c '
  echo \$DBUS_SESSION_BUS_ADDRESS > $H/bus
  gsettings set org.gnome.shell enabled-extensions "[\"paperwm@paperwm.github.com\", \"probe@test\"]"
  gsettings set org.gnome.shell disable-user-extensions false
  gsettings set org.gnome.shell welcome-dialog-last-shown-version "999"
  echo \$\$ > $H/shell.pid   # exec keeps the PID: this is gnome-shell
  exec gnome-shell --headless --virtual-monitor 1920x1080 --wayland-display=paperwm-test
'
EOF

# Eval helper: ./ev '<js>' prints (success, result)
cat > $H/ev <<EOF
#!/bin/bash
DBUS_SESSION_BUS_ADDRESS=\$(cat $H/bus) gdbus call --session -d org.gnome.Shell \
  -o /org/gnome/Shell -m org.gnome.Shell.Eval "\$1"
EOF

# Test client: a plain GTK4 toplevel, titled by \$1
cat > $H/win.js <<'EOF'
imports.gi.versions.Gtk = '4.0';
const {Gtk, GLib} = imports.gi;
Gtk.init();
const w = new Gtk.Window({title: ARGV[0], default_width: 700, default_height: 500});
w.present();
const loop = GLib.MainLoop.new(null, false);
w.connect('close-request', () => loop.quit());
loop.run();
EOF
cat > $H/app.sh <<EOF
#!/bin/bash
export DBUS_SESSION_BUS_ADDRESS=\$(cat $H/bus) WAYLAND_DISPLAY=paperwm-test GDK_BACKEND=wayland
unset DISPLAY
setsid gjs $H/win.js "\$1" </dev/null >>$H/app.log 2>&1 &
EOF
chmod +x $H/run.sh $H/ev $H/app.sh
```

## 2. Start the shell and get at PaperWM's modules

```bash
$H/run.sh > $H/shell.log 2>&1 &   # or a background task
# wait until Eval answers (true, '2'): the probe has enabled
until [ -f $H/bus ] && $H/ev '1+1' 2>/dev/null | grep -q true; do sleep 1; done

# Hide the startup overview; import tiling.js through the same URL the
# extension used, which returns the live module instance
$H/ev "Main.overview.hide();
  import('file://$H/data/gnome-shell/extensions/paperwm@paperwm.github.com/tiling.js')
    .then(m => global._T = m); 'ok'"
```

Any other module works the same way (`.../settings.js`, `.../grab.js`, ...).

## 3. Drive and inspect

```bash
$H/app.sh A                      # open a tiled window titled A

# dump the active space: work area and each window's frame
$H/ev '(() => { const s = global._T.spaces.activeSpace;
  return JSON.stringify({wa: s.workArea(), wins: s.getWindows().map(w => {
    const f = w.get_frame_rect(); return [w.title, f.x, f.y, f.width, f.height]; })}); })()'

# call PaperWM actions directly
$H/ev 'global._T.toggleMaximizeHorizontally(global._T.spaces.activeSpace.getWindows()[0]); 1'

# close a window by title
$H/ev 'global.display.list_all_windows().find(w => w.title === "A")
  .delete(global.get_current_time()); 1'

grep -E 'JS ERROR|PaperWM' $H/shell.log   # extension errors land here
```

Give layout a second or two after each action before reading frames.

## 4. Tear down

Stop the shell by its PID (the test clients exit with it), then remove `$H`:

```bash
kill $(cat $H/shell.pid); rm -rf $H
```

The shell needs a few seconds to exit after the `kill`.

## Gotchas

- **Socket path limit.** Mutter puts the Wayland socket in `$XDG_RUNTIME_DIR`,
  and the socket path must stay under 108 bytes. Leave `XDG_RUNTIME_DIR` alone
  (pointing it at a deep scratch folder aborts the shell) and pick a unique
  `--wayland-display` name instead.
- **Eval needs unsafe mode.** GNOME Shell has no command-line switch for it;
  the probe extension sets `global.context.unsafe_mode`.
- **Choose clients that PaperWM tiles.** `zenity` opens DIALOG-type windows,
  which PaperWM floats. Xwayland clients (`xterm`) need an Xauthority for the
  nested display. The GTK4 `win.js` above gets tiled with no extra setup.
- **`pkill -f` can match your own shell** when the pattern appears in the
  command line that runs it. Kill by PID.
- `shell.sh` in the repo root is the interactive alternative: a nested shell
  in a visible window (Xephyr or `--nested`). The harness above is for
  scripted, headless checks.
