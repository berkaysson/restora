# Tests the built installer in Windows Sandbox, a clean Windows that is thrown
# away afterwards. This computer's own Restora is not touched. See ../README.md.
param(
    # Download the models (3 GB) as a user does, instead of copying this computer's.
    [switch]$DownloadModels,
    # Leave the sandbox open to look around in it.
    [switch]$KeepOpen,
    # Only write the sandbox configuration.
    [switch]$PrepareOnly,
    [int]$MemoryMB = 8192,
    [int]$TimeoutMinutes = 60,
    [string]$Models = "$env:LOCALAPPDATA\datalab\datalab\Cache\models"
)

$ErrorActionPreference = 'Stop'
$repo = (Resolve-Path "$PSScriptRoot\..\..\..").Path
$setup = "$repo\apps\desktop\src-tauri\target\release\bundle\nsis"
$packages = "$repo\workers\surya\dist\packages"

if (-not (Test-Path "$setup\*-setup.exe")) { throw "No installer in $setup; run npm run build:api and npm run build." }
if (@(Get-ChildItem "$setup\*-setup.exe").Count -gt 1) { throw "More than one installer in $setup; keep the one to test." }

# The installed app asks for exactly these archives.
$list = Get-Content "$repo\backend\infrastructure\ocr\worker_packages.json" -Raw | ConvertFrom-Json
foreach ($package in $list.packages) {
    if (-not (Test-Path "$packages\$($package.id).zip")) { throw "$($package.id).zip is missing in $packages; see workers/surya/README.md." }
}
if (-not $DownloadModels -and -not (Test-Path "$Models\*\*\manifest.json")) {
    throw "No models in $Models; use -DownloadModels or -Models <folder>."
}

$results = "$PSScriptRoot\results\$(Get-Date -Format 'yyyyMMdd-HHmmss')"
New-Item -ItemType Directory $results | Out-Null

function Get-Mapping([string]$HostFolder, [string]$Name, [string]$ReadOnly = 'true') {
    $path = [Security.SecurityElement]::Escape($HostFolder)
    "<MappedFolder><HostFolder>$path</HostFolder><SandboxFolder>C:\restora\$Name</SandboxFolder><ReadOnly>$ReadOnly</ReadOnly></MappedFolder>"
}
$folders = @(
    Get-Mapping $setup 'setup'
    Get-Mapping $packages 'packages'
    Get-Mapping $PSScriptRoot 'test'
    Get-Mapping $results 'results' 'false'
    if (-not $DownloadModels) { Get-Mapping $Models 'models' }
)
# No virtual GPU: the app must choose the CPU package, as on most computers.
$config = @"
<Configuration>
<VGpu>Disable</VGpu>
<Networking>Enable</Networking>
<MemoryInMB>$MemoryMB</MemoryInMB>
<MappedFolders>
$($folders -join "`n")
</MappedFolders>
<LogonCommand><Command>cmd.exe /c start powershell.exe -NoExit -ExecutionPolicy Bypass -File C:\restora\test\test-install.ps1</Command></LogonCommand>
</Configuration>
"@
$wsb = "$results\restora.wsb"
[IO.File]::WriteAllText($wsb, $config)
if ($PrepareOnly) { return $wsb }

$sandbox = "$env:SystemRoot\System32\WindowsSandbox.exe"
if (-not (Test-Path $sandbox)) {
    throw ("Windows Sandbox is off. Turn on virtualization in the BIOS (AMD: SVM Mode, Intel: VT-x), then run as administrator " +
        "and restart: Enable-WindowsOptionalFeature -Online -FeatureName Containers-DisposableClientVM -All")
}
# Not WindowsSandboxServer, which may stay for a while after the window closed.
if (Get-Process WindowsSandboxClient, WindowsSandboxRemoteSession -ErrorAction SilentlyContinue) { throw 'Close the open sandbox first; Windows runs only one.' }

Start-Process $sandbox "`"$wsb`""
Write-Host "Sandbox started; results go to $results"
$deadline = (Get-Date).AddMinutes($TimeoutMinutes)
$shown = 0
do {
    Start-Sleep -Seconds 2
    $result = $null
    if (Test-Path "$results\result.json") {
        try { $result = Get-Content "$results\result.json" -Raw -Encoding UTF8 | ConvertFrom-Json } catch { continue }
        foreach ($check in @($result.checks | Select-Object -Skip $shown)) {
            Write-Host ("{0} {1} ({2} s) {3}" -f $(if ($check.ok) { 'OK  ' } else { 'FAIL' }), $check.name, $check.seconds, $check.detail)
            $shown++
        }
    }
} until ($result.finished -or (Get-Date) -gt $deadline)

if (-not $result.finished) { Write-Host "No result after $TimeoutMinutes minutes; the sandbox stays open."; exit 1 }
# A failed test stays open too: its state is gone once the sandbox closes.
if ($result.passed -and -not $KeepOpen) {
    Get-Process WindowsSandbox* -ErrorAction SilentlyContinue | Stop-Process -Force
}
if ($result.passed) { Write-Host 'Passed.' } else { Write-Host "Failed; logs and screenshot: $results"; exit 1 }
