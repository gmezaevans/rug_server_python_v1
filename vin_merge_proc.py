import argparse
from sqlalchemy import text

from rug_scraper.config import load_config
from rug_scraper.db import (
    make_engine,
    ensure_schema,
    ensure_vin_uploads_extra_columns,
    ensure_vin_merge_procedure,
    call_vin_merge_procedure,
)


def _count_matched(engine, batch_folio: str) -> int:
    try:
        with engine.connect() as conn:
            row = conn.execute(
                text(
                    "SELECT COUNT(*) AS c FROM vin_uploads WHERE batch_folio = :bf AND matched_numero_garantia IS NOT NULL"
                ),
                {"bf": batch_folio},
            ).fetchone()
            return int(row[0]) if row and row[0] is not None else 0
    except Exception:
        return 0


def _server_info(engine) -> tuple[int, str]:
    """Devuelve (major_version, version_text)."""
    try:
        with engine.connect() as conn:
            row = conn.execute(text("SELECT VERSION()")).fetchone()
            if not row:
                return (0, "")
            ver_text = str(row[0])
            base = ver_text.split('-')[0]
            parts = base.split('.')
            major = int(parts[0]) if parts and parts[0].isdigit() else 0
            return (major, ver_text)
    except Exception:
        return (0, "")

def _is_mysql8(engine) -> bool:
    major, ver_text = _server_info(engine)
    return (major >= 8) and ('mariadb' not in ver_text.lower())

def _procedure_exists(engine) -> bool:
    try:
        with engine.connect() as conn:
            row = conn.execute(text(
                "SELECT ROUTINE_NAME FROM information_schema.routines WHERE ROUTINE_SCHEMA=DATABASE() AND ROUTINE_NAME='sp_update_vin_matches'"
            )).fetchone()
            return row is not None
    except Exception:
        return False

def _fallback_update(engine, batch_folio: str) -> int:
    """Actualiza matched_* directamente sin SP. Devuelve filas afectadas."""
    if _is_mysql8(engine):
        update_sql = (
            "UPDATE vin_uploads v\n"
            "JOIN (\n"
            "  SELECT batch_folio, vin, numero_garantia, fecha_inscripcion, fecha_ultimo_asiento, nombre_acreedor, nombre_otorgante, fecha_asiento\n"
            "  FROM (\n"
            "    SELECT v.batch_folio AS batch_folio, v.vin AS vin,\n"
            "           rds.numero_garantia AS numero_garantia, rds.fecha_inscripcion AS fecha_inscripcion, rds.fecha_ultimo_asiento AS fecha_ultimo_asiento,\n"
            "           rds.nombre_acreedor AS nombre_acreedor, rds.otorgante_nombre AS nombre_otorgante, rds.fecha_asiento AS fecha_asiento,\n"
            "           ROW_NUMBER() OVER (\n"
            "             PARTITION BY v.batch_folio, v.vin\n"
            "             ORDER BY COALESCE(\n"
            "               STR_TO_DATE(rds.fecha_ultimo_asiento, '%%Y-%%m-%%d'),\n"
            "               STR_TO_DATE(rds.fecha_ultimo_asiento, '%%d/%%m/%%Y'),\n"
            "               STR_TO_DATE(rds.fecha_ultimo_asiento, '%%d-%%m-%%Y'),\n"
            "               STR_TO_DATE(rds.fecha_ultimo_asiento, '%%Y/%%m/%%d'),\n"
            "               STR_TO_DATE(rds.fecha_asiento, '%%Y-%%m-%%d'),\n"
            "               STR_TO_DATE(rds.fecha_asiento, '%%d/%%m/%%Y'),\n"
            "               STR_TO_DATE(rds.fecha_asiento, '%%d-%%m-%%Y'),\n"
            "               STR_TO_DATE(rds.fecha_asiento, '%%Y/%%m/%%d')\n"
            "             ) DESC, rds.numero_garantia DESC\n"
            "           ) AS rn\n"
            "    FROM vin_uploads v\n"
            "    JOIN rug_detail_structured rds\n"
            "      ON rds.descripcion_bienes IS NOT NULL\n"
            "     AND v.vin IS NOT NULL\n"
            "     AND REGEXP_REPLACE(LOWER(rds.descripcion_bienes), '[^a-z0-9]', '')\n"
            "         LIKE CONCAT('%%', LEFT(REGEXP_REPLACE(LOWER(v.vin), '[^a-z0-9]', ''), 17), '%%')\n"
            "    WHERE v.batch_folio = :bf\n"
            "  ) ranked\n"
            "  WHERE rn = 1\n"
            ") m ON v.batch_folio = m.batch_folio AND v.vin = m.vin\n"
            "SET v.matched_numero_garantia = m.numero_garantia,\n"
            "    v.matched_fecha_inscripcion = m.fecha_inscripcion,\n"
            "    v.matched_fecha_ultimo_asiento = m.fecha_ultimo_asiento,\n"
            "    v.matched_nombre_acreedor = m.nombre_acreedor,\n"
            "    v.matched_nombre_otorgante = m.nombre_otorgante,\n"
            "    v.matched_fecha_asiento = m.fecha_asiento\n"
            "WHERE v.batch_folio = :bf"
        )
    else:
        update_sql = (
            "UPDATE vin_uploads v\n"
            "JOIN (\n"
            "  SELECT vu.batch_folio AS batch_folio, vu.vin AS vin,\n"
            "         rds.numero_garantia AS numero_garantia, rds.fecha_inscripcion AS fecha_inscripcion, rds.fecha_ultimo_asiento AS fecha_ultimo_asiento,\n"
            "         rds.nombre_acreedor AS nombre_acreedor, rds.otorgante_nombre AS nombre_otorgante, rds.fecha_asiento AS fecha_asiento\n"
            "  FROM vin_uploads vu\n"
            "  JOIN rug_detail_structured rds\n"
            "    ON rds.descripcion_bienes IS NOT NULL\n"
            "   AND vu.vin IS NOT NULL\n"
            "   AND REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(LOWER(rds.descripcion_bienes), ' ', ''), '-', ''), '/', ''), '.', ''), ':', ''), CHAR(10), ''), CHAR(13), ''), CHAR(9), ''), CHAR(160), '')\n"
            "       LIKE CONCAT('%%', LEFT(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(LOWER(vu.vin), ' ', ''), '-', ''), '/', ''), '.', ''), ':', ''), CHAR(10), ''), CHAR(13), ''), CHAR(9), ''), CHAR(160), ''), 17), '%%')\n"
            "  LEFT JOIN rug_detail_structured rds2\n"
            "    ON rds2.descripcion_bienes IS NOT NULL\n"
            "   AND REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(LOWER(rds2.descripcion_bienes), ' ', ''), '-', ''), '/', ''), '.', ''), ':', ''), CHAR(10), ''), CHAR(13), ''), CHAR(9), ''), CHAR(160), '')\n"
            "       LIKE CONCAT('%%', LEFT(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(LOWER(vu.vin), ' ', ''), '-', ''), '/', ''), '.', ''), ':', ''), CHAR(10), ''), CHAR(13), ''), CHAR(9), ''), CHAR(160), ''), 17), '%%')\n"
            "   AND (\n"
            "        COALESCE(\n"
            "          STR_TO_DATE(rds2.fecha_ultimo_asiento, '%%Y-%%m-%%d'),\n"
            "          STR_TO_DATE(rds2.fecha_ultimo_asiento, '%%d/%%m/%%Y'),\n"
            "          STR_TO_DATE(rds2.fecha_ultimo_asiento, '%%d-%%m-%%Y'),\n"
            "          STR_TO_DATE(rds2.fecha_ultimo_asiento, '%%Y/%%m/%%d'),\n"
            "          STR_TO_DATE(rds2.fecha_asiento, '%%Y-%%m-%%d'),\n"
            "          STR_TO_DATE(rds2.fecha_asiento, '%%d/%%m/%%Y'),\n"
            "          STR_TO_DATE(rds2.fecha_asiento, '%%d-%%m-%%Y'),\n"
            "          STR_TO_DATE(rds2.fecha_asiento, '%%Y/%%m/%%d')\n"
            "        )\n"
            "        > COALESCE(\n"
            "          STR_TO_DATE(rds.fecha_ultimo_asiento, '%%Y-%%m-%%d'),\n"
            "          STR_TO_DATE(rds.fecha_ultimo_asiento, '%%d/%%m/%%Y'),\n"
            "          STR_TO_DATE(rds.fecha_ultimo_asiento, '%%d-%%m-%%Y'),\n"
            "          STR_TO_DATE(rds.fecha_ultimo_asiento, '%%Y/%%m/%%d'),\n"
            "          STR_TO_DATE(rds.fecha_asiento, '%%Y-%%m-%%d'),\n"
            "          STR_TO_DATE(rds.fecha_asiento, '%%d/%%m/%%Y'),\n"
            "          STR_TO_DATE(rds.fecha_asiento, '%%d-%%m-%%Y'),\n"
            "          STR_TO_DATE(rds.fecha_asiento, '%%Y/%%m/%%d')\n"
            "        )\n"
            "        OR (\n"
            "          COALESCE(\n"
            "            STR_TO_DATE(rds2.fecha_ultimo_asiento, '%%Y-%%m-%%d'),\n"
            "            STR_TO_DATE(rds2.fecha_ultimo_asiento, '%%d/%%m/%%Y'),\n"
            "            STR_TO_DATE(rds2.fecha_ultimo_asiento, '%%d-%%m-%%Y'),\n"
            "            STR_TO_DATE(rds2.fecha_ultimo_asiento, '%%Y/%%m/%%d'),\n"
            "            STR_TO_DATE(rds2.fecha_asiento, '%%Y-%%m-%%d'),\n"
            "            STR_TO_DATE(rds2.fecha_asiento, '%%d/%%m/%%Y'),\n"
            "            STR_TO_DATE(rds2.fecha_asiento, '%%d-%%m-%%Y'),\n"
            "            STR_TO_DATE(rds2.fecha_asiento, '%%Y/%%m/%%d')\n"
            "          ) = COALESCE(\n"
            "            STR_TO_DATE(rds.fecha_ultimo_asiento, '%%Y-%%m-%%d'),\n"
            "            STR_TO_DATE(rds.fecha_ultimo_asiento, '%%d/%%m/%%Y'),\n"
            "            STR_TO_DATE(rds.fecha_ultimo_asiento, '%%d-%%m-%%Y'),\n"
            "            STR_TO_DATE(rds.fecha_ultimo_asiento, '%%Y/%%m/%%d'),\n"
            "            STR_TO_DATE(rds.fecha_asiento, '%%Y-%%m-%%d'),\n"
            "            STR_TO_DATE(rds.fecha_asiento, '%%d/%%m/%%Y'),\n"
            "            STR_TO_DATE(rds.fecha_asiento, '%%d-%%m-%%Y'),\n"
            "            STR_TO_DATE(rds.fecha_asiento, '%%Y/%%m/%%d')\n"
            "          )\n"
            "          AND rds2.id > rds.id\n"
            "        )\n"
            "   )\n"
            "  WHERE vu.batch_folio = :bf AND rds2.id IS NULL\n"
            ") m\n"
            "ON v.batch_folio = m.batch_folio AND v.vin = m.vin\n"
            "SET v.matched_numero_garantia = m.numero_garantia,\n"
            "    v.matched_fecha_inscripcion = m.fecha_inscripcion,\n"
            "    v.matched_fecha_ultimo_asiento = m.fecha_ultimo_asiento,\n"
            "    v.matched_nombre_acreedor = m.nombre_acreedor,\n"
            "    v.matched_nombre_otorgante = m.nombre_otorgante,\n"
            "    v.matched_fecha_asiento = m.fecha_asiento\n"
            "WHERE v.batch_folio = :bf"
        )
    try:
        with engine.begin() as conn:
            res = conn.execute(text(update_sql), {"bf": batch_folio})
            try:
                return int(res.rowcount)
            except Exception:
                return 0
    except Exception as e:
        print(f"[Fallback] Error al ejecutar actualización directa: {e}")
        return 0


def preview_candidates(engine, batch_folio: str, limit: int):
    # Normalización depende de versión real (evitar MariaDB en camino MySQL 8)
    if _is_mysql8(engine):
        where_like = (
            "REGEXP_REPLACE(LOWER(rds.descripcion_bienes), '[^a-z0-9]', '') "
            "LIKE CONCAT('%%', LEFT(REGEXP_REPLACE(LOWER(v.vin), '[^a-z0-9]', ''), 17), '%%')"
        )
    else:
        where_like = (
            "REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(LOWER(rds.descripcion_bienes), ' ', ''), '-', ''), '/', ''), '.', ''), ':', ''), CHAR(10), ''), CHAR(13), ''), CHAR(9), ''), CHAR(160), '') "
            "LIKE CONCAT('%%', LEFT(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(LOWER(v.vin), ' ', ''), '-', ''), '/', ''), '.', ''), ':', ''), CHAR(10), ''), CHAR(13), ''), CHAR(9), ''), CHAR(160), ''), 17), '%%')"
        )

    try:
        with engine.connect() as conn:
            sql_count = (
                f"SELECT COUNT(*) AS c FROM vin_uploads v JOIN rug_detail_structured rds ON {where_like} "
                f"WHERE v.batch_folio = :bf"
            )
            c_row = conn.execute(text(sql_count), {"bf": batch_folio}).fetchone()
            total = int(c_row[0]) if c_row and c_row[0] is not None else 0

            print(f"[Preview] Candidatos encontrados para batch_folio={batch_folio}: {total}")
            if total and limit > 0:
                sql_sample = (
                    f"SELECT v.vin, rds.id AS rds_id, rds.numero_garantia, rds.fecha_ultimo_asiento "
                    f"FROM vin_uploads v JOIN rug_detail_structured rds ON {where_like} "
                    f"WHERE v.batch_folio = :bf LIMIT :lim"
                )
                rows = conn.execute(text(sql_sample), {"bf": batch_folio, "lim": limit}).fetchall()
                for r in rows:
                    try:
                        vin, rds_id, ng, fua = r
                    except Exception:
                        vin = r[0]; rds_id = r[1]; ng = r[2]; fua = r[3]
                    print(f"  VIN={vin} -> rds.id={rds_id}, numero_garantia={ng}, fecha_ultimo_asiento={fua}")
    except Exception as e:
        print(f"[Preview] Error al consultar candidatos: {e}")


def main():
    parser = argparse.ArgumentParser(
        description="Invoca el procedimiento SQL para actualizar coincidencias VIN por batch_folio."
    )
    parser.add_argument(
        "--batch-folio",
        required=True,
        help="Folio del lote (batch_folio) a procesar",
    )
    parser.add_argument(
        "--preview",
        type=int,
        default=0,
        help="Muestra conteo y ejemplo de coincidencias antes de actualizar (limite de filas)",
    )
    args = parser.parse_args()

    cfg = load_config()
    engine = make_engine(cfg.db_url)
    # Asegurar esquema y columnas necesarias
    ensure_schema(engine)
    ensure_vin_uploads_extra_columns(engine)
    # Crear/Recrear el procedimiento
    created = ensure_vin_merge_procedure(engine)

    # Preview de candidatos (opcional)
    if args.preview and args.preview > 0:
        preview_candidates(engine, args.batch_folio, args.preview)

    before = _count_matched(engine, args.batch_folio)
    # Usar SP si existe, de lo contrario fallback directo
    affected = 0
    if created and _procedure_exists(engine):
        affected = call_vin_merge_procedure(engine, args.batch_folio)
        mode = "SP"
    else:
        affected = _fallback_update(engine, args.batch_folio)
        mode = "fallback"
    after = _count_matched(engine, args.batch_folio)

    print(
        f"[OK] {'sp_update_vin_matches' if mode=='SP' else 'actualización directa'} ejecutado para batch_folio={args.batch_folio}. "
        f"Filas afectadas={affected}. Matched previas={before}, actuales={after}."
    )


if __name__ == "__main__":
    main()