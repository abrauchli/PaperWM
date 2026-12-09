#!/usr/bin/env python3
"""X11 window with an attached side panel, like the Android emulator's toolbar.

    companion.py TITLE [WIDTH HEIGHT]

Opens a normal window TITLE and a 60x300 utility window TITLE-panel (always on
top, not in the taskbar, no parent declared). Whenever the main window moves or
resizes, the app moves the panel flush against its right edge, as the emulator
does with its toolbar. GTK 3, because GTK 4 cannot position windows.
"""
import sys

import gi
gi.require_version('Gtk', '3.0')
gi.require_version('Gdk', '3.0')
from gi.repository import Gdk, GLib, Gtk  # noqa: E402

title = sys.argv[1]
width, height = (int(sys.argv[2]), int(sys.argv[3])) if len(sys.argv) > 3 else (600, 400)

GLib.set_prgname('pwtest-companion')
main = Gtk.Window(title=title)
main.set_default_size(width, height)
main.add(Gtk.Label(label=title))

panel = Gtk.Window(title=f'{title}-panel')
panel.set_type_hint(Gdk.WindowTypeHint.UTILITY)
panel.set_keep_above(True)
panel.set_skip_taskbar_hint(True)
panel.set_skip_pager_hint(True)
panel.set_accept_focus(False)
panel.set_resizable(False)
panel.set_decorated(False)
panel.set_size_request(60, 300)
panel.add(Gtk.Label(label='panel'))


def follow(*_):
    gdk = main.get_window()
    if gdk:
        f = gdk.get_frame_extents()
        panel.move(f.x + f.width, f.y + 40)
    return False


def on_configure(*_):
    GLib.idle_add(follow)  # once GTK has the new frame extents
    return False


main.connect('configure-event', on_configure)
main.connect('destroy', Gtk.main_quit)
main.show_all()
panel.show_all()
GLib.idle_add(follow)
Gtk.main()
