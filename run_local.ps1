  $file = "vin_24112025.txt"
  $url = "http://localhost:8000/search_local"
  Get-Content $file | ForEach-Object {
    $vin = $_.Trim()
    if ($vin -ne "") {
      $body = @{ mode = "desc_bienes"; value = $vin; limit = 100 } | ConvertTo-Json
      Invoke-RestMethod -Uri $url -Method Post -ContentType 'application/json' -Body $body
    }
  }