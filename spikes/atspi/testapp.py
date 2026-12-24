#!/usr/bin/env python3
"""Real GTK3 app for AT-SPI spike: frame + label + entry + button + checkbox."""
import gi
gi.require_version("Gtk", "3.0")
from gi.repository import Gtk

win = Gtk.Window(title="ITACHI Spike App")
win.set_default_size(400, 200)
box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
win.add(box)
box.pack_start(Gtk.Label(label="Namaste ITACHI"), False, False, 0)
entry = Gtk.Entry()
entry.set_text("project name")
entry.set_placeholder_text("Type here")
box.pack_start(entry, False, False, 0)
btn = Gtk.Button(label="Fix Bug")
btn.connect("clicked", lambda *_: print("BUTTON CLICKED", flush=True))
box.pack_start(btn, False, False, 0)
box.pack_start(Gtk.CheckButton(label="Verify result"), False, False, 0)
win.connect("destroy", Gtk.main_quit)
win.show_all()
print("APP READY", flush=True)
Gtk.main()
