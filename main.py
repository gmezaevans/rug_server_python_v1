import argparse
import sys
from datetime import datetime

from rug_scraper.config import load_config
from rug_scraper.db import (
    make_engine,
    make_session,
    ensure_schema,
    ensure_extra_columns,
    backfill_search_desc_bienes,
    insert_result,
    insert_detail,
    insert_summary_row,
    insert_detail_structured,
    insert_cobro_items,
    upsert_summary_row,
    upsert_detail_structured,
    find_structured_by_desc,
)
from rug_scraper.rug_bot import RUGBot


def run(folio: str | None, otorgante: str | None, desc_bienes: str | None):
    cfg = load_config()

    engine = make_engine(cfg.db_url)
    ensure_schema(engine)
    ensure_extra_columns(engine)
    session = make_session(engine)
    # Rellenar trazabilidad del criterio de búsqueda en resultados existentes
    try:
        cnt = backfill_search_desc_bienes(session, limit=None)
        if cnt:
            print(f"[INIT] backfill search_desc_bienes actualizó {cnt} filas en rug_results")
    except Exception:
        pass

    # Determinar modo de búsqueda y parámetros

    search_mode = None
    if folio:
        search_mode = "folio"
    elif otorgante:
        search_mode = "otorgante"
    elif desc_bienes:
        search_mode = "desc_bienes"
    else:
        search_mode = (cfg.search_mode or "folio").lower()
        if search_mode == "folio":
            folio = cfg.search_folio
        elif search_mode == "otorgante":
            otorgante = cfg.search_otorgante
        elif search_mode in ("desc_bienes", "desc", "texto"):
            search_mode = "desc_bienes"
            desc_bienes = cfg.search_desc_bienes

    if search_mode == "folio" and not folio:
        raise ValueError("Debes indicar un folio (argumento --folio o variable SEARCH_FOLIO en .env)")
    if search_mode == "otorgante" and not otorgante:
        raise ValueError("Debes indicar un otorgante (argumento --otorgante o variable SEARCH_OTORGANTE en .env)")
    if search_mode == "desc_bienes" and not desc_bienes:
        raise ValueError("Debes indicar un texto de descripción (argumento --desc-bienes o variable SEARCH_DESC_BIENES en .env)")

    # Si se busca por descripción de bienes, primero intentar resolver por DB
    if search_mode == "desc_bienes" and desc_bienes:
        existing_struct = find_structured_by_desc(session, desc_bienes)
        # Respetar FORCE_REFRESH en config para forzar scraping
        if existing_struct and not cfg.force_refresh:
            print(f"Coincidencias en DB para descripcion_bienes='{desc_bienes}': {len(existing_struct)}")
            # Mostrar algunas claves
            for ds in existing_struct[:10]:
                print(f"- numero_garantia={ds.numero_garantia} fecha_inscripcion={ds.fecha_inscripcion} otorgante={ds.otorgante_nombre}")
            # No consultar la página si ya está y no forzamos refresh
            return

    # Crear bot y loguear sólo si es necesario consultar sitio
    bot = RUGBot(headless=cfg.headless, base_url=cfg.rug_base_url, login_url=cfg.rug_login_url, chrome_binary=cfg.chrome_binary, record=cfg.record, fast_mode=cfg.fast_mode, skip_menu=cfg.skip_menu)
    try:
        logged = bot.login(cfg.rug_username, cfg.rug_password, allow_manual=True)
        if not logged:
            raise RuntimeError("No fue posible iniciar sesión (ni manual ni automático).")

        # Ejecutar la consulta
        if search_mode == "folio":
            rows = bot.search_by_folio(folio)
            print(f"Resultados encontrados: {len(rows)}")
        elif search_mode == "otorgante":
            rows = bot.search_by_otorgante(otorgante)
            print(f"Resultados encontrados: {len(rows)}")
        else:
            rows = bot.search_by_desc_bienes(desc_bienes)
            print(f"Resultados encontrados: {len(rows)}")

        # Guardar resultados en MySQL
        db_results = []
        summaries = []
        failed_count = 0
        for row in rows:
            detalle_url = row.get("__detail_url") or row.get("__detail_url__")
            try:
                sr = insert_result(session, row, detalle_url)
                db_results.append(sr)
                # Upsert en rug_summary por llave (numero_garantia, numero_operacion, tipo_operacion)
                summaries.append(upsert_summary_row(session, row))
                session.commit()
            except Exception as e:
                session.rollback()
                failed_count += 1
                try:
                    with open("failed_inserts.txt", "a", encoding="utf-8") as f:
                        f.write(json.dumps({
                            "ts": datetime.now().isoformat(),
                            "stage": "persistencia_inicial",
                            "error": str(e),
                            "row": row,
                            "detalle_url": detalle_url,
                        }, ensure_ascii=False) + "\n")
                except Exception:
                    pass
                print(f"[WARN] Falló inserción de resumen/result: {e}")
                continue
        print(f"Resultados insertados en rug_results: {len(db_results)}")
        print(f"Resúmenes actualizados/insertados en rug_summary: {len(summaries)}")
        if failed_count:
            print(f"[WARN] Filas fallidas en persistencia inicial: {failed_count} (ver failed_inserts.txt)")

        # Scrapeo de detalle por cada resultado que tenga URL
        print("[INFO] Terminé de iterar las páginas. Comenzaré con los detalles.")
        details_count = 0
        structured_details_count = 0
        cobros_total = 0
        for sr in db_results:
            if not sr.detalle_url:
                continue
            # Etapa 1: detalle raw con commit independiente
            try:
                detail_dict = bot.scrape_detail_page(sr.detalle_url)
                insert_detail(session, sr.id, detail_dict)
                session.commit()
                details_count += 1
            except Exception as e:
                session.rollback()
                print(f"[WARN] Falló detalle para id={sr.id} url={sr.detalle_url}: {e}")
                continue

            # Etapa 2: estructurado + cobros; si falla, rollback sin perder raw
            try:
                struct_dict = bot.scrape_detail_structured(sr.detalle_url)
                upsert_detail_structured(session, sr.id, struct_dict)
                # Parsear e insertar cobros de descripcion_bienes si existe
                try:
                    cobros_items = bot.parse_cobros_from_descripcion(struct_dict.get('descripcion_bienes'))
                    if cobros_items:
                        insert_cobro_items(session, sr.id, cobros_items)
                        cobros_total += len(cobros_items)
                except Exception as e3:
                    print(f"[WARN] Cobros parsing falló para id={sr.id}: {e3}")
                structured_details_count += 1
                session.commit()
            except Exception as e2:
                session.rollback()
                # Si falla el estructurado, conservamos el raw ya committeado
                print(f"[WARN] Estructurado falló para id={sr.id}: {e2}")

        print(f"Detalles insertados en rug_details: {details_count}")
        print(f"Detalles estructurados actualizados/insertados en rug_detail_structured: {structured_details_count}")
        print(f"Cobros identificados e insertados en rug_detail_cobros: {cobros_total}")

    finally:
        bot.close()


def main():
    parser = argparse.ArgumentParser(description="Scraper RUG: login, consulta y MySQL")
    parser.add_argument("--folio", type=str, help="Folio RUG para consultar", default=None)
    parser.add_argument("--otorgante", type=str, help="Nombre del otorgante/deudor", default=None)
    parser.add_argument("--desc-bienes", type=str, help="Texto de descripción de bienes", default=None)
    args = parser.parse_args()

    try:
        run(args.folio, args.otorgante, args.__dict__.get('desc_bienes'))
    except Exception as e:
        print(f"[ERROR] {e}")
        sys.exit(1)


if __name__ == "__main__":
    main()