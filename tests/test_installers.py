"""Installer scripts run as root / SYSTEM. The app enrolls at startup and its credential is per user, so an
installer that starts it would use up a one-time token. Also: silent Windows installs must never block.
Run: python3 tests/test_installers.py"""
import glob, os, re, sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
fails = []
def check(c, m):
    print(("PASS  " if c else "FAIL  ") + m)
    if not c: fails.append(m)
def read(p):
    with open(os.path.join(ROOT, p), encoding="utf-8") as f: return f.read()
def code(text, comment="#"):
    return "\n".join(l for l in text.splitlines() if not l.lstrip().startswith(comment))

# No root/SYSTEM script starts the app.
shell = ["Linux/install.sh", "macOS/install.sh", "rmm/install_rivetpanel_linux.sh", "rmm/install_rivetpanel_macos.sh",
         "Linux/deb/postinst", "Linux/deb/prerm", "Linux/deb/postrm", "Linux/deb/rivetpanel-setup"]
for p in shell:
    s = code(read(p))
    check(not re.search(r"nohup|\bdisown\b|launchctl\s+(bootstrap|load|kickstart)|^\s*(sudo\s.*)?\"?(\$INSTALL_DIR|/opt/rivetpanel)/RivetPanel\"?\s*&|^\s*open\s", s, re.M),
          f"{p}: does not start the app")
for p in ["rmm/install_rivetpanel_windows.ps1", "Windows/deploy/deploy_rivetpanel.ps1"]:
    s = code(read(p))
    check(not re.search(r"Start-Process[^\n]*\$exePath|Start-Process[^\n]*RivetPanel\.exe", s), f"{p}: does not start the app")

iss = read("installer/RivetPanel.iss")
run = iss.split("[Run]", 1)[1].split("[Code]", 1)[0]
silent = [l for l in code(run, ";").splitlines() if l.startswith("Filename:") and "postinstall" not in l]
check(len(silent) == 1 and "Check: RelaunchAfterSilent" in silent[0] and "runasoriginaluser" in silent[0],
      "iss: silent relaunch is gated and runs as the original user")
check("WizardSilent and not RunningAsSystem()" in iss, "iss: no relaunch when setup runs as SYSTEM")
check(not re.search(r"(?<![A-Za-z])MsgBox\(", iss), "iss: every message box is suppressible")
init = iss.split("function InitializeSetup()", 1)[1].split("\nend;", 1)[0]
check("SilentSettingsError()" in init and "Result := False" in init and init.index("SilentSettingsError") < init.index("UninstallOldVersion"),
      "iss: a silent install without URL/token fails before changing anything")

sys.exit(1 if fails else 0)
