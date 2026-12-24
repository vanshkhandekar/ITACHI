#!/usr/bin/env python3
"""Real GTK3 app for ITACHI acceptance harness (Phase 1/2 VM evidence).

Controls: status label (toggled by button), click counter, named entry,
checkbox, scrollable list. Run under Xvfb + D-Bus + at-spi (run.sh).
"""
import gi

gi.require_version("Gtk", "3.0")
from gi.repository import Gtk

win = Gtk.Window(title="ITACHI Acceptance App")
win.set_default_size(480, 420)
box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
win.add(box)

status = Gtk.Label(label="Status: idle")
box.pack_start(status, False, False, 0)
counter = Gtk.Label(label="Clicks: 0")
box.pack_start(counter, False, False, 0)
state = {"clicks": 0, "fixed": False}


def on_fix(_btn):
    state["clicks"] += 1
    state["fixed"] = not state["fixed"]
    status.set_text("Status: fixed" if state["fixed"] else "Status: idle")
    counter.set_text(f"Clicks: {state['clicks']}")
    print(f"BUTTON CLICKED clicks={state['clicks']}", flush=True)


entry = Gtk.Entry()
entry.set_text("initial")
entry.set_placeholder_text("Type here")
entry.get_accessible().set_name("Project Name")
box.pack_start(entry, False, False, 0)

btn = Gtk.Button(label="Fix Bug")
btn.connect("clicked", on_fix)
box.pack_start(btn, False, False, 0)

check = Gtk.CheckButton(label="Verify result")
box.pack_start(check, False, False, 0)

scrolled = Gtk.ScrolledWindow()
scrolled.set_min_content_height(140)
listbox = Gtk.ListBox()
listbox.get_accessible().set_name("Item List")
for i in range(30):
    listbox.add(Gtk.Label(label=f"Item {i}"))
scrolled.add(listbox)
box.pack_start(scrolled, True, True, 0)

win.connect("destroy", Gtk.main_quit)
win.show_all()
print("APP READY", flush=True)
Gtk.main()
