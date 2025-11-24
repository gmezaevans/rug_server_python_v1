import argparse
from datetime import datetime

from rug_scraper.config import load_config
from rug_scraper.db import (
    make_engine,
    make_session,
    ensure_schema,
    ensure_vin_uploads_extra_columns,
    insert_vin_uploads,
)


def main():
    parser = argparse.ArgumentParser(description="Inserta un VIN en vin_uploads con un batch_folio manual")
    parser.add_argument("--vin", required=True, help="VIN a insertar (17 caracteres)")
    parser.add_argument("--batch-folio", default=None, help="Batch folio opcional; si no se provee, se genera uno")
    args = parser.parse_args()

    cfg = load_config()
    engine = make_engine(cfg.db_url)
    ensure_schema(engine)
    ensure_vin_uploads_extra_columns(engine)
    session = make_session(engine)

    try:
        batch = args.batch_folio
        if not batch:
            batch = f"VINBATCH-MANUAL-{datetime.now().strftime('%Y%m%d%H%M%S')}"
        rows = [{"vin": args.vin}]
        inserted = insert_vin_uploads(session, batch, rows)
        session.commit()
        print(f"[OK] Insertadas {inserted} filas en vin_uploads. batch_folio={batch}")
    except Exception as e:
        session.rollback()
        print(f"[ERROR] No se pudo insertar el VIN: {e}")
    finally:
        session.close()


if __name__ == "__main__":
    main()