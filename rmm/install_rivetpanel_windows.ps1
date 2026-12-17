<#
.SYNOPSIS
    RivetPanel - RMM install/upgrade for Windows (RivetIT / RivetMSP RMM, or any RMM that runs PowerShell as SYSTEM).

.DESCRIPTION
    Downloads the RivetPanel installer from the project's GitHub release, verifies its SHA-256 against the release's
    checksums.txt (or a hash you pin), runs it silently with a per-device enrollment token, and reports a clear exit code.
    Safe to run repeatedly: an up-to-date install is left alone unless -Force is given.

    Mint the token on the client's Deploy page (RivetPanel). For many PCs use a fleet (multi-use) token.

.PARAMETER BaseUrl           https URL of your RivetIT / RivetMSP, e.g. https://psa.example.com
.PARAMETER EnrollmentToken   rvtp1.* token from the Deploy page (single-use or fleet)
.PARAMETER Version           Release tag, e.g. v2.2.0 (default: latest)
.PARAMETER ExpectedSha256    Optional: pin the installer's SHA-256 yourself instead of reading checksums.txt
.PARAMETER Force             Reinstall even if the same version is already installed

    Exit codes: 0 ok / already current, 2 bad input, 3 download failed, 4 integrity check failed, 5 installer failed.
    The token is never written to the log.
#>
param(
    [Parameter(Mandatory = $true)] [string]$BaseUrl,
    [Parameter(Mandatory = $true)] [string]$EnrollmentToken,
    [string]$Version = "latest",
    [string]$ExpectedSha256 = "",
    [switch]$Force
)

$ErrorActionPreference = "Stop"
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12 -bor [Net.SecurityProtocolType]::Tls13
$repo = "TheTractorHacker/rivetpanel"

function Fail([int]$code, [string]$msg) { Write-Host "ERROR: $msg"; exit $code }

if ($BaseUrl -notmatch '^https://[A-Za-z0-9.-]+(:\d+)?(/.*)?$') { Fail 2 "BaseUrl must be an https URL." }
if ($EnrollmentToken -notmatch '^rvtp1\.[A-Za-z0-9_.\-]+$') { Fail 2 "EnrollmentToken does not look like an rvtp1.* token." }
if ($Version -ne "latest" -and $Version -notmatch '^v\d+\.\d+\.\d+$') { Fail 2 "Version must be 'latest' or a tag like v2.2.0." }
if ($ExpectedSha256 -and $ExpectedSha256 -notmatch '^[A-Fa-f0-9]{64}$') { Fail 2 "ExpectedSha256 must be 64 hex characters." }

$base = if ($Version -eq "latest") { "https://github.com/$repo/releases/latest/download" } else { "https://github.com/$repo/releases/download/$Version" }
$exePath = "C:\Program Files\RivetPanel\RivetPanel.exe"
$work = Join-Path $env:ProgramData ("RivetPanel-deploy-" + [guid]::NewGuid().ToString("N"))
New-Item -ItemType Directory -Path $work -Force | Out-Null
# Lock the folder to SYSTEM + Administrators (no inherited access) BEFORE anything is downloaded into it, so a local user cannot
# swap the installer between the hash check and the launch (TOCTOU privilege escalation).
$acl = New-Object System.Security.AccessControl.DirectorySecurity
$acl.SetAccessRuleProtection($true, $false)
foreach ($sid in @("S-1-5-18", "S-1-5-32-544")) {
    $id = New-Object System.Security.Principal.SecurityIdentifier($sid)
    $acl.AddAccessRule((New-Object System.Security.AccessControl.FileSystemAccessRule($id, "FullControl", "ContainerInherit,ObjectInherit", "None", "Allow")))
}
Set-Acl -Path $work -AclObject $acl
$setup = Join-Path $work "RivetPanelSetup.exe"

try {
    # Redirects stay on github.com / githubusercontent (release downloads redirect to the CDN); nothing else is fetched.
    Write-Host "Downloading RivetPanelSetup.exe ($Version) ..."
    try { Invoke-WebRequest -Uri "$base/RivetPanelSetup.exe" -OutFile $setup -UseBasicParsing } catch { Fail 3 "Download failed: $($_.Exception.Message)" }

    $actual = (Get-FileHash -Path $setup -Algorithm SHA256).Hash.ToLower()
    if ($ExpectedSha256) {
        $want = $ExpectedSha256.ToLower()
    } else {
        $sums = Join-Path $work "checksums.txt"
        try { Invoke-WebRequest -Uri "$base/checksums.txt" -OutFile $sums -UseBasicParsing } catch { Fail 4 "checksums.txt is not published for this release; pass -ExpectedSha256 to pin the hash yourself." }
        $line = Select-String -Path $sums -Pattern '(?i)\sRivetPanelSetup\.exe\s*$' | Select-Object -First 1
        if (-not $line) { Fail 4 "RivetPanelSetup.exe is not listed in checksums.txt." }
        $want = ($line.Line.Trim() -split '\s+')[0].ToLower()
    }
    if ($actual -ne $want) { Fail 4 "SHA-256 mismatch (expected $want, got $actual). Not installing." }
    Write-Host "SHA-256 verified: $actual"

    $newVer = (Get-Item $setup).VersionInfo.FileVersion
    if (-not $Force -and (Test-Path $exePath)) {
        $curVer = (Get-Item $exePath).VersionInfo.FileVersion
        if ($curVer -and $newVer -and $curVer -eq $newVer) { Write-Host "RivetPanel $curVer is already installed; nothing to do (use -Force to reinstall)."; exit 0 }
    }

    # Re-hash immediately before launch: the file must still be exactly what was verified.
    if ((Get-FileHash -Path $setup -Algorithm SHA256).Hash.ToLower() -ne $want) { Fail 4 "Installer changed after verification. Not installing." }
    $installerArgs = @("/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART", "/RivetBaseUrl=$BaseUrl", "/EnrollmentToken=$EnrollmentToken")
    Write-Host "Running the installer silently ..."
    $proc = Start-Process -FilePath $setup -ArgumentList $installerArgs -PassThru
    $elapsed = 0
    while (-not $proc.HasExited) { Start-Sleep -Seconds 15; $elapsed += 15; Write-Host "Still installing... (${elapsed}s)" }
    Write-Host "Installer exit code: $($proc.ExitCode)"
    if ($proc.ExitCode -ne 0) { Fail 5 "Installer failed with exit code $($proc.ExitCode)." }

    if (-not (Test-Path "HKLM:\SOFTWARE\Microsoft\VisualStudio\14.0\VC\Runtimes\X64")) {
        Write-Host "WARNING: Visual C++ Runtime not detected; RivetPanel may fail to start. Install https://aka.ms/vs/17/release/vc_redist.x64.exe"
    }
    try {
        $explorer = Get-Process -Name explorer -ErrorAction SilentlyContinue | Select-Object -First 1
        if ($explorer -and (Test-Path $exePath)) { Start-Process -FilePath $exePath; Write-Host "Launched RivetPanel for the signed-in user." }
        else { Write-Host "No interactive session; RivetPanel starts at next sign-in." }
    } catch { Write-Host "Could not auto-launch (starts at next sign-in)." }
    Write-Host "RivetPanel deployment complete."
    exit 0
}
finally {
    Remove-Item -Path $work -Recurse -Force -ErrorAction SilentlyContinue
}
