"""Panel client vs the RivetCore rc.38+ hardening: attachment pre-flight, request_in_progress retry, 429/503 messages.
Run: python3 tests/test_panel_rc88.py"""
import os, sys, tempfile
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "common"))
from psa import panel as P  # noqa: E402
from psa import panel_attachments as A  # noqa: E402

fails = []
def check(c, m):
    print(("PASS  " if c else "FAIL  ") + m)
    if not c: fails.append(m)

PNG = b"\x89PNG\r\n\x1a\n" + b"0" * 64
def rejects(name, content, why):
    try: A.check_one(name, content); check(False, f"rejects {why}")
    except A.AttachmentRejected as e: check(True, f"rejects {why}  -> {str(e)[:60]}")

check(A.check_one("shot.png", PNG) is not None, "accepts a real PNG")
check(A.check_one("notes.txt", b"plain text\nline two") is not None, "accepts plain text")
check(A.check_one("data.csv", b"name,count\nalpha,-3\nbeta,x=y\n") is not None, "accepts a CSV with a negative number and a cell that merely contains =")
rejects("report.exe.png", PNG, "an executable extension in the middle (report.exe.png)")
rejects("CON.png", PNG, "a Windows device name")
rejects("-rf.png", PNG, "a name starting with a dash")
rejects("a.zip", b"PK\x03\x04xx", "a zip")
rejects("a.png", b"MZ" + b"\0" * 20, "an executable disguised as .png")
rejects("a.png", b"not a png at all", "a .png without PNG magic")
rejects("a.pdf", PNG, "a .pdf with PNG content")
rejects("a.txt", b"=cmd|' /C calc'!A0", "a text file that starts with =")
rejects("a.txt", b"-2+3", "a text file that starts with -")
rejects("a.txt", b"#!/bin/sh\necho", "a shebang text file")
rejects("a.txt", b"hello <script>alert(1)</script>", "markup anywhere in a text file")
rejects("a.txt", b"hello\x00world", "NUL bytes in text")
rejects("a.txt", b"\xff\xfe\xfa", "non-UTF-8 text")
rejects("a.csv", b"a,b\n1,@SUM(1)\n", "a CSV formula cell")
rejects("a.txt", b"", "an empty file")
rejects("a.docx", b"PK\x03\x04", "an Office document")
rejects("big.png", PNG + b"0" * (5 * 1024 * 1024), "a file over 5 MB")
try: A.check_all([("f", f"{i}.png", PNG, "image/png") for i in range(4)]); check(False, "rejects 4 files")
except A.AttachmentRejected: check(True, "rejects more than 3 files")
big = PNG + b"0" * (4 * 1024 * 1024)
try: A.check_all([("f", f"{i}.png", big, "image/png") for i in range(3)]); check(False, "rejects >10 MB total")
except A.AttachmentRejected: check(True, "rejects more than 10 MB together")

# transport behaviour with a stubbed requests.request
class R:
    def __init__(self, status, body, headers=None): self.status_code, self._b, self.headers, self.is_redirect = status, body, headers or {}, False
    def json(self): return self._b
    def close(self): pass
    def raise_for_status(self): raise P.requests.HTTPError(str(self.status_code))
calls = []
def make(responses):
    seq = list(responses)
    def fake(method, url, **kw):
        calls.append((method, url, kw)); return seq.pop(0)
    return fake
p = P.PanelProvider({"rivet_base_url": "https://psa.example.com"}, data_folder=tempfile.mkdtemp())
p.ensure_enrolled = lambda: {"device_token": "rvpd_" + "a" * 64}
p.can_create_tickets = lambda: True
slept = []; P.time.sleep = lambda s: slept.append(s)

P.requests.request = make([R(409, {"code": "request_in_progress", "error": "x"}, {"Retry-After": "2"}), R(200, {"ticket_id": 77, "replayed": True})])
t = p.create_ticket("s", "d", request_id="req-1")
ids = [c[2]["json"]["client_request_id"] for c in calls]
check(t.id == 77 and len(calls) == 2 and ids == ["req-1", "req-1"], "request_in_progress: waits and retries with the SAME client_request_id (no duplicate)")
check(slept == [2], "waits the server's Retry-After (2 s)")
calls.clear(); slept.clear()
P.requests.request = make([R(409, {"code": "request_in_progress", "error": "x"}, {"Retry-After": "3600"}), R(200, {"ticket_id": 1})])
p.create_ticket("s", "d", request_id="r2"); check(slept == [5], "the wait is capped at 5 s")
P.requests.request = make([R(409, {"code": "request_in_progress", "error": "x"}, {}), R(409, {"code": "request_in_progress", "error": "x"}, {})])
try: p.create_ticket("s", "d", request_id="r3"); check(False, "second request_in_progress surfaces")
except P.PanelError as e: check(e.code == "request_in_progress", "a second request_in_progress is surfaced (one retry only)")
P.requests.request = make([R(409, {"code": "ticket_closed", "error": "closed"})])
try: p.create_ticket("s", "d"); check(False, "other 409 raised")
except P.PanelError as e: check(e.code == "ticket_closed", "other errors are not retried")

P.requests.request = make([R(429, {"code": "rate_limited", "error": "x"}, {"Retry-After": "3600"})])
try: p.create_ticket("s", "d"); check(False, "429 raised")
except P.PanelError as e: check("try again in 1 hours" in str(e) or "60 minutes" in str(e) or "1 hour" in str(e), f"429 message is human: {e}")
P.requests.request = make([R(503, {"code": "module_disabled", "error": "x"}, {"Retry-After": "3600"})])
try: p.create_ticket("s", "d"); check(False, "503 raised")
except P.requests.RequestException: check(True, "503 module_disabled is a transient error, so the ticket goes to the offline queue and is sent when the service is back")

# a rejected attachment never reaches the network
calls.clear(); P.requests.request = make([R(200, {"ticket_id": 1})])
try: p.create_ticket("s", "d", files=[("files[]", "x.exe.png", PNG, "image/png")]); check(False, "attachment pre-flight")
except P.PanelError as e: check(e.code == "attachment_rejected" and not calls, "bad attachment is refused before any request is sent")

print(f"\n{len(fails)} failure(s)"); sys.exit(1 if fails else 0)
