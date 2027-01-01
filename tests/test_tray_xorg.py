"""Linux tray on pystray's Xorg backend (what the shipped binary uses): clicks must reach the app.
Run: xvfb-run -a python3 tests/test_tray_xorg.py"""
import os, sys

if not sys.platform.startswith("linux"):
    print("SKIP  Linux only"); sys.exit(0)
os.environ["PYSTRAY_BACKEND"] = "xorg"
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "common"))
import tkinter as tk
import pystray, Xlib.X
from PIL import Image
import core

fails = []
def check(c, m):
    print(("PASS  " if c else "FAIL  ") + m)
    if not c: fails.append(m)

root = tk.Tk(); root.withdraw()
clicked = []
menu = pystray.Menu(pystray.MenuItem("New Ticket", lambda icon=None, item=None: clicked.append(1), default=True))
icon = pystray.Icon("t", Image.new("RGB", (22, 22)), "t", menu)
core._install_xorg_context_menu(icon, root, menu)

mask = icon._window.get_attributes().your_event_mask
check(mask & Xlib.X.ButtonPressMask, "tray window asks for button events")
check(mask & Xlib.X.ExposureMask and mask & Xlib.X.StructureNotifyMask, "the events pystray needs stay selected")

class Click: detail = 1
icon._message_handlers[Xlib.X.ButtonPress](Click())
check(clicked == [1], "left click runs the default item")
sys.exit(1 if fails else 0)
