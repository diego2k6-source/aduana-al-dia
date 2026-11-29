# Connects Bluesky: checks the handle + APP PASSWORD with a real login, then saves
# BSKY_HANDLE and BSKY_APP_PASSWORD as GitHub secrets. The app password is read
# hidden, sent only to bsky.social for the check, and piped to `gh` on stdin.
#
# Use an app password (Settings > Privacy and security > App passwords), never
# your account password: it can be revoked without touching your login.
#
# Run from the repo folder:  powershell -ExecutionPolicy Bypass -File .\scripts\setup-bluesky.ps1

$ErrorActionPreference = 'Stop'
$env:Path = [Environment]::GetEnvironmentVariable('Path', 'Machine') + ';' + [Environment]::GetEnvironmentVariable('Path', 'User')
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
$repo = 'diego2k6-source/aduana-al-dia'

Write-Host "`n== Aduana al Dia: Bluesky setup ==`n" -ForegroundColor Cyan

$handle = (Read-Host 'Bluesky handle, e.g. aduanaaldia.bsky.social').Trim().TrimStart('@')
if ($handle -notmatch '^[A-Za-z0-9.-]+\.[A-Za-z]{2,}$') { throw "That doesn't look like a handle (expected something like aduanaaldia.bsky.social)." }

$secure = Read-Host 'App password, format xxxx-xxxx-xxxx-xxxx (hidden)' -AsSecureString
$bstr = [Runtime.InteropServices.Marshal]::SecureStringToBSTR($secure)
try { $appPassword = [Runtime.InteropServices.Marshal]::PtrToStringBSTR($bstr).Trim() }
finally { [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($bstr) }
if ($appPassword -notmatch '^[a-z0-9]{4}-[a-z0-9]{4}-[a-z0-9]{4}-[a-z0-9]{4}$') {
    throw "That isn't an app password (xxxx-xxxx-xxxx-xxxx). Create one under Settings > Privacy and security > App passwords; don't use your account password."
}

$body = @{ identifier = $handle; password = $appPassword } | ConvertTo-Json -Compress
try {
    $session = Invoke-RestMethod -Method Post -Uri 'https://bsky.social/xrpc/com.atproto.server.createSession' `
        -Body ([Text.Encoding]::UTF8.GetBytes($body)) -ContentType 'application/json; charset=utf-8'
} catch {
    $msg = $_.ErrorDetails.Message; if (-not $msg) { $msg = $_.Exception.Message }
    throw "Bluesky login failed: $msg"
}
$body = $null
Write-Host "Login OK as @$($session.handle)" -ForegroundColor Green

$session.handle | gh secret set BSKY_HANDLE --repo $repo
if ($LASTEXITCODE -ne 0) { throw 'gh secret set BSKY_HANDLE failed' }
$appPassword | gh secret set BSKY_APP_PASSWORD --repo $repo
if ($LASTEXITCODE -ne 0) { throw 'gh secret set BSKY_APP_PASSWORD failed' }
$appPassword = $null
Write-Host "Saved GitHub secrets BSKY_HANDLE and BSKY_APP_PASSWORD." -ForegroundColor Green
