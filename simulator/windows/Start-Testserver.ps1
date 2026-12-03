# Windows PowerShell 5.1 / PowerShell 7
[CmdletBinding()]
param(
    [ValidateNotNullOrEmpty()][string]$Distribution = 'Debian',
    [ValidateNotNullOrEmpty()][string]$Repository = 'better-baby-cam',
    [string]$LabRoot,
    [string]$LanAddress,
    [ValidateRange(1,4)][int]$Servers = 2,
    [switch]$Initialize,
    [switch]$Build
)
$ErrorActionPreference = 'Stop'
# Repository: Linux-Pfad relativ zum WSL-Home oder absolut.
$arguments = @('--distribution', $Distribution, '--cd', '~', '--exec', 'bash',
    ($Repository.TrimEnd('/') + '/simulator/wsl/manage.sh'), 'start',
    '--servers', [string]$Servers)
if ($LabRoot)    { $arguments += @('--lab-root', $LabRoot) }
if ($LanAddress) { $arguments += @('--lan-address', $LanAddress) }
if ($Initialize) { $arguments += '--initialize' }
if ($Build)      { $arguments += '--build' }
& wsl.exe @arguments
if ($LASTEXITCODE -ne 0) {
    throw "Start des Testservers fehlgeschlagen (WSL-Code $LASTEXITCODE)."
}
