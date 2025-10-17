from __future__ import annotations

import json
from datetime import datetime

from sqlalchemy import (
    create_engine,
    Column,
    Integer,
    String,
    Text,
    DateTime,
    ForeignKey,
    func,
)
from sqlalchemy.orm import declarative_base, sessionmaker, relationship
from sqlalchemy import and_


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
    descripcion_bienes = Column(Text, nullable=True)
    obligacion_texto = Column(Text, nullable=True)
    obligacion_fecha_celebracion = Column(String(128), nullable=True)
    obligacion_fecha_terminacion = Column(String(128), nullable=True)
    terminos_obligacion = Column(Text, nullable=True)
    historico_json = Column(Text, nullable=True)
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
    created_at = Column(DateTime, server_default=func.now(), nullable=False)

    def __repr__(self) -> str:
        return f"<ResultSummary id={self.id} folio_electronico={self.folio_electronico}>"


def make_engine(db_url: str):
    return create_engine(db_url, pool_pre_ping=True, future=True)


def make_session(engine):
    return sessionmaker(bind=engine, expire_on_commit=False)()


def ensure_schema(engine):
    Base.metadata.create_all(engine)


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

    rs = ResultSummary(
        numero_garantia=numero_garantia,
        numero_operacion=numero_operacion,
        tipo_operacion=tipo_operacion,
        otorgante=otorgante,
        folio_electronico=folio_electronico,
        fecha_inscripcion=fecha_inscripcion,
        tipo_bienes_muebles=tipo_bienes_muebles,
        operacion_text=operacion_text,
        operacion_url=operacion_url,
        detalle_url=detalle_url,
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

    existing.otorgante = otorgante
    existing.folio_electronico = folio_electronico
    existing.fecha_inscripcion = fecha_inscripcion
    existing.tipo_bienes_muebles = tipo_bienes_muebles
    existing.operacion_text = operacion_text
    existing.operacion_url = operacion_url
    existing.detalle_url = detalle_url
    existing.raw_json = json.dumps(row_dict, ensure_ascii=False)
    session.flush()
    return existing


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