# Windows PowerShell 5.1 / PowerShell 7
[CmdletBinding()]
param(
    [ValidateNotNullOrEmpty()][string]$Distribution = 'Debian',
    [ValidateNotNullOrEmpty()][string]$Repository = 'better-baby-cam'
)
$ErrorActionPreference = 'Stop'
# Nur reservierte Simulatorprojekte in dieser Distribution stoppen.
$arguments = @('--distribution', $Distribution, '--cd', '~', '--exec', 'bash',
    ($Repository.TrimEnd('/') + '/simulator/wsl/manage.sh'), 'stop')
& wsl.exe @arguments
if ($LASTEXITCODE -ne 0) {
    throw "Stopp des Testservers fehlgeschlagen (WSL-Code $LASTEXITCODE)."
}
