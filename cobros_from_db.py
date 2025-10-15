import argparse
from rug_scraper.config import load_config
from rug_scraper.db import (
    make_engine,
    make_session,
    ensure_schema,
    DetailStructured,
    DetailCobro,
    insert_cobro_items,
)
from rug_scraper.rug_bot import RUGBot


def run(result_id: int | None, only_missing: bool, limit: int | None, dry_run: bool):
    cfg = load_config()
    engine = make_engine(cfg.db_url)
    ensure_schema(engine)
    session = make_session(engine)

    q = session.query(DetailStructured).filter(DetailStructured.descripcion_bienes.isnot(None))
    if result_id:
        q = q.filter(DetailStructured.result_id == result_id)
    if limit:
        q = q.limit(limit)

    rows = q.all()
    total_items = 0
    total_results = 0

    for ds in rows:
        # Skip if already has cobros and only_missing True
        existing_idents = set()
        if only_missing:
            existing = (
                session.query(DetailCobro.no_identificacion)
                .filter(DetailCobro.result_id == ds.result_id)
                .all()
            )
            existing_idents = {e[0] for e in existing if e[0]}

        items = RUGBot.parse_cobros_from_descripcion(ds.descripcion_bienes or "")
        if not items:
            continue

        if only_missing and existing_idents:
            items = [it for it in items if it.get("no_identificacion") not in existing_idents]
            if not items:
                continue

        total_results += 1
        total_items += len(items)
        if dry_run:
            print(f"[DRY-RUN] result_id={ds.result_id} items={len(items)}")
            for it in items:
                print(it)
        else:
            insert_cobro_items(session, ds.result_id, items)
            session.commit()
            print(f"[OK] result_id={ds.result_id} inserted={len(items)}")

    print(f"Procesados {total_results} resultados, {total_items} cobros {'simulados' if dry_run else 'insertados'}.")


def main():
    parser = argparse.ArgumentParser(description="Parsea cobros desde descripcion_bienes y los inserta en rug_detail_cobros")
    parser.add_argument("--result-id", type=int, default=None, help="Procesar solo este result_id")
    parser.add_argument("--only-missing", action="store_true", help="Insertar solo si no existen cobros para el result_id o por identificador")
    parser.add_argument("--limit", type=int, default=None, help="Limitar número de registros a procesar")
    parser.add_argument("--dry-run", action="store_true", help="No inserta, solo muestra lo que se detectaría")
    args = parser.parse_args()

    run(args.result_id, args.only_missing, args.limit, args.dry_run)


if __name__ == "__main__":
    main()