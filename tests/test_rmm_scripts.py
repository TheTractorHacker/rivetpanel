"""RMM deployment scripts: behaviour of the Linux script against a stubbed network, static rules for all three.
Run: python3 tests/test_rmm_scripts.py"""
import hashlib, io, os, re, shutil, stat, subprocess, sys, tarfile, tempfile

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
RMM = os.path.join(ROOT, "rmm")
fails = []
def check(c, m):
    print(("PASS  " if c else "FAIL  ") + m)
    if not c: fails.append(m)

TOKEN = "rvtp1.abcd1234.SECRETSECRETSECRET"
def tarball(extra=None):
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w:gz") as t:
        script = b'#!/bin/bash\necho "ARGS:$*" > "$OUT_DIR/args"\necho "TOKEN_ENV:${RIVETPANEL_ENROLLMENT_TOKEN:-}" > "$OUT_DIR/env"\n'
        ti = tarfile.TarInfo("rivetpanel-linux/install.sh"); ti.size = len(script); ti.mode = 0o755
        t.addfile(ti, io.BytesIO(script))
        for name in (extra or []):
            ti = tarfile.TarInfo(name); ti.size = 1; t.addfile(ti, io.BytesIO(b"x"))
    return buf.getvalue()

def run(pkg, checksums, args, as_root=True, extra=None):
    d = tempfile.mkdtemp(); bindir = os.path.join(d, "bin"); os.mkdir(bindir)
    serve = os.path.join(d, "serve"); os.mkdir(serve); out = os.path.join(d, "out"); os.mkdir(out)
    open(os.path.join(serve, "rivetpanel-linux.tar.gz"), "wb").write(pkg)
    if checksums is not None: open(os.path.join(serve, "checksums.txt"), "w").write(checksums)
    # stub curl: serve local files by basename, refuse anything that is not https
    open(os.path.join(bindir, "curl"), "w").write('#!/bin/bash\nurl=""; o=""\nwhile [ $# -gt 0 ]; do case "$1" in -o) o="$2"; shift;; https://*) url="$1";; http://*) exit 22;; esac; shift; done\n'
        'f="$SERVE/$(basename "$url")"; [ -f "$f" ] || exit 22; cp "$f" "$o"\n')
    open(os.path.join(bindir, "id"), "w").write('#!/bin/bash\n[ "$1" = "-u" ] && echo %d || /usr/bin/id "$@"\n' % (0 if as_root else 1000))
    for name, body in (extra or {}).get("bin", {}).items(): open(os.path.join(bindir, name), "w").write(body)
    for name, data in (extra or {}).get("serve", {}).items(): open(os.path.join(serve, name), "wb").write(data)
    for f in os.listdir(bindir): os.chmod(os.path.join(bindir, f), 0o755)
    env = dict(os.environ, PATH=bindir + ":" + os.environ["PATH"], SERVE=serve, OUT_DIR=out)
    p = subprocess.run(["bash", os.path.join(RMM, "install_rivetpanel_linux.sh")] + args, env=env, capture_output=True, text=True)
    res = (p.returncode, p.stdout + p.stderr, out)
    return res

good = tarball()
h = hashlib.sha256(good).hexdigest()
URL = "https://psa.example.com"

rc, log, out = run(good, f"{h}  rivetpanel-linux.tar.gz\n", [URL, TOKEN])
check(rc == 0 and "deployment complete" in log, "valid package + checksums.txt installs (exit 0)")
check(os.path.exists(os.path.join(out, "args")) and TOKEN not in open(os.path.join(out, "args")).read(), "token is NOT passed on the installer's command line")
check(open(os.path.join(out, "env")).read().strip() == "TOKEN_ENV:" + TOKEN, "token reaches the installer through the environment")
check(TOKEN not in log, "token never appears in the script's output")

rc, log, out = run(good, f"{h}  rivetpanel-linux.tar.gz\n", [URL, TOKEN, "latest", h.upper()])
check(rc == 0, "a pinned (upper-case) sha256 works without relying on checksums.txt")
rc, log, out = run(good, None, [URL, TOKEN, "latest", h])
check(rc == 0, "pinned sha256 works when the release has no checksums.txt")

rc, log, out = run(good + b"tamper", f"{h}  rivetpanel-linux.tar.gz\n", [URL, TOKEN])
check(rc == 4 and not os.path.exists(os.path.join(out, "args")), "tampered package: exit 4, installer never runs")
rc, log, out = run(good, None, [URL, TOKEN])
check(rc == 4 and not os.path.exists(os.path.join(out, "args")), "no checksums.txt and no pin: fails closed (exit 4)")
rc, log, out = run(good, f"{'0'*64}  rivetpanel-linux.tar.gz\n", [URL, TOKEN])
check(rc == 4, "checksums.txt with a different hash: exit 4")
rc, log, out = run(good, f"{h}  other.tar.gz\n", [URL, TOKEN])
check(rc == 4, "asset not listed in checksums.txt: exit 4")

evil = tarball(["../escape.txt"]); eh = hashlib.sha256(evil).hexdigest()
rc, log, out = run(evil, f"{eh}  rivetpanel-linux.tar.gz\n", [URL, TOKEN])
check(rc == 4 and "unsafe paths" in log, "a correctly-hashed archive with a ../ member is still refused")

for bad, why in [([ "http://psa.example.com", TOKEN], "http base url"), ([URL, "notatoken"], "malformed token"), ([URL, TOKEN, "main"], "version that is not latest/vX.Y.Z"), ([URL, TOKEN, "latest", "abc"], "short sha256"), ([URL, TOKEN + ";id"], "token with shell metacharacters")]:
    rc, log, out = run(good, f"{h}  rivetpanel-linux.tar.gz\n", bad)
    check(rc == 2, f"rejected input ({why}): exit 2")
rc, log, out = run(good, f"{h}  rivetpanel-linux.tar.gz\n", [URL, TOKEN], as_root=False)
check(rc == 2, "refuses to run as non-root")

# static rules for all three scripts
for name in ("install_rivetpanel_linux.sh", "install_rivetpanel_macos.sh", "install_rivetpanel_windows.ps1"):
    s = open(os.path.join(RMM, name)).read()
    check("http://" not in s.replace("'^http", "").replace("http://*", ""), f"{name}: no plain-http URL")
    check(re.search(r"(?i)sha256", s) is not None, f"{name}: verifies a SHA-256 before running the installer")
    check(not re.search(r"(?i)(invoke-expression|\biex\b|eval\s|\|\s*(ba)?sh\b|-SkipCertificateCheck|curl\s[^\n]*(-k\b|--insecure))", s), f"{name}: no iex/eval/curl|sh/insecure TLS")
    check(not re.search(r"(?i)write-host[^\n]*\$EnrollmentToken|echo[^\n]*\$TOKEN", s), f"{name}: never prints the token")
    check("rvtp1" in s, f"{name}: validates the token format")
# The .deb path (stubbed apt): used only when checksums.txt lists a package, and only if its hash matches.
DEB = "rivetpanel_9.9.9_amd64.deb"
data = b"not really a deb"; dh = hashlib.sha256(data).hexdigest()
stubs = {"apt-get": '#!/bin/bash\necho "$*" >> "$OUT_DIR/apt"\n', "dpkg": "#!/bin/bash\necho amd64\n",
         "rivetpanel-setup": '#!/bin/bash\necho "$*" > "$OUT_DIR/args"; echo "$RIVETPANEL_ENROLLMENT_TOKEN" > "$OUT_DIR/env"\n'}
sums = f"{h}  rivetpanel-linux.tar.gz\n{dh}  {DEB}\n"
rc, log, out = run(good, sums, [URL, TOKEN], extra={"bin": stubs, "serve": {DEB: data}})
check(rc == 0 and DEB in open(os.path.join(out, "apt")).read(), "a listed .deb is installed with apt")
check("--force-confold" in open(os.path.join(out, "apt")).read(), "an edited config file never stops the unattended install")
check(open(os.path.join(out, "args")).read().strip() == URL and open(os.path.join(out, "env")).read().strip() == TOKEN,
      "deb path: token goes to rivetpanel-setup through the environment only")
check(TOKEN not in log, "deb path: token never appears in the output")
rc, log, out = run(good, sums, [URL, TOKEN], extra={"bin": stubs, "serve": {DEB: b"tampered"}})
check(rc == 4 and not os.path.exists(os.path.join(out, "apt")), "a tampered .deb is refused before apt runs (exit 4)")

ps = open(os.path.join(RMM, "install_rivetpanel_windows.ps1")).read()
check("Get-FileHash" in ps and ps.index("Get-FileHash") < ps.index("Start-Process -FilePath $setup"), "windows: hash is checked before the installer is started")
check("SetAccessRuleProtection($true, $false)" in ps and ps.index("Set-Acl") < ps.index("Invoke-WebRequest"), "windows: work folder is locked to SYSTEM/Administrators before any download")
check(ps.count("Get-FileHash") >= 2, "windows: installer is re-hashed right before launch")
check("Remove-Item -Path $work" in ps, "windows: temp folder is cleaned up")
mac = open(os.path.join(RMM, "install_rivetpanel_macos.sh")).read()
check(mac.index("SHA-256 mismatch") < mac.index("ditto -x"), "macos: hash is checked before extraction")
for name in ("install_rivetpanel_linux.sh", "install_rivetpanel_macos.sh"):
    check(subprocess.run(["bash", "-n", os.path.join(RMM, name)]).returncode == 0, f"{name}: bash syntax ok")
if shutil.which("shellcheck"):
    for name in ("install_rivetpanel_linux.sh", "install_rivetpanel_macos.sh"):
        check(subprocess.run(["shellcheck", os.path.join(RMM, name)], capture_output=True).returncode == 0, f"{name}: shellcheck clean")

print(f"\n{len(fails)} failure(s)")
sys.exit(1 if fails else 0)
