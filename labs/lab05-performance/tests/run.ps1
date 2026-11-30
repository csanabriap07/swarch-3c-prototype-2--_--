param(
  [ValidateSet("before", "after")]
  [string]$Phase = "before",
  [int[]]$Users = @(1, 50, 200, 500),
  [int]$Ramp = 30,
  [int]$Duration = 120,
  [int]$Runs = 1,
  [string]$PlanFile = "kanasta-api.jmx",
  [string]$OutDir = "api",
  [switch]$SkipWarmup
)

$ErrorActionPreference = "Stop"
$JmeterHome = if ($env:JMETER_HOME) { $env:JMETER_HOME } else { "C:\tools\apache-jmeter-5.6.3" }
$Jmeter = Join-Path $JmeterHome "bin\jmeter.bat"
if (-not (Test-Path $Jmeter)) { throw "JMeter no encontrado en $Jmeter. Define JMETER_HOME." }

$Tests = $PSScriptRoot
$LabRoot = Split-Path -Parent $Tests
$Plan = Join-Path $Tests $PlanFile
$Evidence = Join-Path $LabRoot "evidence\$OutDir\$Phase"
New-Item -ItemType Directory -Force -Path $Evidence | Out-Null

function Run-Level([string]$Name, [int]$Threads, [int]$RampSeconds, [int]$Seconds) {
  $jtl = Join-Path $Evidence "$Name.jtl"
  $report = Join-Path $Evidence "report-$Name"
  Remove-Item -Force $jtl -ErrorAction SilentlyContinue
  Remove-Item -Recurse -Force $report -ErrorAction SilentlyContinue
  Write-Host "==> $Name : users=$Threads ramp=${RampSeconds}s duration=${Seconds}s"
  & $Jmeter -n -t $Plan -l $jtl -e -o $report `
    "-Jusers=$Threads" "-Jramp=$RampSeconds" "-Jduration=$Seconds" | Out-Host
  if ($LASTEXITCODE -ne 0) { throw "JMeter fallo en $Name (exit $LASTEXITCODE)" }
}

if (-not $SkipWarmup) {
  Run-Level "$Phase-warmup" 1 1 30
}

foreach ($u in $Users) {
  for ($r = 1; $r -le $Runs; $r++) {
    $suffix = if ($Runs -gt 1) { "$u-run$r" } else { "$u" }
    Run-Level "$Phase-$suffix" $u $Ramp $Duration
  }
}

Write-Host "Listo. Resultados en $Evidence"
