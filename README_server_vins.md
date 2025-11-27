# RUG Session Server y Consulta de VINs

Este documento explica cómo:
- Crear y activar un entorno virtual de Python
- Iniciar el servidor de sesión (`session_server.py`)
- Consultar una lista de VINs desde un archivo `.txt` contra la base local (`/search_local`)
- Consultar la misma lista de VINs con búsqueda remota en el RUG (`/search`)

## Prerrequisitos

- Python 3.10+ instalado
- Dependencias del proyecto: `pip install -r requirements.txt`
- Base de datos accesible (MySQL/MariaDB) y cadena de conexión
- Credenciales del RUG si usarás la búsqueda remota

## Configuración

1. Copia `.env.example` a `.env` y completa variables necesarias:
   
   ```
   DB_URL=mysql+pymysql://usuario:password@host:puerto/base
   RUG_USER=tu_usuario_rug
   RUG_PASS=tu_password_rug
   FAST_MODE=true
   HEADLESS=true
   ```

2. (Opcional) Ajusta puertos/firewall para permitir acceso a `http://localhost:8000/`.

## Entorno Virtual (Windows PowerShell)

- Crear y activar venv:
  
  ```powershell
  python -m venv .venv
  .\.venv\Scripts\Activate.ps1
  pip install -r requirements.txt
  ```

- En Linux/macOS:
  
  ```bash
  python3 -m venv .venv
  source .venv/bin/activate
  pip install -r requirements.txt
  ```

## Iniciar el servidor

- Ejecuta el servidor:
  
  ```powershell
  python session_server.py
  ```
  
  Por defecto escucha en `http://0.0.0.0:8000/`. Puedes verificar:
  
  ```
  GET http://localhost:8000/status
  ```

## Archivo de VINs de ejemplo

Crea un archivo `vin2.txt` con un VIN por línea (17 caracteres alfanuméricos, en mayúsculas):

```
3N1CK3CEXRL223309
...
```

## Consultar VINs (BD Local)

Usa el endpoint `POST /search_local` para consultar la base local sin scraping remoto.

- PowerShell (Windows) para iterar el `vin2.txt`:
  
  ```powershell
  $file = "vin2.txt"
  $url = "http://localhost:8000/search_local"
  Get-Content $file | ForEach-Object {
    $vin = $_.Trim()
    if ($vin -ne "") {
      $body = @{ mode = "desc_bienes"; value = $vin; limit = 100 } | ConvertTo-Json
      Invoke-RestMethod -Uri $url -Method Post -ContentType 'application/json' -Body $body
    }
  }
  ```

- Respuesta esperada: JSON con resultados locales. No requiere credenciales RUG. Úsalo para validar lo que ya está persistido.

## Consultar VINs (RUG Remoto)

Usa el endpoint `POST /search` para realizar scraping remoto y, opcionalmente, persistir resultados.

- PowerShell (Windows):
  
  ```powershell
  $file = "vin2.txt"
  $url = "http://localhost:8000/search"
  Get-Content $file | ForEach-Object {
    $vin = $_.Trim()
    if ($vin -ne "") {
      $body = @{ mode = "desc_bienes"; value = $vin; store = $true; upsert = $false } | ConvertTo-Json
      Invoke-RestMethod -Uri $url -Method Post -ContentType 'application/json' -Body $body
    }
  }
  ```

- Bash (Linux/macOS) usando el script incluido:
  
  ```bash
  ./traeMarcas.sh vin2.txt
  ```
  
  Este script envía `{"mode":"desc_bienes","value":"<VIN>","upsert":false}` a `POST /search` con `Content-Type: application/json`.

### Parámetros clave

- `mode`: debe ser `"desc_bienes"` para búsqueda por descripción.
- `value`: el VIN (texto de búsqueda).
- `store`: `true` para persistir resultados en tablas locales.
- `upsert`: `true` actualiza si existe; `false` inserta solo nuevos (salta duplicados).

## Endpoints disponibles

- `GET /status` — estado de sesión y configuración.
- `POST /search` — búsqueda remota (RUG) con opciones de persistencia.
- `POST /search_local` — búsqueda local en tablas ya persistidas.
- `POST /vin_upload` — registra un VIN en `vin_uploads` (requiere `vin`).
- `POST /vin_desc/complete_missing` — completa detalles faltantes para coincidencias VIN en `vin_desc_matches`.

## Notas y solución de problemas

- Si `POST /search` devuelve `online: false`, revisa `RUG_USER`/`RUG_PASS` en `.env` y vuelve a iniciar el servidor.
- Asegura que los VINs en el `.txt` no tengan espacios ni saltos de línea tipo Windows (`\r`). Si usas Bash, el script ya elimina `\r`.
- Usa `--data-raw` en `curl` al enviar JSON para evitar que se corrompa el payload.
- La búsqueda local (`/search_local`) no hace scraping y es rápida; la remota (`/search`) depende del RUG y puede ser más lenta.

## Siguientes pasos útiles

- Extraer VINs automáticamente desde descripciones: `python vin_extract_from_db.py --only-missing`
- Recalcular conteos en `vin_uploads`: `python vin_counts_update.py`
- Vincular y actualizar coincidencias masivas en `vin_uploads`: `python vin_merge_proc.py --batch-folio <FOLIO> --apply`

## Subir VINs desde archivo a `vin_uploads`

Si tienes un `.txt` con un VIN por línea (por ejemplo `vin_24112025.txt`), puedes registrarlos en `vin_uploads` para iniciar flujos de vinculación y conteo.

- PowerShell (Windows) usando el helper `upload_vins.ps1`:

  ```powershell
  # Carga VINs y usa un batch_folio generado automáticamente
  .\upload_vins.ps1 -File "vin_24112025.txt"

  # O especifica tu propio batch_folio
  .\upload_vins.ps1 -File "vin_24112025.txt" -BatchFolio "VINBATCH-CLIENTE-24112025"
  ```

- Alternativa PowerShell sin script auxiliar (llamando al endpoint):

  ```powershell
  $file = "vin_24112025.txt"
  $url = "http://localhost:8000/vin_upload"
  $batch = "VINBATCH-API-" + (Get-Date -Format "yyyyMMddHHmmss")
  Get-Content $file | ForEach-Object {
    $vin = $_.Trim()
    if ($vin) {
      $body = @{ vin = $vin; batch_folio = $batch } | ConvertTo-Json
      Invoke-RestMethod -Uri $url -Method Post -ContentType 'application/json' -Body $body
    }
  }
  "Batch folio: $batch"
  ```

- Tras la carga, puedes:
  - Vincular por descripción: `python vin_counts_update.py --link-desc --batch-folio <FOLIO> --limit 100`
  - Scraping y vinculación por descripción: `python vin_counts_update.py --scrape-link-desc --batch-folio <FOLIO> --limit 100`
  - Aplicar coincidencias a `matched_*`: `python vin_merge_proc.py --batch-folio <FOLIO> --preview` y luego `--apply`