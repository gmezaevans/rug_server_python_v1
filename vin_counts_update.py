import argparse
import csv
from sqlalchemy import text
from datetime import datetime

from rug_scraper.config import load_config
from rug_scraper.db import make_engine, ensure_schema
from rug_scraper.db import make_session
from rug_scraper.db import VINUpload, DetailStructured, ResultSummary
from rug_scraper.db import find_structured_by_desc
from rug_scraper.db import insert_vin_desc_match_if_absent
from rug_scraper.db import ensure_vin_uploads_status_column, update_vin_status
from rug_scraper.rug_bot import RUGBot




def ensure_vin_counts_column(engine):
    """Asegura la columna vin_details_count en vin_uploads (INT DEFAULT 0)."""
    try:
        with engine.connect() as conn:
            row = conn.execute(text("SHOW COLUMNS FROM vin_uploads LIKE 'vin_details_count'"))
            if row.fetchone() is None:
                conn.execute(text("ALTER TABLE vin_uploads ADD COLUMN vin_details_count INT NULL DEFAULT 0"))
    except Exception:
        # No romper si el motor no admite SHOW COLUMNS (aunque en MySQL sí)
        pass


def _counts_subquery() -> str:
    return (
        "SELECT dv.vin AS vin_raw, COUNT(*) AS cnt\n"
        "FROM rug_detail_vins dv\n"
        "GROUP BY dv.vin"
    )


def preview_counts(engine, batch_folio: str | None, limit: int):
    """Muestra ejemplos de conteos de VIN aplicados a vin_uploads (estricto, sin normalización)."""
    sql = (
        "SELECT v.vin AS upload_vin, COALESCE(c.cnt, 0) AS count_in_details\n"
        "FROM vin_uploads v\n"
        "LEFT JOIN (\n"
        f"  {_counts_subquery()}\n"
        ") c ON v.vin = c.vin_raw\n"
        "WHERE v.vin IS NOT NULL AND LENGTH(TRIM(v.vin)) > 0\n"
    )
    params = {}
    if batch_folio:
        sql += "  AND v.batch_folio = :bf\n"
        params["bf"] = batch_folio
    sql += "ORDER BY c.cnt DESC, v.vin ASC\n"
    # MySQL/MariaDB no acepta bound parameter en LIMIT; inlinéalo
    sql += f"LIMIT {int(limit)}"

    with engine.connect() as conn:
        rows = conn.execute(text(sql), params).fetchall()
        print(f"Preview de {len(rows)} filas (ordenadas por mayor conteo):")
        for r in rows:
            print({"vin": r[0], "count_in_details": int(r[1] or 0)})


def apply_update(engine, batch_folio: str | None) -> int:
    """Actualiza vin_uploads.vin_details_count con conteos estrictos (sin normalización)."""
    sql = (
        "UPDATE vin_uploads v\n"
        "LEFT JOIN (\n"
        f"  {_counts_subquery()}\n"
        ") c ON v.vin = c.vin_raw\n"
        "SET v.vin_details_count = COALESCE(c.cnt, 0)\n"
        "WHERE v.vin IS NOT NULL AND LENGTH(TRIM(v.vin)) > 0\n"
    )
    params = {}
    if batch_folio:
        sql += "  AND v.batch_folio = :bf\n"
        params["bf"] = batch_folio

    # Ejecutar en transacción
    with engine.begin() as conn:
        res = conn.execute(text(sql), params)
        # rowcount puede reflejar filas tocadas (no siempre exactas si SET asigna mismo valor)
        return int(res.rowcount or 0)


def download_filtered(engine, batch_folio: str | None, fmt: str, out_path: str | None) -> str:
    """Descarga registros de vin_uploads con vin_details_count>0 en CSV o XLSX."""
    sql = (
        "SELECT id, batch_folio, dealer_brand, manufacturer, model, model_year, "
        "origination_state_dealer, customer_state, vin, "
        "matched_numero_garantia, matched_fecha_inscripcion, matched_fecha_ultimo_asiento, "
        "matched_nombre_acreedor, matched_nombre_otorgante, matched_fecha_asiento, "
        "vin_details_count, created_at "
        "FROM vin_uploads "
        "WHERE vin_details_count IS NOT NULL AND vin_details_count > 0 "
    )
    params = {}
    if batch_folio:
        sql += "AND batch_folio = :bf "
        params["bf"] = batch_folio
    sql += "ORDER BY batch_folio ASC, vin ASC"

    headers = [
        "id","batch_folio","dealer_brand","manufacturer","model","model_year",
        "origination_state_dealer","customer_state","vin",
        "matched_numero_garantia","matched_fecha_inscripcion","matched_fecha_ultimo_asiento",
        "matched_nombre_acreedor","matched_nombre_otorgante","matched_fecha_asiento",
        "vin_details_count","created_at"
    ]

    with engine.connect() as conn:
        res = conn.execute(text(sql), params)
        rows = res.mappings().all()

    if not out_path:
        ts = datetime.now().strftime("%Y%m%d-%H%M%S")
        scope = (batch_folio or "ALL").replace("/", "_")
        ext = "xlsx" if fmt == "xlsx" else "csv"
        out_path = f"vin_uploads_gt0_{scope}_{ts}.{ext}"

    def _row_values(r: dict):
        created = r.get("created_at")
        created_s = created.isoformat() if hasattr(created, "isoformat") else (str(created) if created is not None else "")
        return [
            r.get("id"), r.get("batch_folio"), r.get("dealer_brand"), r.get("manufacturer"), r.get("model"), r.get("model_year"),
            r.get("origination_state_dealer"), r.get("customer_state"), r.get("vin"),
            r.get("matched_numero_garantia"), r.get("matched_fecha_inscripcion"), r.get("matched_fecha_ultimo_asiento"),
            r.get("matched_nombre_acreedor"), r.get("matched_nombre_otorgante"), r.get("matched_fecha_asiento"),
            int(r.get("vin_details_count") or 0), created_s
        ]

    if fmt == "csv":
        with open(out_path, "w", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            w.writerow(headers)
            for r in rows:
                w.writerow(_row_values(r))
        print(f"[OK] Exportadas {len(rows)} filas a CSV: {out_path}")
        return out_path
    else:
        try:
            from openpyxl import Workbook
        except Exception:
            # Fallback a CSV si openpyxl no está disponible
            alt_out = out_path.rsplit(".", 1)[0] + ".csv"
            with open(alt_out, "w", newline="", encoding="utf-8") as f:
                w = csv.writer(f)
                w.writerow(headers)
                for r in rows:
                    w.writerow(_row_values(r))
            print(f"[WARN] openpyxl no disponible. Exportado CSV: {alt_out}")
            return alt_out
        wb = Workbook()
        ws = wb.active
        ws.title = "vin_uploads_gt0"
        ws.append(headers)
        for r in rows:
            ws.append(_row_values(r))
        wb.save(out_path)
        print(f"[OK] Exportadas {len(rows)} filas a XLSX: {out_path}")
        return out_path

def scrape_link_by_desc(engine, batch_folio: str | None, limit: int | None = None, vin_filter: str | None = None) -> int:
    """Usa sesión abierta del RUG para buscar cada VIN en el campo 'desc_bienes' (scraping),
    y registra coincidencias en vin_desc_matches sin consultar páginas de detalle.

    - Itera vin_uploads (opcionalmente filtrado por batch_folio y limit).
    - Para cada VIN, navega a consulta y usa RUGBot.search_by_desc_bienes(VIN).
    - Extrae claves relevantes de cada fila (numero_garantia, fecha_inscripcion, otorgante/acreedor).
    - Inserta en vin_desc_matches; si no existe en rug_summary, marca detalle_faltante=True.
    """
    cfg = load_config()
    engine = make_engine(cfg.db_url)
    ensure_schema(engine)
    ensure_vin_uploads_status_column(engine)
    session = make_session(engine)

    def _normalize(s: str) -> str:
        try:
            import unicodedata
            return ''.join(c for c in unicodedata.normalize('NFD', s or '') if unicodedata.category(c) != 'Mn').strip().lower()
        except Exception:
            return (s or '').strip().lower()

    def _contains_all(nk: str, *tokens) -> bool:
        for tok in tokens:
            if isinstance(tok, tuple):
                if not any(t in nk for t in tok):
                    return False
            else:
                if tok not in nk:
                    return False
        return True

    def _pick(row: dict, *tokens):
        index = { _normalize(k): v for k, v in row.items() }
        for nk, v in index.items():
            if _contains_all(nk, *tokens):
                return v
        return None

    bot = RUGBot(headless=cfg.headless, base_url=cfg.rug_base_url, login_url=cfg.rug_login_url, chrome_binary=cfg.chrome_binary, record=cfg.record, fast_mode=cfg.fast_mode, skip_menu=cfg.skip_menu)
    inserted = 0
    try:
        logged = bot.login(cfg.rug_username, cfg.rug_password, allow_manual=True)
        if not logged:
            raise RuntimeError("No fue posible iniciar sesión en RUG (manual/automático).")

        q = session.query(VINUpload).filter(VINUpload.vin.isnot(None), VINUpload.status.is_(None))
        if batch_folio:
            q = q.filter(VINUpload.batch_folio == batch_folio)
        if vin_filter:
            q = q.filter(VINUpload.vin == vin_filter)
        q = q.order_by(VINUpload.batch_folio.asc(), VINUpload.vin.asc())
        if limit:
            q = q.limit(limit)
        uploads = q.all()

        for vu in uploads:
            vin = (vu.vin or '').strip()
            if not vin:
                continue
            vin_start = datetime.now()
            print(f"[VIN-START] vin={vin} t={vin_start.isoformat()}")
            rows = []
            try:
                rows = bot.search_by_desc_bienes(vin)
                vin_end = datetime.now()
                vin_elapsed = (vin_end - vin_start).total_seconds()
                print(f"[VIN-END] vin={vin} t={vin_end.isoformat()} rows={len(rows)} elapsed={vin_elapsed:.3f}s")
            except Exception as e:
                vin_end = datetime.now()
                vin_elapsed = (vin_end - vin_start).total_seconds()
                print(f"[VIN-ERROR] vin={vin} t={vin_end.isoformat()} elapsed={vin_elapsed:.3f}s error={e}")
                err_msg = str(e)
                status = "no_result" if "No se encontró tabla de resultados" in err_msg else "error"
                update_vin_status(session, vu.batch_folio, vin, status)
                session.commit()
                continue
            if not rows:
                print(f"[VIN-INSERT] vin={vin} inserted=0")
                update_vin_status(session, vu.batch_folio, vin, "no_result")
                session.commit()
                continue

            inserted_for_vin = 0
            for row in rows:
                numero_garantia = _pick(row, ("numero","número"), "garant")
                if not numero_garantia:
                    # Fallback por columnas posicionales si faltan encabezados estándar
                    numero_garantia = row.get('Numero de Garantia') or row.get('Número de Garantía') or row.get('col_0')
                if not numero_garantia:
                    continue

                fecha_inscripcion = _pick(row, "fecha", "inscrip")
                folio_electronico = _pick(row, "folio", ("elect","mercantil"))
                nombre_otorgante = _pick(row, "otorgante") or _pick(row, "deudor")
                nombre_acreedor = _pick(row, "acreedor")

                # Comprobar existencia en rug_summary por numero_garantia
                has_summary = session.query(ResultSummary.id).filter(ResultSummary.numero_garantia == numero_garantia).first() is not None

                match_row = {
                    "batch_folio": vu.batch_folio,
                    "vin": vin,
                    "numero_garantia": numero_garantia,
                    "fecha_inscripcion": fecha_inscripcion,
                    "fecha_ultimo_asiento": None,
                    "nombre_acreedor": nombre_acreedor,
                    "nombre_otorgante": nombre_otorgante,
                    "fecha_asiento": None,
                    "detalle_faltante": (not has_summary),
                    "structured_id": None,
                    "folio_electronico": folio_electronico,
                }
                r = insert_vin_desc_match_if_absent(session, match_row)
                if r is not None:
                    inserted_for_vin += 1
                    inserted += 1
            print(f"[VIN-INSERT] vin={vin} inserted={inserted_for_vin}")
            # Marcar estado según resultado
            update_vin_status(session, vu.batch_folio, vin, "ok" if inserted_for_vin > 0 else "no_result")
            session.commit()
        print(f"[OK] Insertados {inserted} vínculos (scraping desc_bienes) en vin_desc_matches")
        return inserted
    except Exception as e:
        session.rollback()
        print(f"[ERROR] Fallo en scrape_link_by_desc: {e}")
        return 0
    finally:
        try:
            bot.close()
        except Exception:
            pass
        session.close()


def link_by_desc(engine, batch_folio: str | None, limit: int | None = None, vin_filter: str | None = None) -> int:
    """Busca VINs en vin_uploads y vincula por coincidencias en descripcion_bienes.
    Inserta en vin_desc_matches: vin + datos de garantías relacionadas.
    Si la garantía no existe en rug_summary, marca detalle_faltante=True (sin consultar detalle remoto).
    """
    session = make_session(engine)
    try:
        ensure_vin_uploads_status_column(engine)
        q = session.query(VINUpload).filter(VINUpload.vin.isnot(None), VINUpload.status.is_(None))
        if batch_folio:
            q = q.filter(VINUpload.batch_folio == batch_folio)
        if vin_filter:
            q = q.filter(VINUpload.vin == vin_filter)
        q = q.order_by(VINUpload.batch_folio.asc(), VINUpload.vin.asc())
        if limit:
            q = q.limit(limit)
        uploads = q.all()
        inserted = 0

        # Procesar cada VIN
        for vu in uploads:
            vin = (vu.vin or '').strip()
            if not vin:
                continue
            vin_start = datetime.now()
            print(f"[VIN-START] vin={vin} t={vin_start.isoformat()}")
            try:
                matches = find_structured_by_desc(session, vin)
            except Exception as e:
                vin_end = datetime.now()
                vin_elapsed = (vin_end - vin_start).total_seconds()
                print(f"[VIN-ERROR] vin={vin} t={vin_end.isoformat()} elapsed={vin_elapsed:.3f}s error={e}")
                update_vin_status(session, vu.batch_folio, vin, "error")
                session.commit()
                continue
            vin_end = datetime.now()
            vin_elapsed = (vin_end - vin_start).total_seconds()
            print(f"[VIN-END] vin={vin} t={vin_end.isoformat()} rows={len(matches)} elapsed={vin_elapsed:.3f}s")
            if not matches:
                print(f"[VIN-INSERT] vin={vin} inserted=0")
                update_vin_status(session, vu.batch_folio, vin, "no_result")
                session.commit()
                continue
            inserted_for_vin = 0
            for ds in matches:
                # Comprobar existencia en rug_summary por numero_garantia
                ng = ds.numero_garantia
                has_summary = session.query(ResultSummary.id).filter(ResultSummary.numero_garantia == ng).first() is not None
                match_row = {
                    "batch_folio": vu.batch_folio,
                    "vin": vin,
                    "numero_garantia": ng,
                    "fecha_inscripcion": ds.fecha_inscripcion,
                    "fecha_ultimo_asiento": ds.fecha_ultimo_asiento,
                    "nombre_acreedor": ds.nombre_acreedor,
                    "nombre_otorgante": ds.otorgante_nombre,
                    "fecha_asiento": ds.fecha_asiento,
                    "detalle_faltante": (not has_summary),
                    "structured_id": ds.id,
                }
                r = insert_vin_desc_match_if_absent(session, match_row)
                if r is not None:
                    inserted_for_vin += 1
                    inserted += 1
            print(f"[VIN-INSERT] vin={vin} inserted={inserted_for_vin}")
            # Marcar estado según resultado
            update_vin_status(session, vu.batch_folio, vin, "ok" if inserted_for_vin > 0 else "no_result")
            session.commit()
        print(f"[OK] Insertados {inserted} vínculos en vin_desc_matches")
        return inserted
    except Exception as e:
        session.rollback()
        print(f"[ERROR] Fallo en link_by_desc: {e}")
        return 0
    finally:
        session.close()


def main():
    start = datetime.now()
    print(f"[START] {start.isoformat()}")
    try:
        ap = argparse.ArgumentParser(description="Actualiza vin_uploads.vin_details_count con conteos desde rug_detail_vins")
        ap.add_argument("--batch-folio", dest="batch_folio", help="Opcional: restringir a un batch_folio", default=None)
        ap.add_argument("--preview", type=int, help="Muestra ejemplos antes de aplicar (N filas)", default=None)
        ap.add_argument("--apply", action="store_true", help="Aplicar actualización a la tabla vin_uploads")
        ap.add_argument("--download", choices=["csv","xlsx"], help="Descargar vin_uploads con vin_details_count>0 en CSV/XLSX", default=None)
        ap.add_argument("--out", help="Ruta de salida del archivo descargado (opcional)", default=None)
        # Nuevo modo: vinculación por descripción de bienes
        ap.add_argument("--link-desc", action="store_true", help="Buscar por descripcion_bienes y registrar coincidencias en vin_desc_matches")
        ap.add_argument("--scrape-link-desc", action="store_true", help="Usar sesión RUG y scraping en 'desc_bienes' para vincular VINs a garantías")
        ap.add_argument("--limit", type=int, help="Limitar cantidad de VINs a procesar en --link-desc/--scrape-link-desc", default=None)
        ap.add_argument("--vin", dest="vin_filter", help="Procesar solo este VIN", default=None)
        args = ap.parse_args()

        cfg = load_config()
        engine = make_engine(cfg.db_url)
        ensure_schema(engine)
        ensure_vin_counts_column(engine)

        if args.preview:
            preview_counts(engine, args.batch_folio, args.preview)

        if args.apply:
            affected = apply_update(engine, args.batch_folio)
            print(f"[OK] vin_uploads actualizada: filas afectadas={affected}")

        if args.download:
            out_file = download_filtered(engine, args.batch_folio, args.download, args.out)
            print(f"[OK] Descarga generada: {out_file}")

        if args.link_desc:
            inserted = link_by_desc(engine, args.batch_folio, args.limit, args.vin_filter)
            print(f"[OK] Vinculación por descripción completada. Registros insertados={inserted}")

        if args.scrape_link_desc:
            inserted = scrape_link_by_desc(engine, args.batch_folio, args.limit, args.vin_filter)
            print(f"[OK] Vinculación por scraping desc_bienes completada. Registros insertados={inserted}")
    finally:
        end = datetime.now()
        elapsed = (end - start).total_seconds()
        print(f"[END] {end.isoformat()} (duración {elapsed:.3f}s)")


if __name__ == "__main__":
    main()