param(
  [string]$OutputPath = "test-results/windows-runtime-metadata.json",
  [int]$DurationSeconds = 180,
  [string]$StopFile = "test-results/stop-runtime-sampler"
)

$ErrorActionPreference = "Stop"
$startedAt = [DateTime]::UtcNow
$sampleCount = 0
$peakRendererWorkingSetBytes = 0L
$peakRendererProcessCount = 0
$peakGpuWorkingSetBytes = 0L
$lastRendererWorkingSetBytes = 0L
$lastRendererProcessCount = 0
$rootPid = $null
$allSamples = @()

function Get-DescendantProcessIds([int]$ParentId, $ProcessTable) {
  $ids = New-Object System.Collections.Generic.List[int]
  $queue = New-Object System.Collections.Generic.Queue[int]
  $queue.Enqueue($ParentId)
  while ($queue.Count -gt 0) {
    $current = $queue.Dequeue()
    foreach ($child in $ProcessTable.Values) {
      if ($child.ParentProcessId -eq $current -and -not $ids.Contains([int]$child.ProcessId)) {
        $ids.Add([int]$child.ProcessId)
        $queue.Enqueue([int]$child.ProcessId)
      }
    }
  }
  return $ids
}

$cpu = (Get-CimInstance Win32_Processor | Select-Object -First 1 -ExpandProperty Name)
$ramGb = [Math]::Round((Get-CimInstance Win32_ComputerSystem).TotalPhysicalMemory / 1GB, 1)
$gpu = ((Get-CimInstance Win32_VideoController | Select-Object -ExpandProperty Name) -join "; ")
$os = Get-CimInstance Win32_OperatingSystem
$webView2Version = $null
$wvRoots = @(
  "HKLM:\SOFTWARE\WOW6432Node\Microsoft\EdgeUpdate\Clients",
  "HKLM:\SOFTWARE\Microsoft\EdgeUpdate\Clients"
)
foreach ($key in $wvRoots) {
  if (Test-Path $key) {
    foreach ($sub in Get-ChildItem $key -ErrorAction SilentlyContinue) {
      $p = Get-ItemProperty $sub.PSPath -ErrorAction SilentlyContinue
      if ($p.name -match "WebView2 Runtime") { $webView2Version = $p.pv; break }
    }
  }
  if ($webView2Version) { break }
}

$deadline = [DateTime]::UtcNow.AddSeconds($DurationSeconds)
while ([DateTime]::UtcNow -lt $deadline -and -not (Test-Path $StopFile)) {
  $root = Get-CimInstance Win32_Process -Filter "Name='lasercalc-desktop.exe'" -ErrorAction SilentlyContinue | Select-Object -First 1
  if ($root) {
    $rootPid = [int]$root.ProcessId
    $table = @{}
    foreach ($proc in Get-CimInstance Win32_Process -Filter "Name='lasercalc-desktop.exe' OR Name='msedgewebview2.exe'" -ErrorAction SilentlyContinue) {
      $table[[int]$proc.ProcessId] = $proc
    }
    $descendants = @(Get-DescendantProcessIds -ParentId $rootPid -ProcessTable $table)
    $rendererIds = @()
    $gpuIds = @()
    foreach ($pidValue in $descendants) {
      $entry = $table[[int]$pidValue]
      if (-not $entry -or $entry.Name -ne "msedgewebview2.exe") { continue }
      if ($entry.CommandLine -match "--type=renderer") { $rendererIds += [int]$pidValue }
      elseif ($entry.CommandLine -match "--type=gpu-process") { $gpuIds += [int]$pidValue }
    }
    $rendererBytes = 0L
    foreach ($pidValue in $rendererIds) {
      $proc = Get-Process -Id $pidValue -ErrorAction SilentlyContinue
      if ($proc) { $rendererBytes += [int64]$proc.WorkingSet64 }
    }
    $gpuBytes = 0L
    foreach ($pidValue in $gpuIds) {
      $proc = Get-Process -Id $pidValue -ErrorAction SilentlyContinue
      if ($proc) { $gpuBytes += [int64]$proc.WorkingSet64 }
    }
    $sampleCount++
    $lastRendererWorkingSetBytes = $rendererBytes
    $lastRendererProcessCount = $rendererIds.Count
    if ($rendererBytes -gt $peakRendererWorkingSetBytes) { $peakRendererWorkingSetBytes = $rendererBytes }
    if ($rendererIds.Count -gt $peakRendererProcessCount) { $peakRendererProcessCount = $rendererIds.Count }
    if ($gpuBytes -gt $peakGpuWorkingSetBytes) { $peakGpuWorkingSetBytes = $gpuBytes }
    $allSamples += [PSCustomObject]@{
      timestampUtc = [DateTime]::UtcNow.ToString("o")
      rendererProcessCount = $rendererIds.Count
      rendererWorkingSetMb = [Math]::Round($rendererBytes / 1MB, 2)
      gpuProcessCount = $gpuIds.Count
      gpuWorkingSetMb = [Math]::Round($gpuBytes / 1MB, 2)
    }
  }
  Start-Sleep -Milliseconds 500
}

$result = [PSCustomObject]@{
  collectedAtUtc = [DateTime]::UtcNow.ToString("o")
  durationSeconds = [Math]::Round(([DateTime]::UtcNow - $startedAt).TotalSeconds, 2)
  measurement = "sum_of_descendant_msedgewebview2_renderer_process_working_set"
  rootApplicationPid = $rootPid
  sampleCount = $sampleCount
  rendererProcessPeakCount = $peakRendererProcessCount
  rendererRssPeakMb = [Math]::Round($peakRendererWorkingSetBytes / 1MB, 2)
  rendererRssLastMb = [Math]::Round($lastRendererWorkingSetBytes / 1MB, 2)
  rendererProcessLastCount = $lastRendererProcessCount
  gpuProcessRssPeakMb = [Math]::Round($peakGpuWorkingSetBytes / 1MB, 2)
  cpu = $cpu
  ramGb = $ramGb
  gpu = $gpu
  windowsCaption = $os.Caption
  windowsVersion = $os.Version
  windowsBuild = $os.BuildNumber
  webView2Version = $webView2Version
  samples = $allSamples
}
$parent = Split-Path -Parent $OutputPath
if ($parent -and -not (Test-Path $parent)) { New-Item -ItemType Directory -Force -Path $parent | Out-Null }
$result | ConvertTo-Json -Depth 6 | Set-Content -Encoding utf8 $OutputPath
Write-Host "Runtime metadata written to $OutputPath (samples=$sampleCount, renderer peak=$($result.rendererRssPeakMb) MB)"
