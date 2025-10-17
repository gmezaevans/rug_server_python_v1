import argparse
import re
from typing import List, Dict

from rug_scraper.config import load_config
from rug_scraper.db import (
    make_engine,
    make_session,
    ensure_schema,
    ensure_extra_columns,
    DetailStructured,
    DetailVin,
    insert_vin_items,
)


def extract_vins_from_text(text: str, strict_vin: bool) -> List[Dict]:
    """Extrae candidatos VIN por línea desde texto.
    - strict_vin=True: solo letras/dígitos válidos de VIN (excluye I, O, Q)
    - strict_vin=False: cualquier alfanumérico de 17 caracteres
    Devuelve: lista de dicts { vin, line_index, line_text }
    """
    # Patrón con límites para no capturar dentro de palabras más largas
    if strict_vin:
        pat = re.compile(r"(?i)(?<![a-z0-9])[A-HJ-NPR-Z0-9]{17}(?![a-z0-9])")
    else:
        pat = re.compile(r"(?i)(?<![a-z0-9])[A-Z0-9]{17}(?![a-z0-9])")

    items: List[Dict] = []
    lines = (text or "").splitlines()
    for idx, line in enumerate(lines):
        try:
            for m in pat.finditer(line):
                vin = (m.group(0) or "").strip().upper()
                # filtro básico: que no sea todo ceros
                if vin and vin != "0" * 17:
                    items.append({
                        "vin": vin,
                        "line_index": idx,
                        "line_text": line[:2000],  # limitar por seguridad
                    })
        except Exception:
            continue
    return items


def run(result_id: int | None, only_missing: bool, limit: int | None, dry_run: bool, strict_vin: bool):
    cfg = load_config()
    engine = make_engine(cfg.db_url)
    ensure_schema(engine)
    ensure_extra_columns(engine)
    session = make_session(engine)

    q = session.query(DetailStructured).filter(DetailStructured.descripcion_bienes.isnot(None))
    if result_id:
        q = q.filter(DetailStructured.result_id == result_id)
    if limit:
        q = q.limit(limit)

    rows = q.all()

    total_vins = 0
    total_results = 0

    for ds in rows:
        text = ds.descripcion_bienes or ""
        items = extract_vins_from_text(text, strict_vin=strict_vin)
        if not items:
            continue

        # Deduplicar (vin, line_index) por resultado y opcionalmente contra DB
        dedup: Dict[tuple, Dict] = {}
        for it in items:
            key = (it["vin"], it["line_index"])  # por línea
            if key not in dedup:
                dedup[key] = it
        items = list(dedup.values())

        if only_missing:
            try:
                existing = session.query(DetailVin.vin, DetailVin.line_index).filter(DetailVin.result_id == ds.result_id).all()
                existing_keys = {((row[0] or "").strip().upper(), int(row[1]) if row[1] is not None else None) for row in existing}
            except Exception:
                existing_keys = set()
            items = [it for it in items if (it["vin"], it["line_index"]) not in existing_keys]
            if not items:
                continue

        total_results += 1
        total_vins += len(items)

        if dry_run:
            print(f"[DRY-RUN] result_id={ds.result_id} vins={len(items)}")
            for it in items:
                print(f"  - VIN={it['vin']} line={it['line_index']} text={it['line_text'][:120]}")
        else:
            insert_vin_items(session, ds.result_id, items)
            session.commit()
            print(f"[OK] result_id={ds.result_id} inserted={len(items)}")

    print(f"Procesados {total_results} resultados, {total_vins} VINs {'simulados' if dry_run else 'insertados'}.")


def main():
    parser = argparse.ArgumentParser(
        description="Extrae VINs (17 alfanuméricos) desde rug_detail_structured.descripcion_bienes y los guarda en rug_detail_vins."
    )
    parser.add_argument("--result-id", type=int, default=None, help="Procesar solo este result_id")
    parser.add_argument("--limit", type=int, default=None, help="Limitar cantidad de resultados a procesar")
    parser.add_argument("--only-missing", action="store_true", help="Insertar solo VINs que no existen para el result_id")
    parser.add_argument("--strict-vin", action="store_true", help="Usar patrón VIN estricto (excluye I, O, Q)")
    parser.add_argument("--dry-run", action="store_true", help="No insertar, solo mostrar")
    args = parser.parse_args()

    run(args.result_id, args.only_missing, args.limit, args.dry_run, args.strict_vin)


if __name__ == "__main__":
    main()