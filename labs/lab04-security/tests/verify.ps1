param(
  [string]$Ca = "codigo/cert-service/out/ca.crt"
)

$ErrorActionPreference = "Continue"
$Repo = Split-Path -Parent (Split-Path -Parent (Split-Path -Parent $PSScriptRoot))
Set-Location $Repo
$Ca = (Resolve-Path $Ca).Path
$Web = "https://localhost:8443"
$Gateway = "https://localhost:9443"

function Invoke-Curl {
  param([string[]]$CurlArgs)
  $result = & curl.exe --noproxy "*" --ssl-no-revoke @CurlArgs 2>&1
  $code = $LASTEXITCODE
  return @{ Code = $code; Output = ($result -join "`n") }
}

$pass = 0; $fail = 0
function Assert-True($name, $condition) {
  if ($condition) { Write-Host "PASS  $name"; $script:pass++ }
  else { Write-Host "FAIL  $name"; $script:fail++ }
}

Write-Host "===== LAB 4 - Secure Channel verification ====="
Write-Host "CA: $Ca"

# --- Positive ---
Write-Host "`n-- POSITIVE --"
Assert-True "CA file exists" (Test-Path $Ca)
$cert = Invoke-Curl @("--cacert", $Ca, "-s", "-o", "NUL", "-w", "%{http_code}", "${Web}/")
Assert-True "Web HTTPS with CA returns 200" ($cert.Code -eq 0 -and $cert.Output.Trim() -eq "200")
$gw = Invoke-Curl @("--cacert", $Ca, "-s", "-o", "NUL", "-w", "%{http_code}", "${Gateway}/api/catalog/products")
Assert-True "Gateway HTTPS with CA returns 200" ($gw.Code -eq 0 -and $gw.Output -eq "200")
$headers = Invoke-Curl @("--cacert", $Ca, "-s", "-D", "-", "-o", "NUL", "${Web}/")
Assert-True "HSTS header present" ($headers.Output -match "Strict-Transport-Security")
Assert-True "Secure cookie present" ($headers.Output -match "Secure")
$reg = Invoke-Curl @("--cacert", $Ca, "-s", "-D", "-", "-o", "NUL", "-X", "POST",
  "-d", ("name=Cliente+Seguro&email=lab4-" + [DateTimeOffset]::Now.ToUnixTimeSeconds() + "@kanasta.local&phone=3001234567&address=Calle+1&password=kanasta123&password2=kanasta123&volver=/"),
  "${Web}/registro")
Assert-True "Registration issues Secure kanasta_token cookie" ($reg.Output -match "kanasta_token=.*Secure")
$redirect = Invoke-Curl @("-s", "-o", "NUL", "-D", "-", "http://localhost:8080/")
Assert-True "HTTP redirects to HTTPS (301)" ($redirect.Output -match "301" -and $redirect.Output -match "https://localhost:8443")
$admin = docker compose -f codigo/docker-compose.yml exec -T admin-desktop python3 -c "from app.api import Gateway; g=Gateway(); print(g.store()['name'])" 2>&1
Assert-True "Admin desktop reaches gateway over HTTPS with CA" ($admin -match "Mercado El Vecino")

# --- Negative (denied) ---
Write-Host "`n-- NEGATIVE (denied) --"
$noCa = Invoke-Curl @("-s", "-o", "NUL", "-w", "%{http_code}", "${Web}/")
Assert-True "Web HTTPS without CA is rejected" ($noCa.Code -ne 0)
$noCaGw = Invoke-Curl @("-s", "-o", "NUL", "-w", "%{http_code}", "${Gateway}/api/catalog/products")
Assert-True "Gateway HTTPS without CA is rejected" ($noCaGw.Code -ne 0)
$evil = Invoke-Curl @("--cacert", $Ca, "--resolve", "kanasta.evil:8443:127.0.0.1", "-s", "-o", "NUL", "-w", "%{http_code}", "https://kanasta.evil:8443/")
Assert-True "Hostname not in certificate is rejected" ($evil.Code -ne 0)
$plain = Invoke-Curl @("-s", "-o", "NUL", "-w", "%{http_code}", "http://localhost:9443/api/catalog/products")
Assert-True "Plain HTTP to the TLS port is not served (not 200)" ($plain.Output -ne "200")

Write-Host "`n===== RESULT: $pass passed, $fail failed ====="
if ($fail -gt 0) { exit 1 }