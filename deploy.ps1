# Builds the plugin and copies it into the game.
#
# The exporter is hot reloaded: run this while FM is open and the loader picks up the new
# build within a second. Only a change to the loader itself needs the game restarted.
#
#   .\deploy.ps1
#   .\deploy.ps1 -GameDir "D:\SteamLibrary\steamapps\common\Football Manager 27"

param(
    [string]$GameDir = "C:\Program Files (x86)\Steam\steamapps\common\Football Manager 27"
)

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $MyInvocation.MyCommand.Path
$game = $GameDir.TrimEnd([char[]]@('\', '/'))

if (-not (Get-Command dotnet -ErrorAction SilentlyContinue)) {
    throw "The .NET SDK was not found. Install .NET 6 or newer from https://dotnet.microsoft.com/download"
}

if (-not (Test-Path (Join-Path $game "fm.exe"))) {
    throw "fm.exe was not found in '$game'. Pass the folder that contains fm.exe with -GameDir."
}

$core = Join-Path $game "BepInEx\core\BepInEx.Core.dll"
$interop = Join-Path $game "BepInEx\interop"
if (-not (Test-Path $core)) {
    throw "BepInEx is not installed in '$game'. See the BepInEx section of INSTALL.md."
}
if (-not (Test-Path $interop)) {
    throw "BepInEx has not generated its interop assemblies yet. Run Football Manager once, quit it, then run this script again."
}

$loader = Join-Path $root "loader"
$exporter = Join-Path $root "exporter"

Write-Host "Building loader..."
& dotnet build $loader -c Release "-p:GameDir=$game" --nologo -v quiet
if ($LASTEXITCODE -ne 0) { throw "The loader build failed." }

Write-Host "Building exporter..."
& dotnet build $exporter -c Release "-p:GameDir=$game" --nologo -v quiet
if ($LASTEXITCODE -ne 0) { throw "The exporter build failed." }

$plugins = Join-Path $game "BepInEx\plugins\FmMoneyball"
$logic = Join-Path $game "BepInEx\fm-moneyball"
New-Item -ItemType Directory -Force -Path $plugins, $logic | Out-Null

# Versions before the loader existed put the exporter in the plugins folder; it must not load twice.
$old = Join-Path $plugins "FmMoneyball.Exporter.dll"
if (Test-Path $old) {
    try {
        Remove-Item $old -Force
    } catch {
        throw "The old exporter is still locked by the game. Quit FM and run this again."
    }
}

Copy-Item (Join-Path $root "exporter\bin\Release\net6.0\FmMoneyball.Exporter.dll") $logic -Force
Write-Host "Exporter deployed. If FM is open, it reloads within a second."

$loaderSource = Join-Path $root "loader\bin\Release\net6.0\FmMoneyball.Loader.dll"
$loaderTarget = Join-Path $plugins "FmMoneyball.Loader.dll"
try {
    Copy-Item $loaderSource $loaderTarget -Force
    Write-Host "Loader deployed. Restart FM for it to take effect."
} catch {
    Write-Host "Loader is locked by the running game; the current loader is unchanged."
    Write-Host "Restart FM and run this again to deploy a loader change."
}
