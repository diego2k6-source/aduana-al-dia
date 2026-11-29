# Saves the Cloudflare API token as the GitHub secret CLOUDFLARE_API_TOKEN, but only
# after Cloudflare confirms it is active. Accepts the bare token or a pasted
# `curl ... -H "Authorization: Bearer <token>"` line. Input is hidden and never printed.
#
# Run from the repo folder:  powershell -ExecutionPolicy Bypass -File .\scripts\setup-cloudflare-token.ps1

$ErrorActionPreference = 'Stop'
$env:Path = [Environment]::GetEnvironmentVariable('Path', 'Machine') + ';' + [Environment]::GetEnvironmentVariable('Path', 'User')
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12

Write-Host "`n== Aduana al Dia: Cloudflare API token ==`n" -ForegroundColor Cyan

$secure = Read-Host 'Paste the Cloudflare API token (hidden)' -AsSecureString
$bstr = [Runtime.InteropServices.Marshal]::SecureStringToBSTR($secure)
try { $raw = [Runtime.InteropServices.Marshal]::PtrToStringBSTR($bstr) }
finally { [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($bstr) }

$token = $raw.Trim().Trim('"', "'")
if ($token -match 'Bearer\s+([A-Za-z0-9_-]{30,})') { $token = $Matches[1]; Write-Host 'Found the token inside the pasted command.' }
$token = $token -replace '\s', ''
$raw = $null
if ($token -notmatch '^[A-Za-z0-9_-]{30,}$') {
    throw "That doesn't look like a Cloudflare API token (expected ~40 letters, digits, '-' or '_'). Copy it again from the token page."
}

$accountId = '5e71130867b426b8af1781645f3b3cb5'
$headers = @{ Authorization = "Bearer $token" }
$status = $null
# User-owned tokens verify at /user/tokens; account-owned tokens at /accounts/<id>/tokens.
foreach ($uri in @(
    'https://api.cloudflare.com/client/v4/user/tokens/verify',
    "https://api.cloudflare.com/client/v4/accounts/$accountId/tokens/verify"
)) {
    try {
        $r = Invoke-RestMethod -Uri $uri -Headers $headers -Method Get
        if ($r.success) { $status = $r.result.status; break }
    } catch { }
}
if ($status -ne 'active') {
    throw "Cloudflare did not accept this token (status: $status). Create a new one and run this again."
}
Write-Host "Cloudflare says the token is active." -ForegroundColor Green

$token | gh secret set CLOUDFLARE_API_TOKEN --repo diego2k6-source/aduana-al-dia
if ($LASTEXITCODE -ne 0) { throw 'gh secret set failed' }
$token = $null
Write-Host "Saved GitHub secret CLOUDFLARE_API_TOKEN." -ForegroundColor Green
