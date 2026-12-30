# Installs the freshly built Core-Track on this machine and checks that it works.
# Meant for the CI runner: it installs the app and writes to the user's app data.
$ErrorActionPreference = "Stop"

$api = "http://127.0.0.1:47800/api"
$dataDir = Join-Path $env:APPDATA "com.coretrack.desktop"
$log = Join-Path $dataDir "backend.log"
$output = New-Item -ItemType Directory -Force "smoke-test"

function Wait-Until([string]$What, [int]$Seconds, [scriptblock]$Condition) {
    $deadline = (Get-Date).AddSeconds($Seconds)
    while ((Get-Date) -lt $deadline) {
        try { if (& $Condition) { Write-Host "OK: $What"; return } } catch { }
        Start-Sleep -Milliseconds 500
    }
    throw "Timed out: $What"
}

function Save-Screenshot([string]$Name) {
    Add-Type -AssemblyName System.Windows.Forms, System.Drawing
    $bounds = [System.Windows.Forms.Screen]::PrimaryScreen.Bounds
    $bitmap = New-Object System.Drawing.Bitmap $bounds.Width, $bounds.Height
    [System.Drawing.Graphics]::FromImage($bitmap).CopyFromScreen($bounds.Location, [System.Drawing.Point]::Empty, $bounds.Size)
    $bitmap.Save((Join-Path $output.FullName $Name))
}

try {
    $setup = Get-Item "desktop/src-tauri/target/release/bundle/nsis/*-setup.exe"
    Start-Process $setup.FullName -ArgumentList "/S" -Wait
    $exe = Join-Path $env:LOCALAPPDATA "Core-Track/core-track.exe"
    if (-not (Test-Path $exe)) { throw "Not installed at $exe" }

    $app = Start-Process $exe -PassThru
    Wait-Until "backend is healthy" 90 { (Invoke-RestMethod "$api/health").status -eq "ok" }

    # Needs the bundled time zone data, which Windows itself does not have.
    $null = Invoke-RestMethod "$api/study/summary?start=2026-01-01&end=2026-01-07&tz=Europe/Istanbul"
    Write-Host "OK: time zones"

    $task = @{ title = "Windows smoke test"; due_date = (Get-Date -Format "yyyy-MM-dd") } | ConvertTo-Json
    $null = Invoke-RestMethod "$api/tasks" -Method Post -ContentType "application/json" -Body $task
    if (-not (Test-Path (Join-Path $dataDir "core_track.db"))) { throw "No database in $dataDir" }
    Write-Host "OK: data is saved in the user's app data"

    # /calendar is only ever requested by the UI, so this proves that the
    # webview can reach the backend.
    Wait-Until "the UI loads its data" 60 { Select-String -Path $log -Pattern 'GET /api/calendar\S* HTTP/1.1" 200' -Quiet }
    Start-Sleep -Seconds 3
    Save-Screenshot "app.png"

    # Starting the app again must reuse the running instance.
    $second = Start-Process $exe -PassThru
    if (-not $second.WaitForExit(15000)) { throw "A second instance kept running" }
    if ($app.HasExited) { throw "The app exited" }
    Write-Host "OK: single instance"

    Stop-Process -Id $app.Id -Force
    Wait-Until "backend stops with the app" 15 { -not (Get-Process core-track-backend -ErrorAction SilentlyContinue) }
}
catch {
    try { Save-Screenshot "failure.png" } catch { }
    throw
}
finally {
    if (Test-Path $log) { Copy-Item $log $output.FullName; Get-Content $log -Tail 40 }
}
