<#
  Document Manager Setup Script (Windows PowerShell)
  Usage:
    .\setup.ps1 dev     # Start development environment with hot reload
    .\setup.ps1 prod    # Start production environment (uses locally built image)
    .\setup.ps1 build   # Build Docker image locally
    .\setup.ps1 stop    # Stop and remove containers
    .\setup.ps1 status  # Show container status
    .\setup.ps1 logs    # Follow logs
#>

param(
  [Parameter(Position=0)] [string]$Command = 'help'
)

$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath $PSScriptRoot

$ContainerName = 'documentmanager'
$ImageName = 'documentmanager'

function Info($msg) { Write-Host "[INFO] $msg" -ForegroundColor Green }
function Warn($msg) { Write-Host "[WARN] $msg" -ForegroundColor Yellow }
function Err($msg)  { Write-Host "[ERROR] $msg" -ForegroundColor Red }

function Require-Docker() {
  if (-not (Get-Command docker -ErrorAction SilentlyContinue)) {
    Err 'Docker is not installed or not on PATH.'
    exit 1
  }
}

function New-EnvFile() {
  if (-not (Test-Path .env)) {
    Info 'Creating .env file...'
    $bytes = New-Object byte[] 48
    $rng = [Security.Cryptography.RandomNumberGenerator]::Create()
    try { $rng.GetBytes($bytes) } finally { $rng.Dispose() }
    $secret = [Convert]::ToBase64String($bytes)
    $template = Get-Content -LiteralPath .env.example -Raw
    $content = $template -replace '(?m)^SECRET_KEY=\r?$', "SECRET_KEY=$secret"
    [IO.File]::WriteAllText((Join-Path $PSScriptRoot '.env'), $content, [Text.UTF8Encoding]::new($false))
    Warn 'Created .env file. Please update with your settings!'
  }
}

function Invoke-Dev() {
  Require-Docker
  Info 'Building development image...'
  docker build -f Dockerfile.dev -t "${ImageName}:dev" .

  Info 'Starting development environment...'
  $pwdPath = (Get-Location).Path
  docker run -d `
    --name "$ContainerName-dev" `
    -p 127.0.0.1:8000:8000 `
    -v "$pwdPath/app:/app/app" `
    -v "$pwdPath/frontend:/app/frontend" `
    -v "$pwdPath/data:/app/data" `
    -v "$pwdPath/staging:/app/staging" `
    -v "$pwdPath/storage:/app/storage" `
    -v "$pwdPath/uploads:/app/uploads" `
    -v "$pwdPath/logs:/app/logs" `
    -v "$pwdPath/backups:/app/data/backups" `
    "${ImageName}:dev"

  Info 'Development environment started! Navigate to http://localhost:8000'
}

function Invoke-Prod() {
  Require-Docker
  New-EnvFile
  Info 'Starting production environment...'

  # Ensure local image exists
  $image = "${ImageName}:latest"
  $exists = docker images --format '{{.Repository}}:{{.Tag}}' | Select-String -SimpleMatch $image
  if (-not $exists) {
    Err "Local image not found. Run '.\\setup.ps1 build' first."
    exit 1
  }

  $envValues = @{}
  $envLines = Get-Content .env | Where-Object { $_ -notmatch '^#' -and $_.Trim() }
  foreach ($line in $envLines) {
    $kv = $line.Split('=',2)
    if ($kv.Length -eq 2) { $envValues[$kv[0].Trim()] = $kv[1] }
  }

  if ([string]::IsNullOrWhiteSpace($envValues['SECRET_KEY']) -or
      $envValues['SECRET_KEY'] -in @('change-me-in-production','MUST-BE-SET-IN-PRODUCTION')) {
    throw 'Set a unique SECRET_KEY before starting production.'
  }
  $pwdPath = (Get-Location).Path
  docker run -d `
    --name "$ContainerName" `
    -p 127.0.0.1:8000:8000 `
    --env-file .env `
    -v "$pwdPath/data:/app/data" `
    -v "$pwdPath/staging:/app/staging" `
    -v "$pwdPath/storage:/app/storage" `
    -v "$pwdPath/uploads:/app/uploads" `
    -v "$pwdPath/logs:/app/logs" `
    -v "$pwdPath/backups:/app/data/backups" `
    --restart unless-stopped `
    $image

  if ($LASTEXITCODE -ne 0) { throw 'Could not start production container' }
  Info 'Listening on loopback. Use your HTTPS reverse proxy for production.'
}

function Invoke-Build() {
  Require-Docker
  Info 'Building production Docker image...'
  docker build -t "${ImageName}:latest" .
  if ($LASTEXITCODE -ne 0) { throw 'Image build failed' }
  Info 'Build complete!'
}

function Invoke-Stop() {
  Require-Docker
  Info 'Stopping containers...'
  docker ps -a --format '{{.Names}}' | ForEach-Object {
    if ($_ -eq "$ContainerName-dev" -or $_ -eq "$ContainerName") {
      docker stop $_ | Out-Null
      docker rm $_ | Out-Null
      Info "Stopped and removed $_"
    }
  }
}

function Invoke-Status() {
  Require-Docker
  Info 'Container status:'
  $names = docker ps -a --format '{{.Names}}'
  $filtered = $names | Where-Object { $_ -like "$ContainerName*" }
  if ($filtered) { docker ps -a | Select-String -SimpleMatch $ContainerName } else { Warn 'No DocumentManager containers found.' }
}

function Invoke-Logs() {
  Require-Docker
  $running = docker ps --format '{{.Names}}'
  if ($running -contains "$ContainerName-dev") { docker logs -f "$ContainerName-dev" }
  elseif ($running -contains "$ContainerName") { docker logs -f "$ContainerName" }
  else { Err 'No running DocumentManager container found.' }
}

switch ($Command) {
  'dev'    { Invoke-Dev }
  'prod'   { Invoke-Prod }
  'build'  { Invoke-Build }
  'stop'   { Invoke-Stop }
  'status' { Invoke-Status }
  'logs'   { Invoke-Logs }
  default {
    Write-Host @"
Document Manager Setup Script (Windows)

Usage: .\setup.ps1 [dev|prod|build|stop|status|logs]
Examples:
  .\setup.ps1 dev
  .\setup.ps1 build
"@
  }
}
