param(
  [int]$Requests = 20,
  [string]$Url = "https://localhost:9443/api/catalog/products"
)

$ErrorActionPreference = "Stop"
$Repo = Split-Path -Parent (Split-Path -Parent (Split-Path -Parent $PSScriptRoot))
$Compose = Join-Path $Repo "codigo"

Write-Host "==> Deteniendo catalog-service-2 (fallo simulado)"
Push-Location $Compose
try {
  docker compose stop catalog-service-2 | Out-Null
  Start-Sleep -Seconds 2

  Write-Host "==> $Requests peticiones con una replica caida"
  $codes = 1..$Requests | ForEach-Object {
    (curl.exe --noproxy "*" --ssl-no-revoke -s -o NUL -w "%{http_code}" --cacert (Join-Path $Repo "codigo/cert-service/out/ca.crt") $Url)
  }
  $bad = @($codes | Where-Object { $_ -ne "200" })
  $served = 1..$Requests | ForEach-Object {
    curl.exe --noproxy "*" --ssl-no-revoke -s -D - -o NUL --cacert (Join-Path $Repo "codigo/cert-service/out/ca.crt") $Url | Select-String "X-Catalog-Upstream" |
      ForEach-Object { $_.Line.Trim() }
  }

  Write-Host ("OK: {0}/{1}   fallos: {2}" -f ($Requests - $bad.Count), $Requests, $bad.Count)
  $served | Group-Object | Select-Object Count, Name | Format-Table | Out-Host

  if ($bad.Count -gt 0) { throw "El balanceador devolvio $($bad.Count) respuestas distintas de 200" }
  Write-Host "==> Failover correcto: el trafico siguio por las replicas sanas"
}
finally {
  Write-Host "==> Reactivando catalog-service-2"
  docker compose start catalog-service-2 | Out-Null
  Pop-Location
}
