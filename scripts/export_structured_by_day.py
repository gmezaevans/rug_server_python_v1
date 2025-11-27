import argparse
import sys
import os
from datetime import datetime, timedelta
from typing import List, Dict, Any

# Permitir ejecución directa desde la carpeta scripts agregando la raíz al sys.path
try:
    ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    if ROOT_DIR not in sys.path:
        sys.path.insert(0, ROOT_DIR)
except Exception:
    pass

try:
    from openpyxl import Workbook
    from openpyxl.utils import get_column_letter
except Exception:
    Workbook = None  # type: ignore

from rug_scraper.config import load_config
from rug_scraper.db import (
    make_engine,
    make_session,
    ensure_schema,
    ensure_extra_columns,
    backfill_search_desc_bienes,
    SearchResult,
    DetailStructured,
)


def _ensure_excel_dependency():
    if Workbook is None:
        print("[ERROR] Falta dependencia 'openpyxl'. Instala con: pip install openpyxl", file=sys.stderr)
        sys.exit(2)


def _column_widths(headers: List[str]) -> Dict[int, int]:
    widths = {}
    for idx, h in enumerate(headers, start=1):
        base = max(10, min(len(h) + 2, 40))
        # Ajustes básicos por contenido esperado
        if h in ("descripcion_bienes",):
            base = 80
        if h in ("detalle_url",):
            base = 60
        widths[idx] = base
    return widths


def export_structured_by_day(day_str: str, output_path: str, include_unstructured: bool = False) -> dict:
    cfg = load_config()
    engine = make_engine(cfg.db_url)
    ensure_schema(engine)
    ensure_extra_columns(engine)
    session = make_session(engine)

    # Backfill para asegurar que search_desc_bienes esté poblado desde raw_json si falta
    try:
        backfill_search_desc_bienes(session)
    except Exception:
        pass

    # Parsear día
    try:
        day = datetime.strptime(day_str, "%Y-%m-%d")
    except ValueError:
        raise ValueError("Formato de fecha inválido. Usa YYYY-MM-DD, por ejemplo 2025-11-24")
    start = datetime(day.year, day.month, day.day, 0, 0, 0)
    end = start + timedelta(days=1)

    # Consultar resultados en rug_results del día especificado
    results: List[SearchResult] = (
        session.query(SearchResult)
        .filter(SearchResult.created_at >= start)
        .filter(SearchResult.created_at < end)
        .all()
    )

    # Preparar filas juntando con rug_detail_structured
    rows: List[Dict[str, Any]] = []
    for sr in results:
        ds: DetailStructured | None = (
            session.query(DetailStructured).filter(DetailStructured.result_id == sr.id).first()
        )
        if ds is None and not include_unstructured:
            continue

        # Cadena buscada (en rug_results)
        search_str = sr.search_desc_bienes
        if not search_str:
            # Fallback: intentar leer de raw_json
            try:
                import json
                data = json.loads(sr.raw_json or "{}")
                search_str = data.get("__search_desc_bienes__")
            except Exception:
                search_str = None

        row: Dict[str, Any] = {
            "result_id": sr.id,
            "detalle_url": sr.detalle_url,
            "search_desc_bienes": search_str,
        }
        if ds is not None:
            row.update({
                "numero_garantia": ds.numero_garantia,
                "fecha_inscripcion": ds.fecha_inscripcion,
                "fecha_ultimo_asiento": ds.fecha_ultimo_asiento,
                "tipo_asiento": ds.tipo_asiento,
                "fecha_asiento": ds.fecha_asiento,
                "nombre_acreedor": ds.nombre_acreedor,
                "otorgante_nombre": ds.otorgante_nombre,
                "vigencia": ds.vigencia,
                "tipo_garantia_mobiliaria": ds.tipo_garantia_mobiliaria,
                "descripcion_bienes": ds.descripcion_bienes,
            })
        else:
            row.update({
                "numero_garantia": None,
                "fecha_inscripcion": None,
                "fecha_ultimo_asiento": None,
                "tipo_asiento": None,
                "fecha_asiento": None,
                "nombre_acreedor": None,
                "otorgante_nombre": None,
                "vigencia": None,
                "tipo_garantia_mobiliaria": None,
                "descripcion_bienes": None,
            })
        rows.append(row)

    # Crear Excel
    _ensure_excel_dependency()
    wb = Workbook()
    ws = wb.active
    ws.title = "RUG Structured"

    headers = [
        "result_id",
        "detalle_url",
        "search_desc_bienes",
        "numero_garantia",
        "fecha_inscripcion",
        "fecha_ultimo_asiento",
        "tipo_asiento",
        "fecha_asiento",
        "nombre_acreedor",
        "otorgante_nombre",
        "vigencia",
        "tipo_garantia_mobiliaria",
        "descripcion_bienes",
    ]
    ws.append(headers)

    for r in rows:
        ws.append([r.get(h) for h in headers])

    # Ajuste de ancho simple y filtro
    widths = _column_widths(headers)
    for idx, w in widths.items():
        ws.column_dimensions[get_column_letter(idx)].width = w
    ws.auto_filter.ref = f"A1:{get_column_letter(len(headers))}{len(rows) + 1}"
    ws.freeze_panes = "A2"

    wb.save(output_path)
    return {"ok": True, "count": len(rows), "output": output_path}


def main():
    parser = argparse.ArgumentParser(description="Exporta a Excel los registros de rug_detail_structured para resultados de un día especificado.")
    parser.add_argument("--date", required=True, help="Fecha (YYYY-MM-DD). Ej: 2025-11-24")
    parser.add_argument("--output", default=None, help="Ruta de salida .xlsx (opcional)")
    parser.add_argument("--include-unstructured", action="store_true", help="Incluir resultados sin detalle estructurado")
    args = parser.parse_args()

    day_str = args.date
    output = args.output or f"structured_{day_str}.xlsx"
    try:
        resp = export_structured_by_day(day_str, output, include_unstructured=bool(args.include_unstructured))
        print(f"[OK] Exportados {resp['count']} registros a {resp['output']}")
    except Exception as e:
        print(f"[ERROR] {e}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()