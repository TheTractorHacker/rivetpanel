"""Linux desktop behaviour of the packaged app. Run: python3 tests/test_linux_desktop.py"""
import os, subprocess, sys, tempfile

if not sys.platform.startswith("linux"):
    print("SKIP  Linux only"); sys.exit(0)
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.join(ROOT, "common"))
sys.path.insert(0, os.path.join(ROOT, "Linux"))
os.environ.setdefault("PYSTRAY_BACKEND", "dummy")
import core, tray_app, updater_security as usec
from psa import panel

fails = []
def check(c, m):
    print(("PASS  " if c else "FAIL  ") + m)
    if not c: fails.append(m)

calls = []
core.subprocess.Popen = lambda args, **kw: calls.append(args)
class NoNotify: HAS_NOTIFICATION = False
core._notify(NoNotify(), "Ticket <1> updated", title="Ticket Update")
check(calls and calls[0][0] == "notify-send" and calls[0][-2:] == ["Ticket Update", "Ticket &lt;1&gt; updated"],
      "a tray without notifications uses notify-send, with markup escaped")

env = {"LD_LIBRARY_PATH": "/tmp/_MEI1", "LD_LIBRARY_PATH_ORIG": "/opt/lib"}
tray_app.restore_library_path(env)
check(env == {"LD_LIBRARY_PATH": "/opt/lib"}, "child programs get the original library path")
env = {"LD_LIBRARY_PATH": "/tmp/_MEI1"}
tray_app.restore_library_path(env)
check(env == {}, "and none when there was none")

d = tempfile.mkdtemp()
dest = os.path.join(d, "RivetPanel")
check(usec.can_replace(dest), "a writable install can self-update")
real_access, real_run = usec.os.access, usec.subprocess.run
usec.os.access = lambda *a: False
usec.subprocess.run = lambda *a, **k: subprocess.CompletedProcess(a, 1)
check(not usec.can_replace(dest), "no write access and no passwordless sudo: the update is not started")
usec.os.access, usec.subprocess.run = real_access, real_run

check(panel._app_version() == core.VERSION, "enrollment reports the real app version")

if os.geteuid() != 0:
    cfg = os.path.join(d, "config.json")
    with open(cfg, "w") as f: f.write("{}")
    os.chmod(cfg, 0)
    try:
        core.load_config([cfg])
        check(False, "unreadable config raises")
    except PermissionError as exc:
        check("rivetpanel" in str(exc) and "Errno" not in str(exc), "a user outside the group gets a readable explanation")

sys.exit(1 if fails else 0)
