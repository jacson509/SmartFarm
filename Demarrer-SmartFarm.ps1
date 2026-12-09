
[CmdletBinding()]
param(
    [ValidateSet('HTTP','HTTPS')][string]$Mode,
    [string]$InterfaceAlias = 'Wi-Fi 2',
    [string]$Advertise,
    [string]$TrustedNetwork,
    [string]$SiteDirectory = (Join-Path $env:LOCALAPPDATA 'SmartFarm_Site_HTTPS'),
    [string]$OtaDirectory = (Join-Path $SiteDirectory 'ota'),
    [string]$MqttConfig,
    [string]$Python = (Join-Path $PSScriptRoot '.venv/bin/python.exe')
)

$ErrorActionPreference = 'Stop'

# Selection du mode de fonctionnement
if (!$Mode) {
    Write-Host ""
    Write-Host "========================================" -ForegroundColor Green
    Write-Host "       SMARTFARM 1.1.0" -ForegroundColor Green
    Write-Host "========================================" -ForegroundColor Green
    Write-Host "1 - HTTP local (mode scolaire)"
    Write-Host "2 - HTTPS securise (mode professionnel)"
    Write-Host ""

    switch (Read-Host 'Choisissez le mode') {
        '1' { $Mode = 'HTTP' }
        '2' { $Mode = 'HTTPS' }
        default { throw 'Selectionnez 1 ou 2.' }
    }
}

# Detection de l'adresse IP
$ip = (Get-NetIPAddress -InterfaceAlias $InterfaceAlias -AddressFamily IPv4 |
    Where-Object {
        $_.AddressState -eq 'Preferred' -and
        $_.IPAddress -notlike '169.254.*'
    } |
    Select-Object -First 1).IPAddress

if (!$ip) {
    throw 'Connectez le PC au reseau SmartFarm.'
}

# Verification de Python
if (!(Test-Path -LiteralPath $Python)) {
    throw 'Environnement Python SmartFarm introuvable.'
}

# Verification du dossier de configuration
if (!(Test-Path -LiteralPath $SiteDirectory)) {
    throw 'Dossier de configuration SmartFarm introuvable.'
}

# Nom du serveur
if (!$Advertise) {
    $nameFile = Join-Path $SiteDirectory 'nom.txt'

    if (!(Test-Path -LiteralPath $nameFile)) {
        throw 'Fichier nom.txt introuvable.'
    }

    $Advertise = (Get-Content -LiteralPath $nameFile -Raw).Trim()
}

# Configuration commune HTTP et HTTPS
$settings = @{
    SMARTFARM_PROTECTED = '1'
    SMARTFARM_TRUST_TLS_PROXY = '0'
    SMARTFARM_DB_PATH = (Join-Path $PSScriptRoot 'db.sqlite3')
    SMARTFARM_ALLOWED_HOSTS = $Advertise
    SMARTFARM_LOCAL_NETWORK = ''
    SMARTFARM_OTA_RELEASE_PUBLIC = (Join-Path $OtaDirectory 'release.pem')
    SMARTFARM_OTA_CONTROL_PRIVATE = (Join-Path $OtaDirectory 'control.key')
}

# MODE HTTP LOCAL
if ($Mode -eq 'HTTP') {

    if (!$TrustedNetwork) {
        $TrustedNetwork = Read-Host 'Sous-reseau prive autorise au format CIDR'
    }

    if (!$TrustedNetwork) {
        throw 'Sous-reseau autorise requis.'
    }

    $settings.SMARTFARM_LOCAL_NETWORK = $TrustedNetwork

    $secretFile = Join-Path $SiteDirectory 'django-local.key'

    # Creation securisee de la cle locale
    # Correction du probleme encoding Python / PowerShell
    $createSecret = !(Test-Path -LiteralPath $secretFile)

    if (!$createSecret) {
        $existingSecret = Get-Content -LiteralPath $secretFile -Raw
        $createSecret = [string]::IsNullOrWhiteSpace($existingSecret)
    }

    if ($createSecret) {

        Write-Host "Creation de la cle locale..." -ForegroundColor Yellow

        & $Python -B -c 'import secrets, sys; from pathlib import Path; Path(sys.argv[1]).write_bytes(secrets.token_urlsafe(48).encode())' $secretFile

        if ($LASTEXITCODE -ne 0) {
            throw 'Creation de la cle locale impossible.'
        }

        Write-Host "Cle locale creee avec succes." -ForegroundColor Green
    }

    $arguments = @(
        'run_iot_local',
        '--host', $ip,
        '--port', '8000',
        '--advertise', $Advertise
    )

    $serverUrl = "http://${ip}:8000"

# MODE HTTPS SECURISE
} else {

    $secretFile = Join-Path $SiteDirectory 'django.key'
    $certFile = Join-Path $SiteDirectory 'serveur.pem'
    $keyFile = Join-Path $SiteDirectory 'serveur.key'

    foreach ($file in @($secretFile, $certFile, $keyFile)) {
        if (!(Test-Path -LiteralPath $file)) {
            throw "Fichier HTTPS introuvable : $file"
        }
    }

    $arguments = @(
        'run_iot_tls',
        '--host', $ip,
        '--port', '8443',
        '--advertise', $Advertise,
        '--cert', $certFile,
        '--key', $keyFile
    )

    $serverUrl = "https://${Advertise}:8443"
}

# Chargement de la cle Django
$djangoSecret = Get-Content -LiteralPath $secretFile -Raw

if ([string]::IsNullOrWhiteSpace($djangoSecret)) {
    throw 'La cle Django est vide ou invalide.'
}

$settings.DJANGO_SECRET_KEY = $djangoSecret.Trim()

# Configuration OpenSSL
if (Test-Path -LiteralPath 'C:/msys64/ucrt64/bin/openssl.exe') {
    $settings.SMARTFARM_OPENSSL = 'C:/msys64/ucrt64/bin/openssl.exe'
}

$previous = @{}
$worker = $null

Push-Location -LiteralPath $PSScriptRoot

try {

    # Application des variables d'environnement
    foreach ($name in $settings.Keys) {

        $previous[$name] = [Environment]::GetEnvironmentVariable(
            $name, 'Process'
        )

        [Environment]::SetEnvironmentVariable(
            $name, $settings[$name], 'Process'
        )
    }

    # Verification de la base de donnees
    Write-Host ""
    Write-Host "Verification de la base de donnees..." -ForegroundColor Cyan

    & $Python -B manage.py migrate --check

    if ($LASTEXITCODE -ne 0) {
        throw 'La base necessite une migration verifiee.'
    }

    # Demarrage du service MQTT si configure
    if ($MqttConfig) {

        $mqttPath = (Resolve-Path -LiteralPath $MqttConfig).Path

        $wheel = Join-Path $PSScriptRoot 'installation/wheels/paho_mqtt-2.1.0-py3-none-any.whl'

        if (Test-Path -LiteralPath $wheel) {

            $previous['PYTHONPATH'] = [Environment]::GetEnvironmentVariable(
                'PYTHONPATH', 'Process'
            )

            $env:PYTHONPATH = (
                @($wheel, $previous['PYTHONPATH']) |
                Where-Object { $_ }
            ) -join [IO.Path]::PathSeparator
        }

        $mqttArgs = @(
            '-B',
            'manage.py',
            'run_iot_mqtt',
            '--config',
            ('"' + $mqttPath + '"')
        )

        $worker = Start-Process `
            -FilePath $Python `
            -WorkingDirectory $PSScriptRoot `
            -WindowStyle Hidden `
            -PassThru `
            -ArgumentList $mqttArgs

        Write-Host "Service MQTT lance." -ForegroundColor Green
    }

    # Affichage des informations de connexion
    Write-Host ""
    Write-Host "========================================" -ForegroundColor Green
    Write-Host "       DEMARRAGE SMARTFARM 1.1.0" -ForegroundColor Green
    Write-Host "========================================" -ForegroundColor Green
    Write-Host "Mode        : $Mode"
    Write-Host "Adresse IP  : $ip"
    Write-Host "Serveur     : $serverUrl" -ForegroundColor Cyan

    if ($Mode -eq 'HTTP') {
        Write-Host "Reseau      : $TrustedNetwork"
        Write-Host "Certificat  : Non requis"
        Write-Host "ATTENTION : reseau prive de confiance uniquement." -ForegroundColor Yellow
    } else {
        Write-Host "Certificat  : Active"
    }

    Write-Host "========================================" -ForegroundColor Green
    Write-Host ""

    # Demarrage du serveur Django
    & $Python -B manage.py @arguments

    if ($LASTEXITCODE -ne 0) {
        throw 'SmartFarm n''a pas demarre.'
    }

} finally {

    # Arret du service MQTT
    if ($worker -and !$worker.HasExited) {
        Stop-Process -InputObject $worker -ErrorAction SilentlyContinue
    }

    # Restauration des variables d'environnement
    foreach ($name in $previous.Keys) {

        [Environment]::SetEnvironmentVariable(
            $name, $previous[$name], 'Process'
        )
    }

    Pop-Location

    Write-Host "SmartFarm arrete." -ForegroundColor Yellow
}
