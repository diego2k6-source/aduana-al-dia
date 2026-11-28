# Connects Telegram: checks the bot token, the channel and your private chat,
# then stores TELEGRAM_BOT_TOKEN, TELEGRAM_CHANNEL_ID and OWNER_TELEGRAM_CHAT_ID
# as GitHub Actions secrets. The token is read hidden and piped to `gh` on stdin,
# so it never appears on screen, in a command line or in any file.
#
# Before running:
#   1. In Telegram, open @BotFather, send /newbot, and copy the token it gives you.
#   2. Create a PUBLIC channel and add your bot as an administrator that can post.
#   3. Open a chat with your bot and send it /start (so it can message you).
#
# Run from the repo folder:  powershell -ExecutionPolicy Bypass -File .\scripts\setup-telegram.ps1

$ErrorActionPreference = 'Stop'
$env:Path = [Environment]::GetEnvironmentVariable('Path', 'Machine') + ';' + [Environment]::GetEnvironmentVariable('Path', 'User')
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12

function Invoke-Tg([string]$Token, [string]$Method, [hashtable]$Body = @{}) {
    $uri = "https://api.telegram.org/bot$Token/$Method"
    try {
        $json = $Body | ConvertTo-Json -Compress
        $bytes = [Text.Encoding]::UTF8.GetBytes($json)
        return Invoke-RestMethod -Method Post -Uri $uri -Body $bytes -ContentType 'application/json; charset=utf-8'
    } catch {
        $msg = $_.ErrorDetails.Message
        if (-not $msg) { $msg = $_.Exception.Message }
        throw "Telegram $Method failed: $msg"
    }
}

function Set-GhSecret([string]$Name, [string]$Value) {
    $Value | gh secret set $Name
    if ($LASTEXITCODE -ne 0) { throw "gh secret set $Name failed" }
    Write-Host "  saved secret $Name" -ForegroundColor Green
}

Write-Host "`n== Aduana al Dia: Telegram setup ==`n" -ForegroundColor Cyan

$secure = Read-Host 'Paste the bot token from @BotFather (hidden)' -AsSecureString
$bstr = [Runtime.InteropServices.Marshal]::SecureStringToBSTR($secure)
try { $token = [Runtime.InteropServices.Marshal]::PtrToStringBSTR($bstr).Trim() }
finally { [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($bstr) }
if ($token -notmatch '^\d+:[A-Za-z0-9_-]{30,}$') { throw 'That does not look like a bot token (expected 123456789:ABC...).' }

$me = (Invoke-Tg $token 'getMe').result
Write-Host "Bot OK: @$($me.username)" -ForegroundColor Green

$channel = (Read-Host 'Channel username, e.g. @aduanaaldia').Trim()
if ($channel -notmatch '^@') { $channel = "@$channel" }
$chat = (Invoke-Tg $token 'getChat' @{ chat_id = $channel }).result
$member = (Invoke-Tg $token 'getChatMember' @{ chat_id = $channel; user_id = $me.id }).result
if ($member.status -ne 'administrator' -or -not $member.can_post_messages) {
    throw "The bot is in $channel but cannot post. Make it an administrator with 'Post messages' allowed, then run this again."
}
Write-Host "Channel OK: $($chat.title) ($channel), bot can post" -ForegroundColor Green

$updates = (Invoke-Tg $token 'getUpdates' @{ allowed_updates = @('message') }).result
$private = $updates | Where-Object { $_.message.chat.type -eq 'private' } | Select-Object -Last 1
if (-not $private) { throw "No private message found. Open a chat with @$($me.username), send /start, then run this again." }
$ownerId = [string]$private.message.chat.id
Write-Host "Your private chat found (from $($private.message.chat.first_name))" -ForegroundColor Green

Invoke-Tg $token 'sendMessage' @{ chat_id = $ownerId; text = "Aduana al Dia: alerts for reviews and failures will arrive here." } | Out-Null

Write-Host "`nSaving GitHub secrets..."
Set-GhSecret 'TELEGRAM_BOT_TOKEN' $token
Set-GhSecret 'TELEGRAM_CHANNEL_ID' $channel
Set-GhSecret 'OWNER_TELEGRAM_CHAT_ID' $ownerId
$token = $null

Write-Host "`nDone. Check Telegram: your bot just sent you a test message." -ForegroundColor Cyan
