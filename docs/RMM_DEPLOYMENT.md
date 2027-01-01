# Deploying RivetPanel with the Rivet RMM (RivetIT / RivetMSP)

Three self-contained scripts in [`rmm/`](../rmm) install or upgrade RivetPanel on managed devices. Each one downloads the
release from GitHub, **verifies its SHA-256** against the release's `checksums.txt` (or a hash you pin), refuses to run on any
mismatch, and installs with a per-device enrollment token. Running them twice is safe.

| Platform | Script | Run as | Arguments |
|---|---|---|---|
| Windows | `install_rivetpanel_windows.ps1` | SYSTEM (PowerShell) | `-BaseUrl` `-EnrollmentToken` `[-Version]` `[-ExpectedSha256]` `[-Force]` |
| Linux | `install_rivetpanel_linux.sh` | root | `<base url> <token or ""> [version] [sha256]` |
| macOS | `install_rivetpanel_macos.sh` | root | `<base url> <token> [version] [sha256]` |

Exit codes: `0` installed or already current, `2` bad input, `3` download failed, `4` integrity check failed (nothing was installed),
`5` the installer itself failed. The token is never printed or logged, and on Linux/macOS it is handed to the installer through the
environment, not the command line.

## Steps

1. **Switch RivetPanel on** (Administration, RivetPanel) and open the client's **Deploy** page.
2. **Mint a token.** One machine: a single-use token. Many machines: set *Uses* above 1 for a **fleet token** (up to 500; client-level).
   The token is shown once. Treat it like a password and revoke it when the rollout is done.
3. **Add the scripts to the RMM Script library** (RMM, Scripts, New): paste each file, set the language (PowerShell or Bash) and the
   platform, and add `BaseUrl` and `EnrollmentToken` as parameters so the token is supplied at run time and not saved in the script body.
4. **Run it** on a device, a group, or a policy. Check the run output for `RivetPanel deployment complete.`
5. **Confirm** the devices appear under *Enrolled devices* on the Deploy page, then revoke the fleet token.

Pin a specific build with `-Version v2.2.0`, or pin the exact hash with `-ExpectedSha256` / the fourth argument to skip `checksums.txt`.

## Trust model, plainly

- The scripts trust GitHub over HTTPS and the SHA-256 in `checksums.txt` published with the same release. If the release
  has no `checksums.txt` and you gave no pin, they stop (exit 4) rather than install unchecked.
- `checksums.txt` is **also Ed25519-signed** (`checksums.txt.sig`) once the project's signing key is configured. The in-app
  self-updater verifies that signature; the install scripts verify the hash only. To get signature-level assurance for a rollout,
  verify the release yourself and pass `-ExpectedSha256`.
- Archives with absolute or `..` paths are refused even when the hash matches.
