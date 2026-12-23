#!/usr/bin/env python3
"""Minimal normal top-level window for the headless tests (PaperWM floats dialogs).

    client.py TITLE [WIDTH HEIGHT] [--dialog] [--modal] [--on-close=ignore|minimize|hide]

--dialog: on SIGUSR1, open a dialog titled TITLE-dialog (500x400), transient for
the main window.
--modal: make the window itself a modal dialog of no window, as password
prompts like gnome-ssh-askpass are.
--on-close: refuse close requests, as apps that ask for confirmation (and get
cancelled) or hide on close do; `minimize` also minimizes the window, `hide` also
withdraws it right away (KeePassXC's minimize to tray).

The backend (Wayland or X11) follows GDK_BACKEND set by the harness.
"""
import signal
import sys

import gi
gi.require_version('Gtk', '4.0')
from gi.repository import Gio, GLib, Gtk  # noqa: E402

args = [a for a in sys.argv[1:] if not a.startswith('--')]
with_dialog = '--dialog' in sys.argv
modal = '--modal' in sys.argv
on_close = next((a.split('=', 1)[1] for a in sys.argv if a.startswith('--on-close=')), None)
title = args[0]
width, height = (int(args[1]), int(args[2])) if len(args) > 2 else (600, 400)


def open_dialog(win):
    dialog = Gtk.Window(title=f'{title}-dialog', transient_for=win)
    dialog.set_default_size(500, 400)
    dialog.set_child(Gtk.Label(label=f'{title}-dialog'))
    dialog.present()
    return GLib.SOURCE_CONTINUE


def activate(app):
    win = Gtk.ApplicationWindow(application=app, title=title, modal=modal)
    win.set_default_size(width, height)
    win.set_child(Gtk.Label(label=title))
    if on_close:
        def refuse(w):
            if on_close in ('minimize', 'hide'):
                w.minimize()
            if on_close == 'hide':
                w.set_visible(False)
            return True  # keep the window
        win.connect('close-request', refuse)
    win.present()
    if with_dialog:
        GLib.unix_signal_add(GLib.PRIORITY_DEFAULT, signal.SIGUSR1, open_dialog, win)


# NON_UNIQUE: no D-Bus name, so several clients can run side by side
app = Gtk.Application(application_id='org.paperwm.HeadlessTestClient',
                      flags=Gio.ApplicationFlags.NON_UNIQUE)
app.connect('activate', activate)
GLib.set_prgname('pwtest-client')
sys.exit(app.run([sys.argv[0]]))
