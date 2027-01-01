# RivetPanel (Linux)

A system tray app for Linux desktops, equivalent to the
[Windows tray app](../Windows), letting end users submit an RivetIT/RivetMSP support
ticket — with an optional screenshot — directly from the tray.

## Requirements

Requires **[RivetIT or RivetMSP](https://github.com/TheTractorHacker/RivetIT) v2.11.32 or later**
(multipart attachment support on `POST /api/v1/tickets`).

The packaged binary is a self-contained PyInstaller build, but it still
depends on a few things being present on the target system:

- A system tray host that supports StatusNotifierItem/AppIndicator (e.g.
  GNOME's "AppIndicator and KStatusNotifierItem Support" extension — most
  other desktops like KDE/XFCE/Cinnamon support this out of the box).
- One of `scrot`, `grim`, `maim`, or `slurp` for the "Attach Screenshot"
  feature (used by Pillow's `ImageGrab.grab()`).

## Repo layout

- `tray_app.py` — entry point; shared UI/logic lives in `../common/core.py`
- `rivetpanel.spec` — PyInstaller spec, produces a single-file
  `RivetPanel` binary
- `rivetpanel.desktop` — XDG autostart entry
- `install.sh` — installs the binary to `/opt/rivetpanel`, writes
  `/etc/rivetpanel/config.json`, and registers autostart
- `assets/` — branded icons

## Getting a build

### Option A: GitHub Actions

Push a tag like `v1.3.0` (or run the workflow manually) and GitHub Actions
builds on `ubuntu-latest`, producing `RivetPanel` and attaching it
(plus a tarball with `install.sh` and assets) to the GitHub release.

### Option B: Build locally on Linux

```bash
cd Linux
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
pyinstaller rivetpanel.spec
# binary at dist/RivetPanel
```

## Installing

Debian, Ubuntu and Mint (64-bit), one script. It asks for the enrollment token from the client's Deploy page:

```bash
curl -fsSLO https://github.com/TheTractorHacker/rivetpanel/releases/latest/download/install_rivetpanel_linux.sh
sudo bash install_rivetpanel_linux.sh https://psa.example.com
```

Or with the package from the release page:

```bash
sudo apt install ./rivetpanel_<version>_amd64.deb
sudo rivetpanel-setup https://psa.example.com
```

Each person who signs in enrolls separately, so use a fleet (multi-use) enrollment token on a computer that more than one
person uses. A single-use token only connects the first of them.

Needs Ubuntu 22.04 / Debian 12 or newer. To remove: `sudo apt purge rivetpanel`.

Other distros, or a shared API key, use the tarball:

```bash
sudo ./install.sh https://psa.example.com <API_KEY> <CLIENT_ID> [CONTACT_ID] [PRIORITY]
```

This installs the binary to `/opt/rivetpanel`, writes
`/etc/rivetpanel/config.json`, and adds an XDG autostart entry so
the tray app starts for every user on next login.

### Upgrading

Re-run `install.sh`. It stops any running instance, replaces the binary,
and — if you omit the connection-setting arguments — keeps the existing
`/etc/rivetpanel/config.json`.

## Config reference (`config.json`)

Same fields as the [Windows app](../Windows/README.md#config-reference-configjson):
`rivet_base_url`, `api_key`, `client_id`, `contact_id` (optional, or
`null`), `priority`, plus the optional `include_system_info`,
`check_for_updates`, `accent_color`, and `branding_logo` fields.

Config is read from, in order:

1. `/etc/rivetpanel/config.json` (system-wide, written by `install.sh`)
2. `~/.config/rivetpanel/config.json` (per-user override)
3. `config.json` next to the binary

## Quick Tools notes

The tray menu's "Restart Print Service" tool runs `systemctl restart cups`.
Since the tray app runs as a normal user, this will normally fail with a
permissions error unless polkit/sudo is configured to allow it — the other
Quick Tools (public IP, ping, list printers via `lpstat`) work without
elevated privileges.
