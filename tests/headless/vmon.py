#!/usr/bin/env python3
"""Add a virtual monitor to the running GNOME session (Mutter ScreenCast API).

    vmon.py [--view] [--pidfile FILE] WIDTH HEIGHT

The monitor exists while this process runs; SIGTERM/SIGINT removes it, which
the shell sees as an unplug. Mutter only creates the monitor once a PipeWire
consumer negotiates a format, so the stream is drained into a sink: fakesink
by default, or with --view a window showing the monitor's content scaled down,
so a person can watch (and drag windows onto) a screen that doesn't exist.
"""
import argparse
import os
import signal

import gi
gi.require_version('Gst', '1.0')
from gi.repository import Gio, GLib, Gst  # noqa: E402
try:  # GLib 2.80+; older GLib (GNOME 45) has it in GLib
    gi.require_version('GLibUnix', '2.0')
    from gi.repository import GLibUnix  # noqa: E402
    unix_signal_add = GLibUnix.signal_add
except (ValueError, ImportError):
    unix_signal_add = GLib.unix_signal_add

parser = argparse.ArgumentParser()
parser.add_argument('width', type=int)
parser.add_argument('height', type=int)
parser.add_argument('--view', action='store_true', help='show the monitor in a window')
parser.add_argument('--pidfile', help='write our pid here')
args = parser.parse_args()

if args.pidfile:
    with open(args.pidfile, 'w') as f:
        f.write(str(os.getpid()))

Gst.init(None)
bus = Gio.bus_get_sync(Gio.BusType.SESSION)
loop = GLib.MainLoop()
pipeline = None


def call(path, iface, method, params, ret):
    return bus.call_sync('org.gnome.Mutter.ScreenCast', path, iface, method, params,
                         GLib.VariantType(ret), Gio.DBusCallFlags.NONE, -1, None).unpack()


session, = call('/org/gnome/Mutter/ScreenCast', 'org.gnome.Mutter.ScreenCast',
                'CreateSession', GLib.Variant('(a{sv})', ({},)), '(o)')
stream, = call(session, 'org.gnome.Mutter.ScreenCast.Session', 'RecordVirtual',
               GLib.Variant('(a{sv})', ({'cursor-mode': GLib.Variant('u', 1),
                                         'is-platform': GLib.Variant('b', True)},)), '(o)')


def on_stream_added(_conn, _sender, _path, _iface, _signal, params):
    global pipeline
    node, = params.unpack()
    # format= is required: without it negotiation fails ("no more input formats")
    sink = ('videoconvert ! videoscale ! video/x-raw,width=1280,height=720 ! '
            'autovideosink sync=false') if args.view else 'fakesink sync=false'
    pipeline = Gst.parse_launch(
        f'pipewiresrc path={node} always-copy=true ! '
        f'video/x-raw,format=BGRx,width={args.width},height={args.height} ! {sink}')
    pipeline.set_state(Gst.State.PLAYING)
    print(f'virtual monitor {args.width}x{args.height} up (node {node})', flush=True)


bus.signal_subscribe('org.gnome.Mutter.ScreenCast', 'org.gnome.Mutter.ScreenCast.Stream',
                     'PipeWireStreamAdded', stream, None, Gio.DBusSignalFlags.NONE,
                     on_stream_added)
call(session, 'org.gnome.Mutter.ScreenCast.Session', 'Start', None, '()')


def stop(*_):
    if pipeline:
        pipeline.set_state(Gst.State.NULL)
    try:
        call(session, 'org.gnome.Mutter.ScreenCast.Session', 'Stop', None, '()')
    except GLib.Error:
        pass
    if args.pidfile and os.path.exists(args.pidfile):
        os.unlink(args.pidfile)
    loop.quit()


unix_signal_add(GLib.PRIORITY_DEFAULT, signal.SIGTERM, stop)
unix_signal_add(GLib.PRIORITY_DEFAULT, signal.SIGINT, stop)
loop.run()
