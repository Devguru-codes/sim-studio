# Windows: log a running simulation's RAM, CPU and disk every 5 minutes to <run>/resources.csv until it stops.
# The dashboard shows these as charts. Start it after the engine:
#   powershell -ExecutionPolicy Bypass -File tools\track_resources.ps1 -Run runs\ep1
param([Parameter(Mandatory = $true)][string]$Run, [int]$Every = 300)
$Run = (Resolve-Path $Run).Path
$out = Join-Path $Run "resources.csv"
if (-not (Test-Path $out)) { "time,sim_day,sim_hour,engine_ram_mb,engine_cpu_min,free_ram_gb,run_folder_mb,free_disk_gb" | Out-File $out -Encoding utf8 }
$name = [regex]::Escape((Split-Path $Run -Leaf))
$inv = [Globalization.CultureInfo]::InvariantCulture
Start-Sleep -Seconds 20
while ($true) {
    $p = Get-CimInstance Win32_Process -Filter "Name='python.exe'" | Where-Object { $_.CommandLine -match 'engine\.py' -and $_.CommandLine -match $name } |
         Sort-Object WorkingSetSize -Descending | Select-Object -First 1
    if ($null -eq $p) { break }
    $f = (Get-Content (Join-Path $Run "stats.csv") -Tail 1 -ErrorAction SilentlyContinue) -split ','
    if ($f.Count -lt 3 -or $f[1] -notmatch '^\d+$') { Start-Sleep -Seconds 20; continue }    # no stats row yet
    $os = Get-CimInstance Win32_OperatingSystem
    $size = (Get-ChildItem $Run -Recurse -File | Measure-Object Length -Sum).Sum / 1MB
    $disk = (Get-PSDrive ($Run.Substring(0, 1))).Free / 1GB
    $cpu = ($p.UserModeTime + $p.KernelModeTime) / 1e7 / 60
    [string]::Format($inv, "{0},{1},{2},{3:F0},{4:F1},{5:F1},{6:F0},{7:F1}", (Get-Date -Format "MM-dd HH:mm"), $f[1], $f[2],
        ($p.WorkingSetSize / 1MB), $cpu, ($os.FreePhysicalMemory / 1MB), $size, $disk) | Out-File $out -Append -Encoding utf8
    Start-Sleep -Seconds $Every
}
