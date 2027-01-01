# Installs Restora, reads a page and uninstalls it again; run.ps1 starts this
# inside Windows Sandbox. It deletes the app's data, so it refuses to run
# anywhere else.
#
# -ApiOnly tries the steps between install and uninstall on a development
# machine: the backend alone, with all its files in -Work.
#
# Windows PowerShell 5.1; ASCII only, because that reads files without a BOM as ANSI.
param(
    [string]$Root = 'C:\restora',
    [switch]$ApiOnly,
    [string]$Api,
    [string]$Packages = "$Root\packages",
    [string]$Models = "$Root\models",
    [string]$Results = "$Root\results",
    [string]$Work
)

$ErrorActionPreference = 'Stop'
if (-not $ApiOnly -and $env:USERNAME -ne 'WDAGUtilityAccount') {
    throw 'This test installs and deletes Restora. It only runs in Windows Sandbox; start run.ps1.'
}
if ($ApiOnly -and -not ($Api -and $Work)) { throw '-ApiOnly needs -Api and -Work.' }

$InstallDir = "$env:LOCALAPPDATA\Restora"
$DataDir = "$env:APPDATA\Restora"
$UninstallKey = 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall\Restora'
$Words = 'restora', 'sandbox', 'installation', 'library'
$checks = New-Object System.Collections.ArrayList
$listeners = @()

function Save-Results([bool]$Finished) {
    $failed = @($checks | Where-Object { -not $_.ok }).Count
    $json = @{ finished = $Finished; passed = ($Finished -and $failed -eq 0); checks = @($checks) } |
        ConvertTo-Json -Depth 4
    # Renamed at the end, so that run.ps1 never reads half a file.
    [IO.File]::WriteAllText("$Results\result.tmp", $json)
    Move-Item "$Results\result.tmp" "$Results\result.json" -Force
}

# Runs one check; its output is the detail shown. Later steps need it: -Required.
function Check([string]$Name, [scriptblock]$Body, [switch]$Required) {
    Write-Host "... $Name"
    $clock = [Diagnostics.Stopwatch]::StartNew()
    $ok = $true
    try { $detail = (& $Body | Out-String).Trim() } catch { $ok = $false; $detail = "$_" }
    $seconds = [math]::Round($clock.Elapsed.TotalSeconds, 1)
    [void]$checks.Add([pscustomobject]@{ name = $Name; ok = $ok; seconds = $seconds; detail = $detail })
    Write-Host ("{0} {1} ({2} s) {3}" -f $(if ($ok) { 'OK  ' } else { 'FAIL' }), $Name, $seconds, $detail)
    Save-Results $false
    if ($Required -and -not $ok) { throw "Stopped: $Name" }
}

# Calls $Test until it returns something; that is the result.
function Wait-For([string]$What, [int]$Seconds, [scriptblock]$Test) {
    $deadline = (Get-Date).AddSeconds($Seconds)
    do {
        $value = & $Test
        if ($value) { return $value }
        Start-Sleep -Milliseconds 500
    } while ((Get-Date) -lt $deadline)
    throw "$What did not happen within $Seconds s"
}

function Invoke-Setup([string]$Exe, [string]$Arguments) {
    # Not Start-Process -Wait: that also waits for the Edge updater WebView2 leaves running.
    $process = Start-Process $Exe $Arguments -PassThru
    $null = $process.Handle  # else ExitCode stays empty
    if (-not $process.WaitForExit(600000)) { throw "$Exe did not finish within 10 minutes" }
    if ($process.ExitCode -ne 0) { throw "$Exe exited with $($process.ExitCode)" }
}

function Get-ApiPort {
    foreach ($process in @(Get-Process restora-api -ErrorAction SilentlyContinue)) {
        if ($ApiOnly -and $process.Id -ne $script:backend.Id) { continue }
        $port = Get-NetTCPConnection -State Listen -OwningProcess $process.Id -ErrorAction SilentlyContinue |
            Select-Object -First 1 -ExpandProperty LocalPort
        if ($port) { return $port }
    }
}

# Writes every message of a WebSocket to a file. The app keeps no log file, and
# this is where it says why OCR does not start.
function Start-Listener([string]$Path, [string]$File) {
    Start-Job -ArgumentList "ws://127.0.0.1:$script:port/api/v2/ws/$Path", $File {
        param($Url, $File)
        $none = [Threading.CancellationToken]::None
        $socket = New-Object Net.WebSockets.ClientWebSocket
        $socket.ConnectAsync([Uri]$Url, $none).Wait()
        $bytes = New-Object byte[] 65536
        $segment = New-Object 'ArraySegment[byte]' -ArgumentList @(, $bytes)
        $message = New-Object IO.MemoryStream
        while ($socket.State -eq 'Open') {
            $part = $socket.ReceiveAsync($segment, $none).Result
            $message.Write($bytes, 0, $part.Count)
            if ($part.EndOfMessage) {
                [IO.File]::AppendAllText($File, [Text.Encoding]::UTF8.GetString($message.ToArray()) + "`n")
                $message.SetLength(0)
            }
        }
    }
}

function Start-Listeners([string]$Run) {
    $script:engineLog = "$Results\engine-$Run.log"
    $script:listeners += Start-Listener 'engine' $script:engineLog
    $script:listeners += Start-Listener 'logs' "$Results\app-$Run.log"
}

function Get-EngineStatus {
    if (Test-Path $script:engineLog) {
        Get-Content $script:engineLog -Tail 1 -Encoding UTF8 | ConvertFrom-Json
    }
}

function New-TestPdf([string]$Path) {
    $lines = 'Restora sandbox test', 'This page checks a new installation.', 'The library opens at nine in the morning.'
    $text = 'BT /F1 26 Tf 60 720 Td 48 TL ' + (($lines | ForEach-Object { "($_) Tj T*" }) -join ' ') + ' ET'
    $objects = '<< /Type /Catalog /Pages 2 0 R >>',
        '<< /Type /Pages /Kids [3 0 R] /Count 1 >>',
        '<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >>',
        "<< /Length $($text.Length) >>`nstream`n$text`nendstream",
        '<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>'
    $pdf = "%PDF-1.4`n"
    $offsets = @()
    for ($i = 0; $i -lt $objects.Count; $i++) {
        $offsets += $pdf.Length
        $pdf += "$($i + 1) 0 obj`n$($objects[$i])`nendobj`n"
    }
    $xref = $pdf.Length
    $pdf += "xref`n0 6`n0000000000 65535 f `n" + (($offsets | ForEach-Object { "{0:d10} 00000 n `n" -f $_ }) -join '')
    $pdf += "trailer`n<< /Size 6 /Root 1 0 R >>`nstartxref`n$xref`n%%EOF`n"
    [IO.File]::WriteAllText($Path, $pdf, [Text.Encoding]::ASCII)
}

function Send-Document([string]$Engine) {
    $answer = curl.exe -sS --fail-with-body -F "file=@$pdf" -F "engine=$Engine" "$script:url/ocr/upload"
    if ($LASTEXITCODE -ne 0) { throw "upload failed: $answer" }
    ($answer | ConvertFrom-Json).id
}

function Assert-PageRead([string]$Id) {
    $page = Wait-For 'The page being read' 600 {
        $now = @(Invoke-RestMethod "$script:url/documents/$Id/pages")[0]
        if ($now.status -eq 'failed') { throw "Page failed: $($now.error_message)" }
        if ($now.status -eq 'completed') { $now }
    }
    $text = $page.ocr_result.text
    $missing = $Words | Where-Object { $text.IndexOf($_, [StringComparison]::OrdinalIgnoreCase) -lt 0 }
    if ($missing) { throw "Not found: $($missing -join ', '). Text: $text" }
    "confidence $([math]::Round($page.ocr_result.confidence, 3))"
}

function Save-Screenshot([string]$Name) {
    Add-Type -AssemblyName System.Windows.Forms, System.Drawing
    $area = [Windows.Forms.SystemInformation]::VirtualScreen
    $bitmap = New-Object Drawing.Bitmap $area.Width, $area.Height
    [Drawing.Graphics]::FromImage($bitmap).CopyFromScreen($area.Location, [Drawing.Point]::Empty, $area.Size)
    $bitmap.Save("$Results\$Name.png")
}

function Start-Restora([string]$Run) {
    if ($ApiOnly) {
        $start = New-Object Diagnostics.ProcessStartInfo $Api, "--data-dir `"$Work\data`" --local-dir `"$Work\local`""
        $start.UseShellExecute = $false
        $start.RedirectStandardInput = $true  # it stops when this closes
        $script:backend = [Diagnostics.Process]::Start($start)
    } else {
        # What the backend prints reaches us through the app's own output.
        $script:app = Start-Process "$InstallDir\restora-desktop.exe" -PassThru `
            -RedirectStandardOutput "$Results\stdout-$Run.log" -RedirectStandardError "$Results\stderr-$Run.log"
    }
    $script:port = Wait-For 'The backend answering' 90 { Get-ApiPort }
    $script:url = "http://127.0.0.1:$script:port/api/v2"
    $null = Invoke-RestMethod "$script:url/documents"
    Start-Listeners $Run
    "port $script:port"
}

function Stop-Restora {
    if ($ApiOnly) { $script:backend.StandardInput.Close() } else {
        $script:app.Refresh()
        if (-not $script:app.CloseMainWindow()) { throw 'The window could not be closed' }
    }
    $null = Wait-For 'Every process ending' 30 {
        if ($ApiOnly) { $script:backend.HasExited }
        else { -not (Get-Process restora-desktop, restora-api, surya-worker, onnx-worker -ErrorAction SilentlyContinue) }
    }
}

function Assert-WindowOpen {
    $null = Wait-For 'A window' 60 { $script:app.Refresh(); $script:app.MainWindowHandle -ne 0 }
    $null = Wait-For 'WebView2 starting' 60 { Get-Process msedgewebview2 -ErrorAction SilentlyContinue }
}

function Test-Uninstalled {
    -not (Test-Path $UninstallKey) -and -not (Test-Path $InstallDir)
}

New-Item -ItemType Directory -Force $Results | Out-Null
try {
    Check 'Environment' {
        $os = Get-CimInstance Win32_OperatingSystem
        "$($os.Caption) $($os.Version), $([math]::Round($os.TotalVisibleMemorySize / 1MB, 1)) GB RAM"
        # Without it here, reading a page shows that the package brings its own.
        "vcruntime140_threads.dll in System32: $(Test-Path "$env:SystemRoot\System32\vcruntime140_threads.dll")"
    }

    if ($ApiOnly) {
        New-Item -ItemType Directory -Force $Work | Out-Null
        $pdf = "$Work\test.pdf"
    } else {
        $pdf = "$env:TEMP\test.pdf"
        Check 'Install' -Required {
            Invoke-Setup (Get-ChildItem "$Root\setup\*-setup.exe" | Select-Object -First 1).FullName '/S'
            foreach ($path in "$InstallDir\restora-desktop.exe", "$InstallDir\restora-api\restora-api.exe", $UninstallKey) {
                if (-not (Test-Path $path)) { throw "$path is missing" }
            }
        }
    }
    $local = if ($ApiOnly) { "$Work\local" } else { $InstallDir }
    if (Test-Path $Models) {
        Check 'Copy the models (instead of the 3 GB download)' -Required {
            robocopy $Models "$local\models\accurate" /E /NP /NFL /NDL /NJH /NJS | Out-Null
            if ($LASTEXITCODE -ge 8) { throw "robocopy exited with $LASTEXITCODE" }
        }
    }
    $env:RESTORA_OCR_PACKAGE_URL = ([Uri]$Packages).AbsoluteUri

    Check 'First start' -Required { Start-Restora 'first' }
    if (-not $ApiOnly) { Check 'Window opens' { Assert-WindowOpen } }

    Check 'Nothing is downloaded before the user chooses' -Required {
        $engines = (Invoke-RestMethod "$script:url/engines").engines
        if (@($engines | Where-Object { $_.state -ne 'absent' })) { throw ($engines | ConvertTo-Json -Compress) }
        if (Test-Path "$local\worker\*") { throw "$local\worker is not empty" }
        ($engines | ForEach-Object { "$($_.id) $([math]::Round($_.download_size / 1e9, 1)) GB" }) -join ', '
        $null = Invoke-RestMethod "$script:url/engines/install" -Method Post -ContentType 'application/json' `
            -Body '{"engines": ["accurate", "fast"]}'
    }
    Check 'Upload a PDF while the engines are being installed' -Required {
        New-TestPdf $pdf
        $script:document = Send-Document 'accurate'
        $script:document
    }
    Check 'Both engines get installed' {
        # 40 minutes: the models may be downloaded.
        $null = Wait-For 'The installation' 2400 {
            $engines = (Invoke-RestMethod "$script:url/engines").engines
            $failed = @($engines | Where-Object { $_.state -eq 'failed' })
            if ($failed) { throw "$($failed[0].id) failed: $($failed[0].error) $($failed[0].error_detail)" }
            -not @($engines | Where-Object { $_.state -ne 'installed' })
        }
    } -Required
    Check 'The fast engine reads the page correctly' { Assert-PageRead (Send-Document 'fast') }
    Check 'The accurate engine reads the page correctly' {
        Assert-PageRead $script:document
        # It may have read before the fast one; the next check needs it running.
        Assert-PageRead (Send-Document 'accurate')
        $status = Get-EngineStatus
        "$($status.accelerator) $($status.device_name)"
    }
    Check 'OCR uses the C++ runtime of its package' {
        # -match and -like follow the culture, and Turkish does not match I with i.
        $loaded = @(Get-Process surya-worker).Modules.FileName |
            Where-Object { $_.ToLowerInvariant().EndsWith('\vcruntime140_threads.dll') }
        if (-not $loaded) { throw 'vcruntime140_threads.dll is not loaded' }
        if ($loaded | Where-Object { $_.ToLowerInvariant().Contains('\system32\') }) { throw "loaded $loaded" }
    }
    if (-not $ApiOnly) { Check 'Screenshot' { Save-Screenshot 'window' } }
    Check 'Close; no process is left' -Required { Stop-Restora }

    Check 'Second start' -Required { Start-Restora 'second' }
    if (-not $ApiOnly) { Check 'Window opens again' { Assert-WindowOpen } }
    Check 'The document is still there' {
        $found = Invoke-RestMethod "$script:url/documents/$script:document"
        if ($found.status -ne 'completed') { throw "status is $($found.status)" }
    }
    Check 'Close again' -Required { Stop-Restora }

    if (-not $ApiOnly) {
        Check 'Uninstall; documents stay' -Required {
            Invoke-Setup "$InstallDir\uninstall.exe" '/S'  # goes on in a copy of itself
            $null = Wait-For 'The program, OCR worker and models being removed' 120 { Test-Uninstalled }
            if (-not (Test-Path "$DataDir\restora.db")) { throw 'restora.db was deleted' }
        }
        Check 'Reinstall, uninstall with documents' {
            Invoke-Setup (Get-ChildItem "$Root\setup\*-setup.exe" | Select-Object -First 1).FullName '/S'
            Invoke-Setup "$InstallDir\uninstall.exe" '/S /DELETEAPPDATA'
            $null = Wait-For 'Everything being removed' 120 { (Test-Uninstalled) -and -not (Test-Path $DataDir) }
        }
    }
} catch {
    Write-Host "$_"
    if (-not $ApiOnly) { try { Save-Screenshot 'failure' } catch { Write-Host "No screenshot: $_" } }
} finally {
    if ($ApiOnly -and $script:backend -and -not $script:backend.HasExited) {
        $script:backend.StandardInput.Close()
        if (-not $script:backend.WaitForExit(30000)) { $script:backend.Kill() }
    }
    $listeners | Remove-Job -Force
    Save-Results $true
}
if ($checks | Where-Object { -not $_.ok }) { exit 1 }
