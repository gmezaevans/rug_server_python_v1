import argparse
import csv
import sys
from datetime import datetime
import random
import string

from rug_scraper.config import load_config
from rug_scraper.db import (
    make_engine,
    make_session,
    ensure_schema,
    ensure_vin_uploads_extra_columns,
    insert_vin_uploads,
    find_structured_by_desc,
    DetailStructured,
    update_vin_match_fields,
)


def gen_batch_folio(prefix: str = "VINBATCH") -> str:
    ts = datetime.now().strftime("%Y%m%d%H%M%S")
    rand = ''.join(random.choices(string.ascii_uppercase + string.digits, k=4))
    return f"{prefix}-{ts}-{rand}"


def read_excel_rows(path: str, sheet_name: str | None, header_row: int = 1) -> list[dict]:
    try:
        from openpyxl import load_workbook
    except Exception:
        raise RuntimeError("Falta la dependencia 'openpyxl'. Instala con: pip install openpyxl")

    wb = load_workbook(filename=path, data_only=True)
    ws = wb[sheet_name] if sheet_name else wb.active

    # Normalizar header_row (1-based)
    try:
        header_row = int(header_row)
    except Exception:
        header_row = 1
    if header_row < 1:
        header_row = 1

    # Leer encabezados en la fila indicada
    headers = []
    try:
        for cell in ws[header_row]:
            headers.append(str(cell.value or "").strip())
    except Exception:
        # fallback: primera fila
        for cell in ws[1]:
            headers.append(str(cell.value or "").strip())
        header_row = 1

    # Mapeo esperado
    mapping = {
        "Dealer Brand": "dealer_brand",
        "Manufacturer": "manufacturer",
        "Model": "model",
        "Model Year": "model_year",
        "Origination State Dealer": "origination_state_dealer",
        "Customer state": "customer_state",
        "VIN": "vin",
    }

    idx_map: dict[int, str] = {}
    for i, h in enumerate(headers):
        key = mapping.get(h)
        if key:
            idx_map[i] = key

    missing = [h for h, k in mapping.items() if h not in headers]
    if missing:
        print(f"[WARN] Encabezados faltantes en el Excel: {missing}")

    rows: list[dict] = []
    for r in ws.iter_rows(min_row=header_row + 1, values_only=True):
        item: dict = {}
        for i, key in idx_map.items():
            val = r[i] if i < len(r) else None
            item[key] = None if val is None else str(val).strip()
        rows.append(item)

    return rows


def run(excel_path: str, sheet: str | None, batch_folio: str | None, save_csv: bool, header_row: int):
    cfg = load_config()
    engine = make_engine(cfg.db_url)
    ensure_schema(engine)
    # aseguramos columnas matched_* en la misma tabla
    ensure_vin_uploads_extra_columns(engine)
    session = make_session(engine)

    rows = read_excel_rows(excel_path, sheet, header_row)
    folio = batch_folio or gen_batch_folio()
    inserted = insert_vin_uploads(session, folio, rows)
    session.commit()
    print(f"[OK] Insertados {inserted} registros en 'vin_uploads' con batch_folio={folio}.")

    # Buscar VINs en descripcion_bienes (deduplicar VINs vacíos)
    vins = { (r.get('vin') or '').strip() for r in rows }
    vins = {v for v in vins if v}
    print(f"[INFO] VINs únicos para búsqueda: {len(vins)}")

    # util para ordenar por fecha_asiento más reciente
    def parse_date(s: str | None):
        if not s:
            return None
        s = s.strip()
        fmts = [
            "%Y-%m-%d",
            "%d/%m/%Y",
            "%Y/%m/%d",
            "%d-%m-%Y",
            "%Y-%m-%d %H:%M:%S",
        ]
        for f in fmts:
            try:
                return datetime.strptime(s, f)
            except Exception:
                pass
        # formato "dd de mes de yyyy"
        try:
            parts = s.lower().split()
            if len(parts) >= 4 and parts[1] == "de" and parts[3] == "de":
                day = int(parts[0])
                months = {
                    "enero": 1, "febrero": 2, "marzo": 3, "abril": 4,
                    "mayo": 5, "junio": 6, "julio": 7, "agosto": 8,
                    "septiembre": 9, "setiembre": 9, "octubre": 10,
                    "noviembre": 11, "diciembre": 12,
                }
                month = months.get(parts[2], 0)
                year = int(parts[4]) if len(parts) > 4 else None
                if month and year:
                    return datetime(year, month, day)
        except Exception:
            pass
        return None

    results: list[dict] = []
    for vin in sorted(vins):
        matches = find_structured_by_desc(session, vin)
        if not matches:
            continue
        # elegir el match con fecha_asiento más reciente
        best = None
        best_dt = None
        for ds in matches:
            dt = parse_date(ds.fecha_asiento)
            if best is None or (dt and (best_dt is None or dt > best_dt)):
                best = ds
                best_dt = dt
        if best:
            row = {
                "vin": vin,
                "numero_garantia": best.numero_garantia,
                "fecha_inscripcion": best.fecha_inscripcion,
                "fecha_ultimo_asiento": best.fecha_ultimo_asiento,
                "nombre_acreedor": best.nombre_acreedor,
                "nombre_otorgante": best.otorgante_nombre,
                "fecha_asiento": best.fecha_asiento,
            }
            results.append(row)
            # escribir en la misma tabla (todas las filas del batch con ese VIN)
            update_vin_match_fields(session, folio, vin, row)

    session.commit()

    print(f"[OK] Coincidencias encontradas: {len(results)}")
    for row in results[:50]:
        print(
            f"VIN={row['vin']} garantia={row['numero_garantia']} inscripcion={row['fecha_inscripcion']} ultimo_asiento={row['fecha_ultimo_asiento']} acreedor={row['nombre_acreedor']} otorgante={row['nombre_otorgante']}"
        )

    if save_csv:
        out = f"vin_matches_{folio}.csv"
        with open(out, "w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=[
                "vin",
                "numero_garantia",
                "fecha_inscripcion",
                "fecha_ultimo_asiento",
                "nombre_acreedor",
                "nombre_otorgante",
                "fecha_asiento",
            ])
            w.writeheader()
            for r in results:
                w.writerow(r)
        print(f"[OK] Guardado CSV de coincidencias: {out}")


def main():
    parser = argparse.ArgumentParser(description="Carga Excel de VINs, asigna batch folio y busca coincidencias en descripcion_bienes")
    parser.add_argument("--excel", required=True, help="Ruta del archivo Excel (.xlsx)")
    parser.add_argument("--sheet", default=None, help="Nombre de hoja (opcional)")
    parser.add_argument("--batch-folio", default=None, help="Folio de batch a usar (opcional)")
    parser.add_argument("--save-csv", action="store_true", help="Guardar coincidencias a CSV")
    parser.add_argument("--header-row", type=int, default=1, help="Fila donde están los encabezados (1-based). Por defecto 1. Ej: 2 si la primera fila es título.")
    args = parser.parse_args()

    try:
        run(args.excel, args.sheet, args.batch_folio, args.save_csv, args.header_row)
    except Exception as e:
        print(f"[ERROR] {e}")
        sys.exit(1)


if __name__ == "__main__":
    main()