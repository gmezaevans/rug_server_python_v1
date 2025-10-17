import os
import json
import time
import argparse
import re
from typing import Any, Dict, List

from dotenv import load_dotenv
from openai import OpenAI

from rug_scraper.config import load_config
from rug_scraper.db import make_engine, make_session, DetailStructured
from sqlalchemy import select, text, update


def build_prompt(descripcion: str) -> str:
    return (
        "Eres un analista que extrae información de vehículos desde texto libre en español. "
        "Devuelve exclusivamente un JSON con el arreglo 'autos' donde cada elemento tiene las claves: "
        "modelo, marca, anio, version, numero_motor, serie, vin, CILINDROS, transmision, combustible, mas_info. "
        "\n\nReglas: "
        "\n- Si un dato no aparece, usa null. "
        "\n- 'anio' debe ser numérico (p.ej. 2018), no texto. "
        "\n- 'vin' debe ser el VIN si está, normalízalo: 17 caracteres alfanuméricos, en mayúsculas, sin espacios ni guiones. "
        "\n- El VIN puede aparecer como 'VIN:' o como encabezado de una tabla; debes detectarlo y normalizarlo. "
        "\n- Mapea sinónimos: numero motor ≈ no. motor ≈ motor; serie ≈ número de serie ≈ NSS; combustible ≈ gasolina/diesel/híbrido/eléctrico; transmision ≈ manual/automática/Tiptronic/AT/MT. "
        "\n- 'mas_info' puede contener detalles adicionales (color, placas, etc.). "
        "\n- No agregues texto fuera del JSON. "
        f"\n\nTexto: \n{descripcion}\n"
    )


def extract_autos(client: OpenAI, descripcion: str, model: str) -> List[Dict[str, Any]]:
    prompt = build_prompt(descripcion or "")
    try:
        resp = client.chat.completions.create(
            model=model,
            messages=[
                {"role": "system", "content": "Responde SOLO JSON válido y sintácticamente correcto."},
                {"role": "user", "content": prompt},
            ],
            response_format={"type": "json_object"},
            temperature=0.0,
        )
        content = resp.choices[0].message.content or "{}"
        data = json.loads(content)
        autos = data.get("autos")
        if isinstance(autos, list):
            # Asegurar claves y tipos básicos
            fixed: List[Dict[str, Any]] = []
            for a in autos:
                if not isinstance(a, dict):
                    continue
                fixed.append({
                    "modelo": a.get("modelo"),
                    "marca": a.get("marca"),
                    "anio": a.get("anio"),
                    "version": a.get("version"),
                    "numero_motor": a.get("numero_motor"),
                    "serie": a.get("serie"),
                    "vin": a.get("vin"),
                    "CILINDROS": a.get("CILINDROS"),
                    "transmision": a.get("transmision"),
                    "combustible": a.get("combustible"),
                    "mas_info": a.get("mas_info"),
                })
            # Normalizar y filtrar por VIN válido (17 alfanuméricos, sin separadores)
            def _normalize_vin(v: Any) -> str | None:
                if not isinstance(v, str) or not v:
                    return None
                cleaned = re.sub(r"[^A-Za-z0-9]", "", v).upper()
                if len(cleaned) != 17:
                    return None
                if not re.fullmatch(r"[A-Z0-9]{17}", cleaned):
                    return None
                return cleaned

            valid: List[Dict[str, Any]] = []
            for a in fixed:
                vnorm = _normalize_vin(a.get("vin"))
                if not vnorm:
                    # Omitir el auto si no tiene VIN válido
                    continue
                a["vin"] = vnorm
                valid.append(a)
            return valid
        return []
    except Exception:
        return []


def main():
    parser = argparse.ArgumentParser(description="Extrae autos desde descripcion_bienes con OpenAI y guarda JSON en archivo.txt")
    parser.add_argument("--output", default="archivo.txt", help="Ruta del archivo de salida (.txt con JSONL)")
    parser.add_argument("--limit", type=int, default=100, help="Límite de registros a procesar")
    parser.add_argument("--offset", type=int, default=0, help="Offset de inicio")
    parser.add_argument("--model", default=os.getenv("OPENAI_MODEL", "gpt-4o-mini"), help="Modelo de OpenAI a usar")
    parser.add_argument("--where", default=None, help="Filtro SQL adicional (OPCIONAL, usar con cuidado)")
    parser.add_argument("--mark-processed", action="store_true", help="Marca 'descripcion_bienes_procesada=1' si se extraen autos con VIN válido")
    args = parser.parse_args()

    load_dotenv()
    api_key = os.getenv("OPENAI_API_KEY")
    if not api_key:
        raise RuntimeError("Falta OPENAI_API_KEY en el entorno o .env")
    client = OpenAI(api_key=api_key)

    cfg = load_config()
    engine = make_engine(cfg.db_url)
    session = make_session(engine)

    # Construir consulta
    stmt = select(
        DetailStructured.id,
        DetailStructured.result_id,
        DetailStructured.numero_garantia,
        DetailStructured.fecha_inscripcion,
        DetailStructured.fecha_ultimo_asiento,
        DetailStructured.tipo_asiento,
        DetailStructured.fecha_asiento,
        DetailStructured.nombre_acreedor,
        DetailStructured.vigencia,
        DetailStructured.otorgante_nombre,
        DetailStructured.otorgante_tipo_persona,
        DetailStructured.otorgante_folio_electronico,
        DetailStructured.otorgante_tiene_rfc,
        DetailStructured.deudores_json,
        DetailStructured.tipo_garantia_mobiliaria,
        DetailStructured.acto_fecha_celebracion,
        DetailStructured.monto_maximo_garantizado,
        DetailStructured.descripcion_bienes,
    ).where(
        DetailStructured.descripcion_bienes.isnot(None)
    )

    if args.where:
        # Advertencia: esto inserta texto crudo; úsese con cuidado
        stmt = stmt.where(text(args.where))

    stmt = stmt.offset(args.offset).limit(args.limit)

    rows = session.execute(stmt).all()
    total = len(rows)
    print(f"Procesando {total} registros (limit={args.limit}, offset={args.offset})...")

    out_path = args.output
    with open(out_path, "a", encoding="utf-8") as f:
        for i, row in enumerate(rows, start=1):
            (
                id_, result_id, numero_garantia, fecha_inscripcion, fecha_ultimo_asiento,
                tipo_asiento, fecha_asiento, nombre_acreedor, vigencia, otorgante_nombre,
                otorgante_tipo_persona, otorgante_folio_electronico, otorgante_tiene_rfc,
                deudores_json, tipo_garantia_mobiliaria, acto_fecha_celebracion,
                monto_maximo_garantizado, descripcion_bienes
            ) = row

            autos = extract_autos(client, descripcion_bienes or "", model=args.model)

            record: Dict[str, Any] = {
                "id": id_,
                "result_id": result_id,
                "numero_garantia": numero_garantia,
                "fecha_inscripcion": fecha_inscripcion,
                "fecha_ultimo_asiento": fecha_ultimo_asiento,
                "tipo_asiento": tipo_asiento,
                "fecha_asiento": fecha_asiento,
                "nombre_acreedor": nombre_acreedor,
                "vigencia": vigencia,
                "otorgante_nombre": otorgante_nombre,
                "otorgante_tipo_persona": otorgante_tipo_persona,
                "otorgante_folio_electronico": otorgante_folio_electronico,
                "otorgante_tiene_rfc": otorgante_tiene_rfc,
                "deudores_json": deudores_json,
                "tipo_garantia_mobiliaria": tipo_garantia_mobiliaria,
                "acto_fecha_celebracion": acto_fecha_celebracion,
                "monto_maximo_garantizado": monto_maximo_garantizado,
                "autos": autos,
            }

            f.write(json.dumps(record, ensure_ascii=False) + "\n")
            # Marcar como procesado si se solicitó y se obtuvo al menos un auto con VIN válido
            if args.mark_processed and autos:
                try:
                    session.execute(
                        update(DetailStructured)
                        .where(DetailStructured.id == id_)
                        .values(descripcion_bienes_procesada=1)
                    )
                    session.commit()
                except Exception:
                    session.rollback()
            # Progreso simple
            if i % 10 == 0 or i == total:
                print(f"[{i}/{total}] id={id_} autos={len(autos)}")
            time.sleep(0.05)

    print(f"Listo. Resultados anexados en: {out_path}")


if __name__ == "__main__":
    main()