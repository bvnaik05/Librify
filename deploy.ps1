# Librify — one-command deploy.
#
# Packages this project, uploads it to the AWS server, installs any new
# dependencies, and restarts the live service. Your production .env and the
# database on the server are NEVER touched (both are excluded from the upload
# and the DB lives outside the app folder).
#
# Usage:   powershell -ExecutionPolicy Bypass -File .\deploy.ps1
#   or just:   .\deploy.ps1   (from a PowerShell window in this folder)

$ErrorActionPreference = 'Stop'

# ── Settings ────────────────────────────────────────────────────────────────
$Server  = 'ubuntu@3.108.212.95'
$Key     = "$env:USERPROFILE\.ssh\librify.pem"
$Tarball = "$env:TEMP\librify-deploy.tgz"
$SshOpts = @('-i', $Key, '-o', 'StrictHostKeyChecking=accept-new')

# ── 1. Package ──────────────────────────────────────────────────────────────
Write-Host '==> Packaging app...' -ForegroundColor Cyan
Push-Location $PSScriptRoot
try {
    tar --exclude='./venv' --exclude='./.git' --exclude='*/__pycache__' `
        --exclude='__pycache__' --exclude='*.pyc' --exclude='*.bak' `
        --exclude='*.db' --exclude='./.env' --exclude='./deploy.ps1' `
        -czf "$Tarball" .
} finally {
    Pop-Location
}
$sizeKb = [math]::Round((Get-Item $Tarball).Length / 1KB)
Write-Host "    packaged ($sizeKb KB)"

# ── 2. Upload ───────────────────────────────────────────────────────────────
Write-Host '==> Uploading to server...' -ForegroundColor Cyan
scp $SshOpts "$Tarball" "${Server}:/tmp/librify-deploy.tgz"
if ($LASTEXITCODE -ne 0) { throw 'Upload failed.' }

# ── 3. Extract, install deps, restart ───────────────────────────────────────
Write-Host '==> Deploying on server (extract + deps + restart)...' -ForegroundColor Cyan
$remote = @'
set -e
cd /home/ubuntu/librify
tar -xzf /tmp/librify-deploy.tgz
./venv/bin/pip install -q -r requirements.txt
sudo systemctl restart librify
sleep 3
state=$(systemctl is-active librify)
code=$(curl -s -o /dev/null -w "%{http_code}" http://127.0.0.1:8080/login)
echo "service=$state  app_http=$code"
[ "$state" = "active" ] && [ "$code" = "200" ] || { echo "DEPLOY CHECK FAILED"; exit 1; }
'@
ssh $SshOpts $Server $remote
if ($LASTEXITCODE -ne 0) { throw 'Server deploy step failed — check the output above.' }

Write-Host '==> Done. Live at https://librify.duckdns.org' -ForegroundColor Green
