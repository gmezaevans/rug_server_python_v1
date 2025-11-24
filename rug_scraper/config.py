from dataclasses import dataclass
from urllib.parse import urlparse
from dotenv import load_dotenv
import os


@dataclass
class Config:
    rug_username: str | None
    rug_password: str | None
    db_url: str
    headless: bool
    record: bool
    fast_mode: bool
    skip_menu: bool
    force_refresh: bool
    search_mode: str | None
    search_folio: str | None
    search_otorgante: str | None
    search_desc_bienes: str | None
    rug_base_url: str
    rug_login_url: str
    chrome_binary: str | None


def str2bool(val: str | None) -> bool:
    if val is None:
        return True
    return val.strip().lower() in {"1", "true", "t", "yes", "y"}


def load_config() -> Config:
    load_dotenv()
    rug_username = os.getenv("RUG_USERNAME") or None
    rug_password = os.getenv("RUG_PASSWORD") or None
    db_url = os.getenv("DB_URL")
    headless = str2bool(os.getenv("HEADLESS", "true"))
    record = str2bool(os.getenv("RECORD", "false"))
    fast_mode = str2bool(os.getenv("FAST_MODE", "false"))
    skip_menu = str2bool(os.getenv("SKIP_MENU", "false"))
    force_refresh = str2bool(os.getenv("FORCE_REFRESH", "false"))
    search_mode = os.getenv("SEARCH_MODE") or None
    search_folio = os.getenv("SEARCH_FOLIO") or None
    search_otorgante = os.getenv("SEARCH_OTORGANTE") or None
    search_desc_bienes = os.getenv("SEARCH_DESC_BIENES") or None
    rug_base_url = (os.getenv("RUG_BASE_URL", "https://rug.economia.gob.mx")).strip()
    rug_login_url = (os.getenv("RUG_LOGIN_URL", "https://rug.economia.gob.mx/Rug/home/login.do?")).strip()
    chrome_binary = os.getenv("CHROME_BINARY") or None

    # Sanitización de URLs: si no son http(s) o se ven inválidas (p.ej. 'data:'), usar valores por defecto
    def _sanitize(url: str, default: str) -> str:
        try:
            parsed = urlparse(url)
            if parsed.scheme in ("http", "https"):
                return url
        except Exception:
            pass
        return default

    rug_base_url = _sanitize(rug_base_url, "https://rug.economia.gob.mx")
    rug_login_url = _sanitize(rug_login_url, "https://rug.economia.gob.mx/Rug/home/login.do?")

    if not db_url:
        raise ValueError("DB_URL es obligatorio y no está definido en .env")

    return Config(
        rug_username=rug_username,
        rug_password=rug_password,
        db_url=db_url,
        headless=headless,
        record=record,
        fast_mode=fast_mode,
        skip_menu=skip_menu,
        force_refresh=force_refresh,
        search_mode=search_mode,
        search_folio=search_folio,
        search_otorgante=search_otorgante,
        search_desc_bienes=search_desc_bienes,
        rug_base_url=rug_base_url,
        rug_login_url=rug_login_url,
        chrome_binary=chrome_binary,
    )