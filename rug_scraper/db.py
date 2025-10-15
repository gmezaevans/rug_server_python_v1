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

    sr = SearchResult(
        folio=folio,
        otorgante=otorgante,
        acreedor=acreedor,
        tipo_garantia=tipo_garantia,
        estado=estado,
        fecha_registro=fecha_registro,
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