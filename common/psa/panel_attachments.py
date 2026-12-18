"""Client-side pre-flight for Panel attachments.

Mirrors the checks RivetCore's Panel API makes (docs/panel/PANEL_API.md, "Attachments") so a person gets a clear message
BEFORE anything is sent, instead of the whole ticket failing with a terse 422. The server still decides; this is a courtesy
and never a security boundary. Every message is written for an end user.
"""
import os
import re

MAX_FILES = 3
MAX_EACH = 5 * 1024 * 1024
MAX_TOTAL = 10 * 1024 * 1024
DEFAULT_ALLOWED = ("png", "jpg", "jpeg", "gif", "webp", "pdf", "txt", "log", "csv")
TEXT_EXT = ("txt", "log", "csv")
# A later dot-separated part that is an executable/script/markup extension is refused (report.exe.png).
DANGEROUS = {
    "exe", "dll", "com", "bat", "cmd", "msi", "scr", "pif", "ps1", "psm1", "vbs", "vbe", "js", "jse", "wsf", "wsh", "hta", "cpl",
    "jar", "apk", "sh", "bash", "py", "pl", "rb", "php", "phtml", "asp", "aspx", "jsp", "cgi", "html", "htm", "xhtml", "svg",
    "xml", "xsl", "lnk", "reg", "app", "dmg", "pkg", "deb", "rpm", "docm", "xlsm", "pptm",
}
DEVICE_NAMES = {"con", "prn", "aux", "nul"} | {f"com{i}" for i in range(1, 10)} | {f"lpt{i}" for i in range(1, 10)}
MAGIC = {
    "png": (b"\x89PNG\r\n\x1a\n",), "jpg": (b"\xff\xd8\xff",), "jpeg": (b"\xff\xd8\xff",),
    "gif": (b"GIF87a", b"GIF89a"), "pdf": (b"%PDF-",),
}
EXEC_MAGIC = (b"MZ", b"\x7fELF", b"\xfe\xed\xfa", b"\xcf\xfa\xed\xfe", b"\xca\xfe\xba\xbe", b"PK\x03\x04", b"\xd0\xcf\x11\xe0")
_MARKUP = re.compile(rb"<\s*(script|iframe|object|embed|html|svg|img|a\s|body|style|link|meta|form)|javascript:|on\w+\s*=", re.I)
_FORMULA_CELL = re.compile(r"^[=@]|^\+.*[|(]|^-.*[|(]\s*[a-z]", re.I)


class AttachmentRejected(ValueError):
    """Raised with a message that can be shown to the person as is."""


def _reject(name, why):
    raise AttachmentRejected(f"“{name}” can't be attached: {why}")


def check_one(filename, content, allowed=None):
    allowed = {e.lower() for e in (allowed or DEFAULT_ALLOWED)}
    base = os.path.basename(filename)
    parts = base.lower().split(".")
    ext = parts[-1] if len(parts) > 1 else ""
    if not ext or ext not in allowed:
        _reject(base, f"files of type .{ext or '?'} aren't accepted. Allowed: {', '.join(sorted(allowed))}.")
    if base.startswith("-"):
        _reject(base, "the name can't start with a dash. Rename the file and try again.")
    if parts[0] in DEVICE_NAMES:
        _reject(base, "that name is reserved by Windows. Rename the file and try again.")
    if any(p in DANGEROUS for p in parts[1:-1]):
        _reject(base, "the name contains an executable or script extension in the middle. Rename the file and try again.")
    if len(content) > MAX_EACH:
        _reject(base, f"it is larger than {MAX_EACH // (1024 * 1024)} MB.")
    if not content:
        _reject(base, "the file is empty.")
    head = content[:8]
    if any(content.startswith(m) for m in EXEC_MAGIC):
        _reject(base, "it is an executable, archive or Office document, which aren't accepted.")
    if ext in MAGIC and not any(content.startswith(m) for m in MAGIC[ext]):
        _reject(base, f"its content doesn't look like a real .{ext} file.")
    if ext == "webp" and not (content[:4] == b"RIFF" and content[8:12] == b"WEBP"):
        _reject(base, "its content doesn't look like a real .webp file.")
    if ext in TEXT_EXT:
        if content.startswith(b"#!"):
            _reject(base, "text files can't start with #!.")
        if b"\x00" in content:
            _reject(base, "it contains binary data.")
        try:
            text = content.decode("utf-8-sig")
        except UnicodeDecodeError:
            _reject(base, "text files must be UTF-8.")
        if any(ord(c) < 32 and c not in "\r\n\t" for c in text):
            _reject(base, "it contains control characters.")
        if _MARKUP.search(content):
            _reject(base, "it contains HTML or script markup.")
        if text[:1] in ("=", "+", "-", "@", "\t", "\r"):
            _reject(base, "a text file can't begin with = + - @ (spreadsheet formula characters). Add a first line of plain text.")
        if ext == "csv":
            for line in text.splitlines():
                for cell in line.split(","):
                    if _FORMULA_CELL.match(cell.strip().strip('"')):
                        _reject(base, "a CSV cell looks like a spreadsheet formula.")
    return head


def check_all(files, allowed=None):
    """files: [(field, filename, bytes, content_type)]. Raises AttachmentRejected."""
    files = list(files or [])
    if len(files) > MAX_FILES:
        raise AttachmentRejected(f"You can attach at most {MAX_FILES} files.")
    total = 0
    for _field, filename, content, _ctype in files:
        check_one(filename, content, allowed)
        total += len(content)
    if total > MAX_TOTAL:
        raise AttachmentRejected(f"Attachments together can be at most {MAX_TOTAL // (1024 * 1024)} MB.")
