#!/usr/bin/env python3
"""Minimal normal top-level window for the headless tests (PaperWM floats dialogs).

    client.py TITLE [WIDTH HEIGHT]

The backend (Wayland or X11) follows GDK_BACKEND set by the harness.
"""
import sys

import gi
gi.require_version('Gtk', '4.0')
from gi.repository import Gio, GLib, Gtk  # noqa: E402

title = sys.argv[1]
width, height = (int(sys.argv[2]), int(sys.argv[3])) if len(sys.argv) > 3 else (600, 400)


def activate(app):
    win = Gtk.ApplicationWindow(application=app, title=title)
    win.set_default_size(width, height)
    win.set_child(Gtk.Label(label=title))
    win.present()


# NON_UNIQUE: no D-Bus name, so several clients can run side by side
app = Gtk.Application(application_id='org.paperwm.HeadlessTestClient',
                      flags=Gio.ApplicationFlags.NON_UNIQUE)
app.connect('activate', activate)
GLib.set_prgname('pwtest-client')
sys.exit(app.run([sys.argv[0]]))
