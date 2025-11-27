# RUG Scraper (login, consulta y guardado en MySQL)

Este proyecto automatiza:
- Login al portal RUG (`https://rug.economia.gob.mx/Rug/home/login.do?`).
- Ejecución de una consulta (por folio, otorgante o descripción de bienes) y extracción de la tabla de resultados.
- Apertura del detalle de cada resultado y extracción de sus campos.
- Persistencia de resultados y detalles en tablas MySQL (`rug_results` y `rug_details`).

Requisitos:
- Python 3.9+.
- Google Chrome instalado (Selenium usará Chrome). 
- Acceso a un servidor MySQL y credenciales.

Configuración inicial:
1) Crear y activar entorno virtual.
   - Windows:
     - `python -m venv .venv`
     - `.venv\Scripts\activate`
   - Instalar dependencias:
     - `pip install -r requirements.txt`

2) Configurar variables en `.env` (copiar de `.env.example`):
   - `DB_URL` (formato: `mysql+pymysql://usuario:password@host:puerto/base?charset=utf8mb4`).
   - `RUG_USERNAME`, `RUG_PASSWORD` (si deseas login automático; si hay CAPTCHA, usa login manual).
   - `HEADLESS` (`true`/`false`). En `false` podrás interactuar con el navegador.
   - `FAST_MODE` (`true`/`false`). En `true` bloquea imágenes, usa `pageLoadStrategy=eager` y reduce esperas para acelerar login/búsqueda.
   - `SKIP_MENU` (`true`/`false`). Si `true`, navega directo a `/Rug/home/busqueda.do` evitando clicks del menú.
   - `SEARCH_MODE` (`folio`, `otorgante` o `desc_bienes`).
   - `SEARCH_FOLIO`, `SEARCH_OTORGANTE` o `SEARCH_DESC_BIENES` según el modo.

3) Preparar MySQL (ejemplo):
   - Crear base: `CREATE DATABASE rug CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;`
   - Usuario (opcional): `CREATE USER 'rug_user'@'%' IDENTIFIED BY 'tu_password';`
   - Permisos: `GRANT ALL PRIVILEGES ON rug.* TO 'rug_user'@'%'; FLUSH PRIVILEGES;`
   - `.env`: `DB_URL=mysql+pymysql://rug_user:tu_password@localhost:3306/rug?charset=utf8mb4`

Ejecución:
- Consulta por folio: `python main.py --folio 1234567890`
- Consulta por otorgante: `python main.py --otorgante "Nombre del otorgante"`
- Consulta por descripción de bienes: `python main.py --desc-bienes "3AP10801CL010251"`
- Si no pasas argumentos, tomará `SEARCH_MODE` y valores del `.env`.

Servidor de sesión (endpoint externo):
- Arranca el servidor que mantiene una sesión viva y expone endpoints HTTP:
  - `python session_server.py`
  - Endpoints:
    - `GET /status` → estado de sesión.
    - `POST /search` con JSON `{ "mode": "folio|otorgante|desc_bienes", "value": "...", "store": true, "refresh": false, "upsert": true }`
      - `store` (bool, opcional): si `true`, persiste en DB.
      - `refresh` (bool, opcional): fuerza re-login/refresh de sesión.
      - `upsert` (bool, opcional, por defecto `true`):
        - `true`: upsert en `rug_summary` y `rug_detail_structured` (actualiza si existe).
        - `false`: solo insert si no existe; ignora duplicados ya presentes.
      - Respuesta incluye contadores de insert/upsert y `*_skipped_existing` cuando `upsert=false`.
  - Usa la misma sesión de navegador entre llamadas; ideal para consultas repetidas. Respeta `FAST_MODE` del `.env`.

Notas importantes:
- El login de RUG puede incluir CAPTCHA u otros controles anti-bot. El script soporta:
  - Intento de login automático (si los selectores estándar están disponibles).
  - Fallback de login manual: se abre Chrome, tú haces login y luego el script continúa.
- Los selectores del portal pueden cambiar. El scraper usa heurísticas (XPaths y búsquedas por texto) para localizar campos de "Folio" y el botón "Buscar". Si cambian, ajusta `rug_scraper/rug_bot.py`.
- Con `FAST_MODE=true` se aplican optimizaciones de navegador y timeouts más cortos; si el portal tarda en responder, el scraper puede reintentar con heurísticas minimizadas.

Tablas:
- `rug_results`: fila por cada resultado en la lista (incluye algunos campos comunes + `raw_json`).
- `rug_details`: fila por cada detalle abierto (clave-valor extraídas + `raw_json`).

Limitaciones y responsabilidad:
- Úsalo conforme a términos del sitio y respetando protección de datos personales. Este proyecto es con fines técnicos. 
- Evita cargas excesivas al sitio. Considera añadir demoras si haces scraping intensivo.