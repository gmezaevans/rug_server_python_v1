from __future__ import annotations

import json
from datetime import datetime
import re

from sqlalchemy import (
    create_engine,
    Column,
    Integer,
    String,
    Text,
    DateTime,
    ForeignKey,
    func,
    Boolean,
    text,
)
from sqlalchemy.orm import declarative_base, sessionmaker, relationship
from sqlalchemy import and_
from sqlalchemy.dialects.mysql import MEDIUMTEXT


Base = declarative_base()


class SearchResult(Base):
    __tablename__ = "rug_results"

    id = Column(Integer, primary_key=True, autoincrement=True)
    folio = Column(String(64), nullable=True)
    otorgante = Column(String(512), nullable=True)
    acreedor = Column(String(512), nullable=True)
    tipo_garantia = Column(String(256), nullable=True)
    estado = Column(String(128), nullable=True)
    fecha_registro = Column(String(128), nullable=True)
    detalle_url = Column(Text, nullable=True)
    # Nuevo: criterio de búsqueda de descripción de bienes (cuando aplica)
    search_desc_bienes = Column(String(512), nullable=True)
    raw_json = Column(Text, nullable=False)
    created_at = Column(DateTime, server_default=func.now(), nullable=False)

    details = relationship("ResultDetail", back_populates="result", cascade="all, delete-orphan")

    def __repr__(self) -> str:
        return f"<SearchResult id={self.id} folio={self.folio}>"


class ResultDetail(Base):
    __tablename__ = "rug_details"

    id = Column(Integer, primary_key=True, autoincrement=True)
    result_id = Column(Integer, ForeignKey("rug_results.id", ondelete="CASCADE"), nullable=False)
    raw_json = Column(Text, nullable=False)
    created_at = Column(DateTime, server_default=func.now(), nullable=False)

    result = relationship("SearchResult", back_populates="details")

    def __repr__(self) -> str:
        return f"<ResultDetail id={self.id} result_id={self.result_id}>"


class DetailStructured(Base):
    __tablename__ = "rug_detail_structured"

    id = Column(Integer, primary_key=True, autoincrement=True)
    result_id = Column(Integer, ForeignKey("rug_results.id", ondelete="CASCADE"), nullable=False)
    numero_garantia = Column(String(64), nullable=True)
    fecha_inscripcion = Column(String(128), nullable=True)
    fecha_ultimo_asiento = Column(String(128), nullable=True)
    tipo_asiento = Column(String(128), nullable=True)
    fecha_asiento = Column(String(128), nullable=True)
    nombre_acreedor = Column(String(512), nullable=True)
    vigencia = Column(String(64), nullable=True)
    otorgante_nombre = Column(String(512), nullable=True)
    otorgante_tipo_persona = Column(String(128), nullable=True)
    otorgante_folio_electronico = Column(String(64), nullable=True)
    otorgante_tiene_rfc = Column(String(64), nullable=True)
    deudores_json = Column(Text, nullable=True)
    tipo_garantia_mobiliaria = Column(Text, nullable=True)
    acto_fecha_celebracion = Column(String(128), nullable=True)
    monto_maximo_garantizado = Column(String(128), nullable=True)
    bienes_objeto = Column(Text, nullable=True)
    descripcion_bienes = Column(MEDIUMTEXT, nullable=True)
    obligacion_texto = Column(Text, nullable=True)
    obligacion_fecha_celebracion = Column(String(128), nullable=True)
    obligacion_fecha_terminacion = Column(String(128), nullable=True)
    terminos_obligacion = Column(Text, nullable=True)
    historico_json = Column(Text, nullable=True)
    descripcion_bienes_procesada = Column(Boolean, nullable=False, default=False)
    created_at = Column(DateTime, server_default=func.now(), nullable=False)

    def __repr__(self) -> str:
        return f"<DetailStructured id={self.id} result_id={self.result_id} numero_garantia={self.numero_garantia}>"


class DetailCobro(Base):
    __tablename__ = "rug_detail_cobros"

    id = Column(Integer, primary_key=True, autoincrement=True)
    result_id = Column(Integer, ForeignKey("rug_results.id", ondelete="CASCADE"), nullable=False)
    indice = Column(Integer, nullable=True)
    no_identificacion = Column(String(64), nullable=True)
    numero_cliente = Column(String(64), nullable=True)
    nombre_arrendatario = Column(String(512), nullable=True)
    bien_arrendado = Column(String(128), nullable=True)
    descripcion_general = Column(Text, nullable=True)
    fecha_inicio = Column(String(64), nullable=True)
    fecha_vencimiento = Column(String(64), nullable=True)
    pagos_pendientes = Column(Integer, nullable=True)
    monto_renta_iva = Column(String(64), nullable=True)
    valor_factura_iva = Column(String(64), nullable=True)
    valor_nominal_iva = Column(String(64), nullable=True)
    valor_presente_iva = Column(String(64), nullable=True)
    valor_residual_iva = Column(String(64), nullable=True)
    created_at = Column(DateTime, server_default=func.now(), nullable=False)

    def __repr__(self) -> str:
        return f"<DetailCobro id={self.id} result_id={self.result_id} ident={self.no_identificacion}>"


class ResultSummary(Base):
    __tablename__ = "rug_summary"

    id = Column(Integer, primary_key=True, autoincrement=True)
    numero_garantia = Column(String(64), nullable=True)
    numero_operacion = Column(String(64), nullable=True)
    tipo_operacion = Column(String(128), nullable=True)
    otorgante = Column(String(512), nullable=True)
    folio_electronico = Column(String(64), nullable=True)
    fecha_inscripcion = Column(String(128), nullable=True)
    tipo_bienes_muebles = Column(String(256), nullable=True)
    operacion_text = Column(String(128), nullable=True)
    operacion_url = Column(Text, nullable=True)
    detalle_url = Column(Text, nullable=True)
    raw_json = Column(Text, nullable=False)
    detalle_procesado = Column(Boolean, nullable=False, default=False)
    created_at = Column(DateTime, server_default=func.now(), nullable=False)

    def __repr__(self) -> str:
        return f"<ResultSummary id={self.id} folio_electronico={self.folio_electronico}>"


class VINUpload(Base):
    __tablename__ = "vin_uploads"

    id = Column(Integer, primary_key=True, autoincrement=True)
    batch_folio = Column(String(64), nullable=False, index=True)
    dealer_brand = Column(String(128), nullable=True)
    manufacturer = Column(String(128), nullable=True)
    model = Column(String(128), nullable=True)
    model_year = Column(String(32), nullable=True)
    origination_state_dealer = Column(String(128), nullable=True)
    customer_state = Column(String(128), nullable=True)
    vin = Column(String(64), nullable=True, index=True)
    # Campos de resultado (se guardan en la misma tabla)
    matched_numero_garantia = Column(String(64), nullable=True)
    matched_fecha_inscripcion = Column(String(128), nullable=True)
    matched_fecha_ultimo_asiento = Column(String(128), nullable=True)
    matched_nombre_acreedor = Column(String(512), nullable=True)
    matched_nombre_otorgante = Column(String(512), nullable=True)
    matched_fecha_asiento = Column(String(128), nullable=True)
    status = Column(String(32), nullable=True, index=True)
    created_at = Column(DateTime, server_default=func.now(), nullable=False)

    def __repr__(self) -> str:
        return f"<VINUpload id={self.id} batch_folio={self.batch_folio} vin={self.vin}>"


class DetailVin(Base):
    __tablename__ = "rug_detail_vins"

    id = Column(Integer, primary_key=True, autoincrement=True)
    result_id = Column(Integer, ForeignKey("rug_results.id", ondelete="CASCADE"), nullable=False)
    vin = Column(String(32), nullable=False, index=True)
    line_index = Column(Integer, nullable=True)
    line_text = Column(Text, nullable=True)
    created_at = Column(DateTime, server_default=func.now(), nullable=False)

    def __repr__(self) -> str:
        return f"<DetailVin id={self.id} result_id={self.result_id} vin={self.vin}>"


class VINDescMatch(Base):
    __tablename__ = "vin_desc_matches"

    id = Column(Integer, primary_key=True, autoincrement=True)
    batch_folio = Column(String(64), nullable=False, index=True)
    vin = Column(String(64), nullable=False, index=True)
    numero_garantia = Column(String(64), nullable=True, index=True)
    fecha_inscripcion = Column(String(128), nullable=True)
    fecha_ultimo_asiento = Column(String(128), nullable=True)
    nombre_acreedor = Column(String(512), nullable=True)
    nombre_otorgante = Column(String(512), nullable=True)
    fecha_asiento = Column(String(128), nullable=True)
    detalle_faltante = Column(Boolean, nullable=False, default=False)
    structured_id = Column(Integer, ForeignKey("rug_detail_structured.id", ondelete="SET NULL"), nullable=True)
    created_at = Column(DateTime, server_default=func.now(), nullable=False)

    def __repr__(self) -> str:
        return f"<VINDescMatch id={self.id} batch_folio={self.batch_folio} vin={self.vin} garantia={self.numero_garantia}>"


def make_engine(db_url: str):
    return create_engine(db_url, pool_pre_ping=True, future=True)


def make_session(engine):
    return sessionmaker(bind=engine, expire_on_commit=False)()


def ensure_schema(engine):
    Base.metadata.create_all(engine)


def ensure_extra_columns(engine):
    """Asegura columnas nuevas en tablas existentes (MySQL).
    Añade:
      - rug_summary.detalle_procesado TINYINT(1) DEFAULT 0 NOT NULL
      - rug_detail_structured.descripcion_bienes_procesada TINYINT(1) DEFAULT 0 NOT NULL
      - rug_results.search_desc_bienes VARCHAR(512) NULL
    """
    try:
        with engine.connect() as conn:
            # rug_results.search_desc_bienes
            try:
                res = conn.execute(text("SHOW COLUMNS FROM rug_results LIKE 'search_desc_bienes'"))
                if res.fetchone() is None:
                    conn.execute(text("ALTER TABLE rug_results ADD COLUMN search_desc_bienes VARCHAR(512) NULL"))
            except Exception:
                pass
            # rug_summary.detalle_procesado
            try:
                res = conn.execute(text("SHOW COLUMNS FROM rug_summary LIKE 'detalle_procesado'"))
                if res.fetchone() is None:
                    conn.execute(text("ALTER TABLE rug_summary ADD COLUMN detalle_procesado TINYINT(1) NOT NULL DEFAULT 0"))
            except Exception:
                pass
            # rug_detail_structured.descripcion_bienes_procesada
            try:
                res = conn.execute(text("SHOW COLUMNS FROM rug_detail_structured LIKE 'descripcion_bienes_procesada'"))
                if res.fetchone() is None:
                    conn.execute(text("ALTER TABLE rug_detail_structured ADD COLUMN descripcion_bienes_procesada TINYINT(1) NOT NULL DEFAULT 0"))
            except Exception:
                pass
            # Asegurar tamaño de descripcion_bienes como MEDIUMTEXT para evitar DataError 1406
            try:
                res = conn.execute(text("SHOW COLUMNS FROM rug_detail_structured LIKE 'descripcion_bienes'"))
                row = res.fetchone()
                col_type = None
                try:
                    col_type = row._mapping.get('Type') if row is not None else None
                except Exception:
                    try:
                        col_type = row[1] if row is not None else None
                    except Exception:
                        col_type = None
                low = (col_type or '').lower()
                if (not low) or (low in ("text", "tinytext")) or low.startswith("varchar"):
                    conn.execute(text("ALTER TABLE rug_detail_structured MODIFY COLUMN descripcion_bienes MEDIUMTEXT NULL"))
            except Exception:
                pass
    except Exception:
        # Si falla (dialecto distinto o privilegios), continuar sin bloquear
        pass


def backfill_search_desc_bienes(session, limit: int | None = None) -> int:
    """Rellena `search_desc_bienes` en rug_results leyendo `__search_desc_bienes__` de raw_json.
    Retorna la cantidad de filas actualizadas.
    """
    try:
        q = session.query(SearchResult).filter(SearchResult.search_desc_bienes.is_(None))
        if limit:
            q = q.limit(limit)
        rows = q.all()
        updated = 0
        for r in rows:
            try:
                data = json.loads(r.raw_json or "{}")
            except Exception:
                data = {}
            val = data.get("__search_desc_bienes__")
            if val:
                try:
                    s = str(val)
                except Exception:
                    s = val
                r.search_desc_bienes = s[:512]
                updated += 1
        if updated:
            session.flush()
            session.commit()
        return updated
    except Exception:
        return 0


def ensure_vin_uploads_extra_columns(engine):
    """Asegura columnas de coincidencias en vin_uploads (si ya existía la tabla).
    Añade: matched_* para guardar resultados en la misma tabla.
    """
    try:
        with engine.connect() as conn:
            cols = {
                "matched_numero_garantia": "VARCHAR(64)",
                "matched_fecha_inscripcion": "VARCHAR(128)",
                "matched_fecha_ultimo_asiento": "VARCHAR(128)",
                "matched_nombre_acreedor": "VARCHAR(512)",
                "matched_nombre_otorgante": "VARCHAR(512)",
                "matched_fecha_asiento": "VARCHAR(128)",
            }
            for name, ddl in cols.items():
                try:
                    res = conn.execute(text(f"SHOW COLUMNS FROM vin_uploads LIKE '{name}'"))
                    if res.fetchone() is None:
                        conn.execute(text(f"ALTER TABLE vin_uploads ADD COLUMN {name} {ddl} NULL"))
                except Exception:
                    pass
    except Exception:
        pass


def structured_exists_for_garantia(session, numero_garantia: str | None) -> bool:
    if not numero_garantia:
        return False
    try:
        return session.query(DetailStructured.id).filter(DetailStructured.numero_garantia == numero_garantia).first() is not None
    except Exception:
        return False


def mark_summary_processed_by_garantia(session, numero_garantia: str | None) -> int:
    """Marca como procesado el detalle para todos los resúmenes con el mismo número de garantía.
    Retorna cuántas filas se marcaron.
    """
    if not numero_garantia:
        return 0
    try:
        rows = session.query(ResultSummary).filter(ResultSummary.numero_garantia == numero_garantia).all()
        cnt = 0
        for r in rows:
            if not r.detalle_procesado:
                r.detalle_procesado = True
                cnt += 1
        session.flush()
        return cnt
    except Exception:
        return 0


def mark_descripcion_bienes_procesada(session, numero_garantia: str | None) -> int:
    """Marca como procesada la descripción de bienes para todos los detalles estructurados de la garantía.
    Retorna cuántas filas se marcaron.
    """
    if not numero_garantia:
        return 0
    try:
        rows = session.query(DetailStructured).filter(DetailStructured.numero_garantia == numero_garantia).all()
        cnt = 0
        for ds in rows:
            if not ds.descripcion_bienes_procesada:
                ds.descripcion_bienes_procesada = True
                cnt += 1
        session.flush()
        return cnt
    except Exception:
        return 0


def insert_result(session, row_dict: dict, detalle_url: str | None) -> SearchResult:
    def strip_accents(s: str) -> str:
        try:
            import unicodedata
            return ''.join(c for c in unicodedata.normalize('NFD', s or '') if unicodedata.category(c) != 'Mn')
        except Exception:
            return s or ''

    def normalize(k: str):
        return strip_accents((k or "").strip().lower())

    # Intentar mapear campos comunes usando heurísticas de encabezados
    folio = (
        row_dict.get("Folio")
        or row_dict.get("folio")
        or row_dict.get("Folio RUG")
        or row_dict.get("Folio electrónico")
        or row_dict.get("Folio mercantil")
    )
    otorgante = None
    acreedor = None
    tipo_garantia = None
    estado = None
    fecha_registro = None

    for k, v in row_dict.items():
        nk = normalize(k)
        if folio is None and ("folio" in nk):
            folio = v
        if otorgante is None and ("otorgante" in nk or "deudor" in nk):
            otorgante = v
        if acreedor is None and "acreedor" in nk:
            acreedor = v
        if tipo_garantia is None and ("garant" in nk or "tipo" in nk):
            tipo_garantia = v
        if estado is None and ("estado" in nk or "situacion" in nk):
            estado = v
        if fecha_registro is None and ("fecha" in nk and ("registro" in nk or "inscrip" in nk)):
            fecha_registro = v

    # Fallback: si no se identificó un folio en encabezados, usar el criterio de búsqueda
    if folio is None:
        folio = row_dict.get("__search_folio__")

    # Capturar criterio de búsqueda por descripción de bienes si viene en la fila
    search_desc = row_dict.get("__search_desc_bienes__")

    def clamp(val: str | None, max_len: int) -> str | None:
        if val is None:
            return None
        try:
            s = str(val)
        except Exception:
            s = val
        return s[:max_len]

    sr = SearchResult(
        folio=clamp(folio, 64),
        otorgante=clamp(otorgante, 512),
        acreedor=clamp(acreedor, 512),
        tipo_garantia=clamp(tipo_garantia, 256),
        estado=clamp(estado, 128),
        fecha_registro=clamp(fecha_registro, 128),
        detalle_url=detalle_url,
        search_desc_bienes=clamp(search_desc, 512),
        raw_json=json.dumps(row_dict, ensure_ascii=False),
    )
    session.add(sr)
    session.flush()  # para obtener sr.id
    return sr


def insert_detail(session, result_id: int, detail_dict: dict) -> ResultDetail:
    rd = ResultDetail(result_id=result_id, raw_json=json.dumps(detail_dict, ensure_ascii=False))
    session.add(rd)
    session.flush()
    return rd


def insert_detail_structured(session, result_id: int, detail_dict: dict) -> DetailStructured:
    ds = DetailStructured(
        result_id=result_id,
        numero_garantia=detail_dict.get("numero_garantia"),
        fecha_inscripcion=detail_dict.get("fecha_inscripcion"),
        fecha_ultimo_asiento=detail_dict.get("fecha_ultimo_asiento"),
        tipo_asiento=detail_dict.get("tipo_asiento"),
        fecha_asiento=detail_dict.get("fecha_asiento"),
        nombre_acreedor=detail_dict.get("nombre_acreedor"),
        vigencia=detail_dict.get("vigencia"),
        otorgante_nombre=detail_dict.get("otorgante_nombre"),
        otorgante_tipo_persona=detail_dict.get("otorgante_tipo_persona"),
        otorgante_folio_electronico=detail_dict.get("otorgante_folio_electronico"),
        otorgante_tiene_rfc=detail_dict.get("otorgante_tiene_rfc"),
        deudores_json=json.dumps(detail_dict.get("deudores"), ensure_ascii=False) if detail_dict.get("deudores") else None,
        tipo_garantia_mobiliaria=detail_dict.get("tipo_garantia_mobiliaria"),
        acto_fecha_celebracion=detail_dict.get("acto_fecha_celebracion"),
        monto_maximo_garantizado=detail_dict.get("monto_maximo_garantizado"),
        bienes_objeto=detail_dict.get("bienes_objeto"),
        descripcion_bienes=detail_dict.get("descripcion_bienes"),
        obligacion_texto=detail_dict.get("obligacion_texto"),
        obligacion_fecha_celebracion=detail_dict.get("obligacion_fecha_celebracion"),
        obligacion_fecha_terminacion=detail_dict.get("obligacion_fecha_terminacion"),
        terminos_obligacion=detail_dict.get("terminos_obligacion"),
        historico_json=json.dumps(detail_dict.get("historico"), ensure_ascii=False) if detail_dict.get("historico") else None,
    )
    session.add(ds)
    session.flush()
    return ds


def insert_cobro_items(session, result_id: int, items: list[dict]) -> list[DetailCobro]:
    created: list[DetailCobro] = []
    for it in items or []:
        dc = DetailCobro(
            result_id=result_id,
            indice=it.get("indice"),
            no_identificacion=it.get("no_identificacion"),
            numero_cliente=it.get("numero_cliente"),
            nombre_arrendatario=it.get("nombre_arrendatario"),
            bien_arrendado=it.get("bien_arrendado"),
            descripcion_general=it.get("descripcion_general"),
            fecha_inicio=it.get("fecha_inicio"),
            fecha_vencimiento=it.get("fecha_vencimiento"),
            pagos_pendientes=it.get("pagos_pendientes"),
            monto_renta_iva=it.get("monto_renta_iva"),
            valor_factura_iva=it.get("valor_factura_iva"),
            valor_nominal_iva=it.get("valor_nominal_iva"),
            valor_presente_iva=it.get("valor_presente_iva"),
            valor_residual_iva=it.get("valor_residual_iva"),
        )
        session.add(dc)
        created.append(dc)
    session.flush()
    return created


def insert_summary_row(session, row_dict: dict) -> ResultSummary:
    def strip_accents(s: str) -> str:
        try:
            import unicodedata
            return ''.join(c for c in unicodedata.normalize('NFD', s or '') if unicodedata.category(c) != 'Mn')
        except Exception:
            return s or ''

    def normalize(k: str):
        return strip_accents((k or "").strip().lower())

    def contains_all(nk: str, tokens):
        for t in tokens:
            if isinstance(t, tuple):
                if not any(x in nk for x in t):
                    return False
            else:
                if t not in nk:
                    return False
        return True

    # Indexar por clave normalizada
    index = {normalize(k): v for k, v in row_dict.items()}

    def pick(*tokens):
        for nk, v in index.items():
            if contains_all(nk, tokens):
                return v
        return None

    numero_garantia = pick(("numero", "número"), "garant")
    numero_operacion = pick(("numero", "número"), ("operacion", "operación"))
    tipo_operacion = pick("tipo", ("operacion", "operación"))
    otorgante = pick("otorgante") or pick("deudor")
    folio_electronico = pick("folio", ("elect", "mercantil")) or row_dict.get("__search_folio__")
    fecha_inscripcion = pick("fecha", "inscrip")
    tipo_bienes_muebles = pick("bienes") or pick("muebles")
    operacion_text = pick(("operacion", "operación")) or row_dict.get("__operacion_text__")
    operacion_url = row_dict.get("__operacion_url__")
    detalle_url = row_dict.get("__detail_url__")

    def clamp(val: str | None, max_len: int) -> str | None:
        if val is None:
            return None
        try:
            s = str(val)
        except Exception:
            s = val
        return s[:max_len]

    def clean_url(u: str | None) -> str | None:
        if not u:
            return None
        try:
            u2 = str(u).strip()
            # remover comillas invertidas que puedan venir del origen
            if u2.startswith("`") and u2.endswith("`"):
                u2 = u2[1:-1].strip()
            return u2
        except Exception:
            return u

    rs = ResultSummary(
        numero_garantia=clamp(numero_garantia, 64),
        numero_operacion=clamp(numero_operacion, 64),
        tipo_operacion=clamp(tipo_operacion, 128),
        otorgante=clamp(otorgante, 512),
        folio_electronico=clamp(folio_electronico, 64),
        fecha_inscripcion=clamp(fecha_inscripcion, 128),
        tipo_bienes_muebles=clamp(tipo_bienes_muebles, 256),
        operacion_text=clamp(operacion_text, 128),
        operacion_url=clean_url(operacion_url),
        detalle_url=clean_url(detalle_url),
        raw_json=json.dumps(row_dict, ensure_ascii=False),
    )
    session.add(rs)
    session.flush()
    return rs


def upsert_summary_row(session, row_dict: dict) -> ResultSummary:
    """Inserta o actualiza un resumen usando clave (numero_garantia, numero_operacion, tipo_operacion)."""
    # Reutilizamos la lógica de mapeo de insert_summary_row para extraer llaves
    def strip_accents(s: str) -> str:
        try:
            import unicodedata
            return ''.join(c for c in unicodedata.normalize('NFD', s or '') if unicodedata.category(c) != 'Mn')
        except Exception:
            return s or ''

    def normalize(k: str):
        return strip_accents((k or "").strip().lower())

    def contains_all(nk: str, tokens):
        for t in tokens:
            if isinstance(t, tuple):
                if not any(x in nk for x in t):
                    return False
            else:
                if t not in nk:
                    return False
        return True

    index = {normalize(k): v for k, v in row_dict.items()}

    def pick(*tokens):
        for nk, v in index.items():
            if contains_all(nk, tokens):
                return v
        return None

    numero_garantia = pick(("numero", "número"), "garant")
    numero_operacion = pick(("numero", "número"), ("operacion", "operación"))
    tipo_operacion = pick("tipo", ("operacion", "operación"))

    # Si faltan llaves, insert simple
    if not numero_garantia or not numero_operacion or not tipo_operacion:
        return insert_summary_row(session, row_dict)

    # Buscar existente
    existing = session.query(ResultSummary).filter(
        and_(
            ResultSummary.numero_garantia == numero_garantia,
            ResultSummary.numero_operacion == numero_operacion,
            ResultSummary.tipo_operacion == tipo_operacion,
        )
    ).first()

    if not existing:
        return insert_summary_row(session, row_dict)

    # Actualizar campos con nuevos valores
    otorgante = pick("otorgante") or pick("deudor")
    folio_electronico = pick("folio", ("elect", "mercantil")) or row_dict.get("__search_folio__")
    fecha_inscripcion = pick("fecha", "inscrip")
    tipo_bienes_muebles = pick("bienes") or pick("muebles")
    operacion_text = pick(("operacion", "operación")) or row_dict.get("__operacion_text__")
    operacion_url = row_dict.get("__operacion_url__")
    detalle_url = row_dict.get("__detail_url__")

    def clamp(val: str | None, max_len: int) -> str | None:
        if val is None:
            return None
        try:
            s = str(val)
        except Exception:
            s = val
        return s[:max_len]

    def clean_url(u: str | None) -> str | None:
        if not u:
            return None
        try:
            u2 = str(u).strip()
            if u2.startswith("`") and u2.endswith("`"):
                u2 = u2[1:-1].strip()
            return u2
        except Exception:
            return u

    existing.otorgante = clamp(otorgante, 512)
    existing.folio_electronico = clamp(folio_electronico, 64)
    existing.fecha_inscripcion = clamp(fecha_inscripcion, 128)
    existing.tipo_bienes_muebles = clamp(tipo_bienes_muebles, 256)
    existing.operacion_text = clamp(operacion_text, 128)
    existing.operacion_url = clean_url(operacion_url)
    existing.detalle_url = clean_url(detalle_url)
    existing.raw_json = json.dumps(row_dict, ensure_ascii=False)
    session.flush()
    return existing


def find_result_by_detalle_url(session, detalle_url: str | None) -> SearchResult | None:
    """Busca un SearchResult existente por su detalle_url exacto."""
    if not detalle_url:
        return None
    try:
        return session.query(SearchResult).filter(SearchResult.detalle_url == detalle_url).first()
    except Exception:
        return None


def insert_result_if_absent(session, row_dict: dict, detalle_url: str | None) -> SearchResult | None:
    """Inserta en rug_results solo si no existe un registro con el mismo detalle_url."""
    existing = find_result_by_detalle_url(session, detalle_url)
    if existing:
        # Actualiza trazabilidad del criterio de búsqueda si viene en la fila
        try:
            val = row_dict.get("__search_desc_bienes__")
            if val:
                try:
                    s = str(val)
                except Exception:
                    s = val
                existing.search_desc_bienes = s[:512]
                session.flush()
        except Exception:
            pass
        return None
    return insert_result(session, row_dict, detalle_url)


def _extract_summary_keys(row_dict: dict) -> tuple[str | None, str | None, str | None]:
    """Extrae (numero_garantia, numero_operacion, tipo_operacion) con heurísticas de encabezados."""
    def strip_accents(s: str) -> str:
        try:
            import unicodedata
            return ''.join(c for c in unicodedata.normalize('NFD', s or '') if unicodedata.category(c) != 'Mn')
        except Exception:
            return s or ''

    def normalize(k: str):
        return strip_accents((k or "").strip().lower())

    def contains_all(nk: str, tokens):
        for t in tokens:
            if isinstance(t, tuple):
                if not any(x in nk for x in t):
                    return False
            else:
                if t not in nk:
                    return False
        return True

    index = {normalize(k): v for k, v in row_dict.items()}

    def pick(*tokens):
        for nk, v in index.items():
            if contains_all(nk, tokens):
                return v
        return None

    numero_garantia = pick(("numero", "número"), "garant")
    numero_operacion = pick(("numero", "número"), ("operacion", "operación"))
    tipo_operacion = pick("tipo", ("operacion", "operación"))
    return numero_garantia, numero_operacion, tipo_operacion


def insert_summary_row_if_absent(session, row_dict: dict) -> ResultSummary | None:
    """Inserta en rug_summary solo si no existe por (numero_garantia, numero_operacion, tipo_operacion)."""
    numero_garantia, numero_operacion, tipo_operacion = _extract_summary_keys(row_dict)
    if numero_garantia and numero_operacion and tipo_operacion:
        existing = session.query(ResultSummary).filter(
            and_(
                ResultSummary.numero_garantia == numero_garantia,
                ResultSummary.numero_operacion == numero_operacion,
                ResultSummary.tipo_operacion == tipo_operacion,
            )
        ).first()
        if existing:
            return None
    return insert_summary_row(session, row_dict)


def insert_detail_structured_if_absent(session, result_id: int, detail_dict: dict) -> DetailStructured | None:
    """Inserta detalle estructurado solo si no existe por (numero_garantia, fecha_inscripcion)."""
    numero_garantia = detail_dict.get("numero_garantia")
    fecha_inscripcion = detail_dict.get("fecha_inscripcion")
    if numero_garantia and fecha_inscripcion:
        existing = session.query(DetailStructured).filter(
            and_(
                DetailStructured.numero_garantia == numero_garantia,
                DetailStructured.fecha_inscripcion == fecha_inscripcion,
            )
        ).first()
        if existing:
            return None
    return insert_detail_structured(session, result_id, detail_dict)

def upsert_detail_structured(session, result_id: int, detail_dict: dict) -> DetailStructured:
    """Inserta o actualiza detalle estructurado por (numero_garantia, fecha_inscripcion)."""
    numero_garantia = detail_dict.get("numero_garantia")
    fecha_inscripcion = detail_dict.get("fecha_inscripcion")
    if not numero_garantia or not fecha_inscripcion:
        return insert_detail_structured(session, result_id, detail_dict)

    existing = session.query(DetailStructured).filter(
        and_(
            DetailStructured.numero_garantia == numero_garantia,
            DetailStructured.fecha_inscripcion == fecha_inscripcion,
        )
    ).first()

    if not existing:
        return insert_detail_structured(session, result_id, detail_dict)

    # Actualizar campos
    existing.result_id = result_id
    existing.fecha_ultimo_asiento = detail_dict.get("fecha_ultimo_asiento")
    existing.tipo_asiento = detail_dict.get("tipo_asiento")
    existing.fecha_asiento = detail_dict.get("fecha_asiento")
    existing.nombre_acreedor = detail_dict.get("nombre_acreedor")
    existing.vigencia = detail_dict.get("vigencia")
    existing.otorgante_nombre = detail_dict.get("otorgante_nombre")
    existing.otorgante_tipo_persona = detail_dict.get("otorgante_tipo_persona")
    existing.otorgante_folio_electronico = detail_dict.get("otorgante_folio_electronico")
    existing.otorgante_tiene_rfc = detail_dict.get("otorgante_tiene_rfc")
    existing.deudores_json = json.dumps(detail_dict.get("deudores"), ensure_ascii=False) if detail_dict.get("deudores") else None
    existing.tipo_garantia_mobiliaria = detail_dict.get("tipo_garantia_mobiliaria")
    existing.acto_fecha_celebracion = detail_dict.get("acto_fecha_celebracion")
    existing.monto_maximo_garantizado = detail_dict.get("monto_maximo_garantizado")
    existing.bienes_objeto = detail_dict.get("bienes_objeto")
    existing.descripcion_bienes = detail_dict.get("descripcion_bienes")
    existing.obligacion_texto = detail_dict.get("obligacion_texto")
    existing.obligacion_fecha_celebracion = detail_dict.get("obligacion_fecha_celebracion")
    existing.obligacion_fecha_terminacion = detail_dict.get("obligacion_fecha_terminacion")
    existing.terminos_obligacion = detail_dict.get("terminos_obligacion")
    existing.historico_json = json.dumps(detail_dict.get("historico"), ensure_ascii=False) if detail_dict.get("historico") else None
    session.flush()
    return existing


def find_structured_by_desc(session, texto: str, limit: int | None = None) -> list[DetailStructured]:
    """Busca coincidencias en descripcion_bienes que contenga el texto indicado."""
    q = session.query(DetailStructured).filter(DetailStructured.descripcion_bienes.ilike(f"%{texto}%"))
    if limit:
        q = q.limit(limit)
    return q.all()


def find_structured_by_vin(session, vin: str, limit: int | None = None) -> list[DetailStructured]:
    """Busca coincidencias por VIN usando rug_detail_vins; igualdad exacta con normalización."""
    norm = re.sub(r"[^A-Za-z0-9]", "", (vin or "").strip()).upper()[:17]
    if not norm:
        return []
    q = (
        session.query(DetailStructured)
        .join(DetailVin, DetailVin.result_id == DetailStructured.result_id)
        .filter(DetailVin.vin == norm)
    )
    if limit:
        q = q.limit(limit)
    return q.all()


def find_summary_by_folio(session, folio: str, limit: int | None = None) -> list[ResultSummary]:
    """Busca en rug_summary por folio electrónico (parcial, ilike)."""
    q = session.query(ResultSummary).filter(ResultSummary.folio_electronico.ilike(f"%{folio}%"))
    if limit:
        q = q.limit(limit)
    return q.all()


def find_summary_by_otorgante(session, otorgante: str, limit: int | None = None) -> list[ResultSummary]:
    """Busca en rug_summary por nombre de otorgante (parcial, ilike)."""
    q = session.query(ResultSummary).filter(ResultSummary.otorgante.ilike(f"%{otorgante}%"))
    if limit:
        q = q.limit(limit)
    return q.all()


def insert_vin_uploads(session, batch_folio: str, rows: list[dict]) -> int:
    """Inserta filas del Excel en la tabla vin_uploads, asignando el mismo batch_folio.
    Espera llaves: dealer_brand, manufacturer, model, model_year, origination_state_dealer, customer_state, vin.
    Devuelve el número de filas insertadas.
    """
    def clamp(val: str | None, max_len: int) -> str | None:
        if val is None:
            return None
        try:
            s = str(val)
        except Exception:
            s = val
        return s[:max_len]

    inserted = 0
    for r in rows:
        obj = VINUpload(
            batch_folio=clamp(batch_folio, 64) or "",
            dealer_brand=clamp(r.get("dealer_brand"), 128),
            manufacturer=clamp(r.get("manufacturer"), 128),
            model=clamp(r.get("model"), 128),
            model_year=clamp(r.get("model_year"), 32),
            origination_state_dealer=clamp(r.get("origination_state_dealer"), 128),
            customer_state=clamp(r.get("customer_state"), 128),
            vin=clamp(r.get("vin"), 64),
        )
        session.add(obj)
        inserted += 1
    session.flush()
    return inserted


def update_vin_match_fields(
    session,
    batch_folio: str,
    vin: str,
    match: dict,
) -> int:
    """Actualiza campos matched_* en vin_uploads para un VIN dentro de un batch.
    Devuelve número de filas afectadas.
    match espera llaves: numero_garantia, fecha_inscripcion, fecha_ultimo_asiento,
    nombre_acreedor, nombre_otorgante, fecha_asiento.
    """
    def clamp(val: str | None, max_len: int) -> str | None:
        if val is None:
            return None
        try:
            s = str(val)
        except Exception:
            s = val
        return s[:max_len]

    rows = (
        session.query(VINUpload)
        .filter(VINUpload.batch_folio == batch_folio, VINUpload.vin == vin)
        .all()
    )
    for r in rows:
        r.matched_numero_garantia = clamp(match.get("numero_garantia"), 64)
        r.matched_fecha_inscripcion = clamp(match.get("fecha_inscripcion"), 128)
        r.matched_fecha_ultimo_asiento = clamp(match.get("fecha_ultimo_asiento"), 128)
        r.matched_nombre_acreedor = clamp(match.get("nombre_acreedor"), 512)
        r.matched_nombre_otorgante = clamp(match.get("nombre_otorgante"), 512)
        r.matched_fecha_asiento = clamp(match.get("fecha_asiento"), 128)
    session.flush()
    return len(rows)


def _get_mysql_version(engine) -> tuple[int, int, str | None]:
    """Obtiene versión de MySQL (major, minor, texto). Si falla, devuelve (0,0,None)."""
    try:
        with engine.connect() as conn:
            row = conn.execute(text("SELECT VERSION()")).fetchone()
            if not row:
                return (0, 0, None)
            ver = str(row[0])
            try:
                base = ver.split('-')[0]
                parts = base.split('.')
                major = int(parts[0]) if len(parts) > 0 else 0
                minor = int(parts[1]) if len(parts) > 1 else 0
                return (major, minor, ver)
            except Exception:
                return (0, 0, ver)
    except Exception:
        return (0, 0, None)


def ensure_vin_merge_procedure(engine) -> bool:
    """Crea (o recrea) el procedimiento sp_update_vin_matches para actualizar vin_uploads.matched_*.
    Usa ventanas si MySQL >= 8.0; en 5.7 aplica anti-join con desempate por id.
    Devuelve True si el procedimiento existe al final, False en caso contrario.
    """
    major, minor, ver_text = _get_mysql_version(engine)
    # Tratar MariaDB aparte: aunque pueda tener funciones similares, evitamos CTE/ventanas por compatibilidad
    is_mariadb = bool(ver_text and ('mariadb' in ver_text.lower()))
    is_v8 = (major >= 8) and (not is_mariadb)

    # Procedimiento para MySQL 8.0 (usa ROW_NUMBER() y REGEXP_REPLACE para normalizar)
    proc_v8 = (
        "DROP PROCEDURE IF EXISTS sp_update_vin_matches;\n"
        "CREATE PROCEDURE sp_update_vin_matches(IN p_batch_folio VARCHAR(64))\n"
        "BEGIN\n"
        "  DROP TEMPORARY TABLE IF EXISTS tmp_vin_matches;\n"
        "  CREATE TEMPORARY TABLE tmp_vin_matches (\n"
        "    batch_folio VARCHAR(64),\n"
        "    vin VARCHAR(64),\n"
        "    numero_garantia VARCHAR(64),\n"
        "    fecha_inscripcion VARCHAR(128),\n"
        "    fecha_ultimo_asiento VARCHAR(128),\n"
        "    nombre_acreedor VARCHAR(512),\n"
        "    nombre_otorgante VARCHAR(512),\n"
        "    fecha_asiento VARCHAR(128)\n"
        "  );\n"
        "\n"
        "  INSERT INTO tmp_vin_matches (batch_folio, vin, numero_garantia, fecha_inscripcion, fecha_ultimo_asiento, nombre_acreedor, nombre_otorgante, fecha_asiento)\n"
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
        "    JOIN rug_detail_vins dv\n"
        "      ON v.vin IS NOT NULL\n"
        "     AND dv.vin IS NOT NULL\n"
        "     AND LEFT(REGEXP_REPLACE(LOWER(v.vin), '[^a-z0-9]', ''), 17) = LEFT(REGEXP_REPLACE(LOWER(dv.vin), '[^a-z0-9]', ''), 17)\n"
        "    JOIN rug_detail_structured rds\n"
        "      ON rds.result_id = dv.result_id\n"
        "    WHERE v.batch_folio = p_batch_folio\n"
        "  ) AS ranked\n"
        "  WHERE rn = 1;\n"
        "\n"
        "  UPDATE vin_uploads v\n"
        "  JOIN tmp_vin_matches m\n"
        "    ON v.batch_folio = m.batch_folio AND v.vin = m.vin\n"
        "  SET v.matched_numero_garantia = m.numero_garantia,\n"
        "      v.matched_fecha_inscripcion = m.fecha_inscripcion,\n"
        "      v.matched_fecha_ultimo_asiento = m.fecha_ultimo_asiento,\n"
        "      v.matched_nombre_acreedor = m.nombre_acreedor,\n"
        "      v.matched_nombre_otorgante = m.nombre_otorgante,\n"
        "      v.matched_fecha_asiento = m.fecha_asiento\n"
        "  WHERE v.batch_folio = p_batch_folio;\n"
        "\n"
        "  SELECT ROW_COUNT() AS affected_rows;\n"
        "END;\n"
    )

    # Procedimiento para MySQL 5.7 (anti-join con desempate por id y normalización via REPLACE)
    proc_v57 = (
        "DROP PROCEDURE IF EXISTS sp_update_vin_matches;\n"
        "CREATE PROCEDURE sp_update_vin_matches(IN p_batch_folio VARCHAR(64))\n"
        "BEGIN\n"
        "  DROP TEMPORARY TABLE IF EXISTS tmp_vin_matches;\n"
        "  CREATE TEMPORARY TABLE tmp_vin_matches\n"
        "  SELECT v.batch_folio AS batch_folio, v.vin AS vin,\n"
        "         rds.numero_garantia AS numero_garantia, rds.fecha_inscripcion AS fecha_inscripcion, rds.fecha_ultimo_asiento AS fecha_ultimo_asiento,\n"
        "         rds.nombre_acreedor AS nombre_acreedor, rds.otorgante_nombre AS nombre_otorgante, rds.fecha_asiento AS fecha_asiento\n"
        "  FROM vin_uploads v\n"
        "  JOIN rug_detail_vins dv\n"
        "    ON dv.vin IS NOT NULL\n"
        "   AND v.vin IS NOT NULL\n"
        "   AND LEFT(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(LOWER(v.vin), ' ', ''), '-', ''), '/', ''), '.', ''), ':', ''), CHAR(10), ''), CHAR(13), ''), CHAR(9), ''), CHAR(160), ''), 17)\n"
        "       = LEFT(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(LOWER(dv.vin), ' ', ''), '-', ''), '/', ''), '.', ''), ':', ''), CHAR(10), ''), CHAR(13), ''), CHAR(9), ''), CHAR(160), ''), 17)\n"
        "  JOIN rug_detail_structured rds\n"
        "    ON rds.result_id = dv.result_id\n"
        "  LEFT JOIN rug_detail_vins dv2\n"
        "    ON LEFT(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(LOWER(v.vin), ' ', ''), '-', ''), '/', ''), '.', ''), ':', ''), CHAR(10), ''), CHAR(13), ''), CHAR(9), ''), CHAR(160), ''), 17)\n"
        "       = LEFT(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(LOWER(dv2.vin), ' ', ''), '-', ''), '/', ''), '.', ''), ':', ''), CHAR(10), ''), CHAR(13), ''), CHAR(9), ''), CHAR(160), ''), 17)\n"
        "  LEFT JOIN rug_detail_structured rds2\n"
        "    ON rds2.result_id = dv2.result_id\n"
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
        "  WHERE v.batch_folio = p_batch_folio AND rds2.id IS NULL;\n"
        "\n"
        "  UPDATE vin_uploads v\n"
        "  JOIN tmp_vin_matches m\n"
        "    ON v.batch_folio = m.batch_folio AND v.vin = m.vin\n"
        "  SET v.matched_numero_garantia = m.numero_garantia,\n"
        "      v.matched_fecha_inscripcion = m.fecha_inscripcion,\n"
        "      v.matched_fecha_ultimo_asiento = m.fecha_ultimo_asiento,\n"
        "      v.matched_nombre_acreedor = m.nombre_acreedor,\n"
        "      v.matched_nombre_otorgante = m.nombre_otorgante,\n"
        "      v.matched_fecha_asiento = m.fecha_asiento\n"
        "  WHERE v.batch_folio = p_batch_folio;\n"
        "\n"
        "  SELECT ROW_COUNT() AS affected_rows;\n"
        "END;\n"
    )

    ddl = proc_v8 if is_v8 else proc_v57
    # Ayuda visual
    try:
        print(f"[INFO] Creando sp_update_vin_matches en servidor '{ver_text}' usando variante: {'MySQL8' if is_v8 else 'MySQL5.7/MariaDB'}")
    except Exception:
        pass
    # Ejecutar siempre en dos pasos para evitar problemas de múltiples sentencias
    try:
        with engine.begin() as conn:
            conn.exec_driver_sql("DROP PROCEDURE IF EXISTS sp_update_vin_matches")
        with engine.begin() as conn:
            parts = ddl.split("CREATE PROCEDURE", 1)
            if len(parts) == 2:
                conn.exec_driver_sql("CREATE PROCEDURE" + parts[1])
            else:
                raise RuntimeError("DDL inesperado para CREATE PROCEDURE")
    except Exception as e2:
        try:
            print(f"[WARN] No se pudo crear sp_update_vin_matches. Error: {e2}")
        except Exception:
            pass
    # Verificar existencia
    try:
        with engine.connect() as conn:
            row = conn.execute(text(
                "SELECT ROUTINE_NAME FROM information_schema.routines WHERE ROUTINE_SCHEMA=DATABASE() AND ROUTINE_NAME='sp_update_vin_matches'"
            )).fetchone()
            exists = row is not None
            if not exists:
                try:
                    print("[WARN] sp_update_vin_matches no aparece en information_schema.routines tras creación.")
                except Exception:
                    pass
            return exists
    except Exception:
        return False


def call_vin_merge_procedure(engine, batch_folio: str) -> int:
    """Invoca sp_update_vin_matches y retorna filas afectadas (ROW_COUNT)."""
    try:
        with engine.begin() as conn:
            res = conn.execute(text("CALL sp_update_vin_matches(:folio)"), {"folio": batch_folio})
            try:
                row = res.fetchone()
                if row and 'affected_rows' in res.keys():
                    return int(row[res.keys().index('affected_rows')])
                # fallback: primer valor
                if row and len(row) > 0:
                    return int(row[0])
            except Exception:
                pass
    except Exception:
        pass
    return 0


def insert_vin_items(session, result_id: int, items: list[dict]) -> list[DetailVin]:
    created: list[DetailVin] = []
    for it in items or []:
        dv = DetailVin(
            result_id=result_id,
            vin=(it.get("vin") or "").strip().upper(),
            line_index=it.get("line_index"),
            line_text=it.get("line_text"),
        )
        session.add(dv)
        created.append(dv)
    session.flush()
    return created


def insert_vin_desc_match_if_absent(session, match: dict) -> VINDescMatch | None:
    """Inserta una coincidencia de VIN por descripción si no existe por (batch_folio, vin, numero_garantia)."""
    bf = match.get("batch_folio")
    vin = match.get("vin")
    ng = match.get("numero_garantia")
    if not bf or not vin or not ng:
        # Requiere al menos estos campos
        return None
    existing = (
        session.query(VINDescMatch)
        .filter(
            and_(
                VINDescMatch.batch_folio == bf,
                VINDescMatch.vin == vin,
                VINDescMatch.numero_garantia == ng,
            )
        )
        .first()
    )
    if existing:
        return None

    def clamp(val, max_len):
        if val is None:
            return None
        try:
            s = str(val)
        except Exception:
            s = val
        return s[:max_len]

    row = VINDescMatch(
        batch_folio=clamp(bf, 64),
        vin=clamp(vin, 64),
        numero_garantia=clamp(ng, 64),
        fecha_inscripcion=clamp(match.get("fecha_inscripcion"), 128),
        fecha_ultimo_asiento=clamp(match.get("fecha_ultimo_asiento"), 128),
        nombre_acreedor=clamp(match.get("nombre_acreedor"), 512),
        nombre_otorgante=clamp(match.get("nombre_otorgante"), 512),
        fecha_asiento=clamp(match.get("fecha_asiento"), 128),
        detalle_faltante=bool(match.get("detalle_faltante") or False),
        structured_id=match.get("structured_id"),
    )
    session.add(row)
    session.flush()
    return row


def ensure_vin_uploads_status_column(engine):
    """Asegura la columna 'status' en vin_uploads para seguimiento de procesamiento.
    Valores previstos: NULL (pendiente), 'ok' (procesado con resultados), 'no_result', 'error'.
    """
    try:
        with engine.connect() as conn:
            res = conn.execute(text("SHOW COLUMNS FROM vin_uploads LIKE 'status'"))
            if res.fetchone() is None:
                conn.execute(text("ALTER TABLE vin_uploads ADD COLUMN status VARCHAR(32) NULL"))
    except Exception:
        # No bloquear si el motor no soporta SHOW COLUMNS
        pass


def update_vin_status(session, batch_folio: str, vin: str, status: str | None) -> int:
    """Actualiza vin_uploads.status para un VIN dentro de un batch."""
    def clamp(val: str | None, max_len: int) -> str | None:
        if val is None:
            return None
        try:
            s = str(val)
        except Exception:
            s = val
        return s[:max_len]

    rows = (
        session.query(VINUpload)
        .filter(VINUpload.batch_folio == batch_folio, VINUpload.vin == vin)
        .all()
    )
    for r in rows:
        r.status = clamp(status, 32)
    session.flush()
    return len(rows)