param(
  [string]$File = "vin_24112025.txt",
  [string]$Url = "http://200.0.0.95:8000/vin_upload",
  [string]$BatchFolio = ""
)

if (-not (Test-Path -Path $File)) {
  Write-Error "Archivo no encontrado: $File"
  exit 1
}

# Si no se especifica batch_folio, generar uno
$batch = $BatchFolio
if ([string]::IsNullOrWhiteSpace($batch)) {
  $ts = Get-Date -Format "yyyyMMddHHmmss"
  $batch = "VINBATCH-API-$ts"
}

Write-Output ("Usando batch_folio: {0}" -f $batch)
Write-Output ("Usando URL: {0}" -f $Url)

Get-Content -Path $File | ForEach-Object {
  $vin = $_.Trim()
  if ($vin) {
    $body = @{ vin = $vin; batch_folio = $batch } | ConvertTo-Json
    try {
      $resp = Invoke-RestMethod -Uri $Url -Method Post -ContentType 'application/json' -Body $body -ErrorAction Stop
      if ($resp.ok) { Write-Output ("{0} -> OK" -f $vin) }
      else { Write-Warning ("{0} -> ERROR: {1}" -f $vin, $resp.error) }
    } catch {
      $msg = $_.Exception.Message
      $statusCode = $null
      try { $statusCode = $_.Exception.Response.StatusCode.value__ } catch {}
      $statusText = if ($null -eq $statusCode) { "" } else { $statusCode }
      Write-Warning ("{0} -> HTTP ERROR ({1}): {2}" -f $vin, $statusText, $msg)

      # Si es 404 en /vin_upload, reintenta con /vin/register
      if ($statusCode -eq 404 -and $Url -match "/vin_upload/?$") {
        $altUrl = $Url -replace "/vin_upload/?$", "/vin/register"
        Write-Output ("Reintentando en: {0}" -f $altUrl)
        try {
          $resp2 = Invoke-RestMethod -Uri $altUrl -Method Post -ContentType 'application/json' -Body $body -ErrorAction Stop
          if ($resp2.ok) { Write-Output ("{0} -> OK (via /vin/register)" -f $vin) }
          else { Write-Warning ("{0} -> ERROR (via /vin/register): {1}" -f $vin, $resp2.error) }
        } catch {
          Write-Warning ("{0} -> HTTP ERROR en /vin/register: {1}" -f $vin, $_.Exception.Message)
        }
      }
    }
  }
}

Write-Output ("Carga completada para batch_folio: {0}" -f $batch)