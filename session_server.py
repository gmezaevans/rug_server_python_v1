import json
import time
from datetime import datetime
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse, parse_qs

from rug_scraper.config import load_config
from rug_scraper.rug_bot import RUGBot
from rug_scraper.db import (
    make_engine,
    make_session,
    ensure_schema,
    ensure_extra_columns,
    backfill_search_desc_bienes,
    insert_result,
    insert_result_if_absent,
    insert_detail,
    upsert_summary_row,
    insert_summary_row_if_absent,
    upsert_detail_structured,
    insert_detail_structured_if_absent,
    insert_cobro_items,
    find_structured_by_desc,
    find_summary_by_folio,
    find_summary_by_otorgante,
    structured_exists_for_garantia,
    mark_summary_processed_by_garantia,
    mark_descripcion_bienes_procesada,
    ensure_vin_uploads_extra_columns,
    ensure_vin_uploads_status_column,
    insert_vin_uploads,
    VINDescMatch,
    find_result_by_detalle_url,
)


class RugSession:
    def __init__(self):
        self.cfg = load_config()
        self.lock = threading.Lock()
        # DB engine y esquema
        self.engine = make_engine(self.cfg.db_url)
        ensure_schema(self.engine)
        ensure_extra_columns(self.engine)
        # Backfill de `search_desc_bienes` en resultados existentes
        try:
            session = make_session(self.engine)
            cnt = backfill_search_desc_bienes(session, limit=None)
            if cnt:
                print(f"[SESSION] backfill search_desc_bienes actualizó {cnt} filas en rug_results")
        except Exception:
            pass
        try:
            self.bot = RUGBot(
                headless=self.cfg.headless,
                base_url=self.cfg.rug_base_url,
                login_url=self.cfg.rug_login_url,
                chrome_binary=self.cfg.chrome_binary,
                record=self.cfg.record,
                fast_mode=self.cfg.fast_mode,
                skip_menu=self.cfg.skip_menu,
            )
        except Exception as e:
            self.bot = None
            print(f"[SESSION] Error inicializando ChromeDriver: {e}")
        self.logged_in = False
        self._login()

    def _login(self):
        # Evitar bloqueo por espera de login manual en entorno headless
        with self.lock:
            if not self.bot:
                return
            self.logged_in = self.bot.login(self.cfg.rug_username, self.cfg.rug_password, allow_manual=False)
            if self.logged_in:
                print(f"[SESSION] Sesión RUG abierta (FAST_MODE={self.cfg.fast_mode}, headless={self.cfg.headless})")
            else:
                print("[SESSION] Sesión RUG offline: login falló")

    def ensure_session(self):
        # Si estamos en login, reintentar automáticamente
        try:
            if not self.bot:
                try:
                    self.bot = RUGBot(
                        headless=self.cfg.headless,
                        base_url=self.cfg.rug_base_url,
                        login_url=self.cfg.rug_login_url,
                        chrome_binary=self.cfg.chrome_binary,
                        record=self.cfg.record,
                        fast_mode=self.cfg.fast_mode,
                        skip_menu=self.cfg.skip_menu,
                    )
                    self._login()
                except Exception as e:
                    print(f"[SESSION] Error creando bot en ensure_session: {e}")
                    return
            cur = self.bot.driver.current_url.lower()
            # Actualiza estado y reintenta login si estamos en pantalla de login
            self.logged_in = ("login.do" not in cur)
            if not self.logged_in:
                self._login()
        except Exception:
            pass

    def is_online(self) -> bool:
        try:
            cur = self.bot.driver.current_url.lower()
            return self.logged_in and ("login.do" not in cur)
        except Exception:
            return False

    def search(self, mode: str, value: str) -> list[dict]:
        with self.lock:
            self.ensure_session()
            if mode == "folio":
                return self.bot.search_by_folio(value)
            elif mode == "otorgante":
                return self.bot.search_by_otorgante(value)
            elif mode in ("desc_bienes", "texto"):
                return self.bot.search_by_desc_bienes(value)
            else:
                raise ValueError("Modo de búsqueda no soportado")

    def search_and_store(self, mode: str, value: str, store: bool = True, refresh: bool = False, upsert: bool = True) -> dict:
        """Busca y persiste según estrategia de escritura.
        - Si store=True:
          - upsert=True: inserta resultados, upserts en rug_summary y rug_detail_structured.
          - upsert=False: inserta solo si no existe (ignora duplicados) en resultados, resumen y estructurado.
        """
        session = make_session(self.engine)
        # Refresh efectivo: el parámetro del request o el flag global de config
        effective_refresh = bool(refresh or self.cfg.force_refresh)

        # Scrapeo de resultados
        with self.lock:
            self.ensure_session()
            if mode == "folio":
                rows = self.bot.search_by_folio(value)
            elif mode == "otorgante":
                rows = self.bot.search_by_otorgante(value)
            elif mode in ("desc_bienes", "texto"):
                rows = self.bot.search_by_desc_bienes(value)
            else:
                raise ValueError("Modo de búsqueda no soportado")

            resp = {"ok": True, "count": len(rows), "results": rows, "refresh_forced": effective_refresh, "upsert": bool(upsert)}
            if not store:
                return resp

            # Persistencia
            db_results = []
            summaries = []
            failed_count = 0
            results_skipped = 0
            summaries_skipped = 0
            summary_by_detalle = {}
            # Inserción por fila con hospital (guardar y continuar)
            for row in rows:
                detalle_url = row.get("__detail_url") or row.get("__detail_url__")
                try:
                    if upsert:
                        sr = insert_result(session, row, detalle_url)
                        db_results.append(sr)
                        s = upsert_summary_row(session, row)
                        summaries.append(s)
                        if s.detalle_url:
                            summary_by_detalle[str(s.detalle_url)] = s
                    else:
                        sr = insert_result_if_absent(session, row, detalle_url)
                        if sr is None:
                            results_skipped += 1
                            # Si estamos en modo refresh, incluir el resultado existente para re-procesar detalles
                            if effective_refresh:
                                try:
                                    existing_sr = find_result_by_detalle_url(session, detalle_url)
                                    if existing_sr:
                                        db_results.append(existing_sr)
                                except Exception:
                                    pass
                        else:
                            db_results.append(sr)
                        s = insert_summary_row_if_absent(session, row)
                        if s is None:
                            summaries_skipped += 1
                        else:
                            summaries.append(s)
                            if s.detalle_url:
                                summary_by_detalle[str(s.detalle_url)] = s
                    session.commit()
                except Exception as e:
                    # Revertir y registrar el fallo en un TXT, pero continuar
                    session.rollback()
                    failed_count += 1
                    try:
                        with open("failed_inserts.txt", "a", encoding="utf-8") as f:
                            f.write(json.dumps({
                                "ts": datetime.now().isoformat(),
                                "mode": mode,
                                "value": value,
                                "stage": "persistencia_inicial",
                                "error": str(e),
                                "row": row,
                                "detalle_url": detalle_url,
                            }, ensure_ascii=False) + "\n")
                    except Exception:
                        pass
                    continue

            # Detalles y estructurado
            try:
                print("[INFO] Terminé de iterar las páginas. Comenzaré con los detalles.")
            except Exception:
                pass
            details_count = 0
            structured_details_count = 0
            cobros_total = 0
            structured_skipped = 0
            details_skipped_by_garantia = 0
            for sr in db_results:
                if not sr.detalle_url:
                    continue
                # Si ya tenemos detalle estructurado por número de garantía, no navegar al detalle
                summary = summary_by_detalle.get(str(sr.detalle_url))
                numero_garantia = getattr(summary, "numero_garantia", None) if summary else None
                if numero_garantia and structured_exists_for_garantia(session, numero_garantia):
                    try:
                        mark_summary_processed_by_garantia(session, numero_garantia)
                        session.commit()
                    except Exception:
                        session.rollback()
                    details_skipped_by_garantia += 1
                    continue
                # Etapa 1: detalle raw con reintentos y commit independiente
                raw_ok = False
                for attempt in range(3):
                    try:
                        detail_dict = self.bot.scrape_detail_page(sr.detalle_url)
                        insert_detail(session, sr.id, detail_dict)
                        session.commit()
                        details_count += 1
                        raw_ok = True
                        break
                    except Exception as e:
                        session.rollback()
                        if attempt >= 2:
                            try:
                                with open("failed_inserts.txt", "a", encoding="utf-8") as f:
                                    f.write(json.dumps({
                                        "ts": datetime.now().isoformat(),
                                        "mode": mode,
                                        "value": value,
                                        "stage": "detalles_raw",
                                        "error": str(e),
                                        "result_id": sr.id,
                                        "detalle_url": sr.detalle_url,
                                    }, ensure_ascii=False) + "\n")
                            except Exception:
                                pass
                        else:
                            try:
                                self.ensure_session()
                            except Exception:
                                pass
                            time.sleep(1.5)
                if not raw_ok:
                    continue

                # Etapa 2: detalle estructurado y cobros con reintentos; si falla, rollback sin perder el raw
                for attempt in range(3):
                    try:
                        struct_dict = self.bot.scrape_detail_structured(sr.detalle_url)
                        if upsert:
                            upsert_detail_structured(session, sr.id, struct_dict)
                            structured_details_count += 1
                        else:
                            ds = insert_detail_structured_if_absent(session, sr.id, struct_dict)
                            if ds is None:
                                structured_skipped += 1
                            else:
                                structured_details_count += 1
                        # Marcar resumen como procesado por número de garantía
                        try:
                            num_gar = struct_dict.get("numero_garantia")
                            if num_gar:
                                mark_summary_processed_by_garantia(session, num_gar)
                        except Exception:
                            pass
                        try:
                            cobros_items = RUGBot.parse_cobros_from_descripcion(struct_dict.get("descripcion_bienes"))
                            if cobros_items:
                                insert_cobro_items(session, sr.id, cobros_items)
                                cobros_total += len(cobros_items)
                            # Marcar descripcion_bienes como procesada (independiente de si hay cobros)
                            try:
                                num_gar = struct_dict.get("numero_garantia")
                                if num_gar:
                                    mark_descripcion_bienes_procesada(session, num_gar)
                            except Exception:
                                pass
                        except Exception:
                            pass
                        session.commit()
                        break
                    except Exception as e:
                        session.rollback()
                        if attempt >= 2:
                            # Hospital de fallos: registrar y continuar, conservando el detalle raw previamente committeado
                            try:
                                with open("failed_inserts.txt", "a", encoding="utf-8") as f:
                                    f.write(json.dumps({
                                        "ts": datetime.now().isoformat(),
                                        "mode": mode,
                                        "value": value,
                                        "stage": "detalles_estructurados",
                                        "error": str(e),
                                        "result_id": sr.id,
                                        "detalle_url": sr.detalle_url,
                                    }, ensure_ascii=False) + "\n")
                            except Exception:
                                pass
                        else:
                            try:
                                self.ensure_session()
                            except Exception:
                                pass
                            time.sleep(1.5)

            resp.update({
                "stored": True,
                "summary_upserts": len(summaries),
                "details_inserted": details_count,
                "structured_upserts": structured_details_count,
                "cobros_inserted": cobros_total,
                "results_skipped_existing": results_skipped,
                "summary_skipped_existing": summaries_skipped,
                "structured_skipped_existing": structured_skipped,
                "failed_inserts": failed_count,
                "details_skipped_by_garantia": details_skipped_by_garantia,
            })
            return resp

    def search_local(self, mode: str, value: str, limit: int | None = 100) -> dict:
        """Busca exclusivamente en tablas locales sin scrapear el sitio.
        Retorna un JSON con resultados simplificados.
        """
        session = make_session(self.engine)
        results = []
        source = "rug_summary"
        try:
            if mode == "folio":
                rows = find_summary_by_folio(session, value, limit=limit)
                for r in rows:
                    results.append({
                        "numero_garantia": r.numero_garantia,
                        "numero_operacion": r.numero_operacion,
                        "tipo_operacion": r.tipo_operacion,
                        "otorgante": r.otorgante,
                        "folio_electronico": r.folio_electronico,
                        "fecha_inscripcion": r.fecha_inscripcion,
                        "tipo_bienes_muebles": r.tipo_bienes_muebles,
                        "operacion_text": r.operacion_text,
                        "operacion_url": r.operacion_url,
                        "detalle_url": r.detalle_url,
                    })
            elif mode == "otorgante":
                rows = find_summary_by_otorgante(session, value, limit=limit)
                for r in rows:
                    results.append({
                        "numero_garantia": r.numero_garantia,
                        "numero_operacion": r.numero_operacion,
                        "tipo_operacion": r.tipo_operacion,
                        "otorgante": r.otorgante,
                        "folio_electronico": r.folio_electronico,
                        "fecha_inscripcion": r.fecha_inscripcion,
                        "tipo_bienes_muebles": r.tipo_bienes_muebles,
                        "operacion_text": r.operacion_text,
                        "operacion_url": r.operacion_url,
                        "detalle_url": r.detalle_url,
                    })
            elif mode in ("desc_bienes", "texto"):
                source = "rug_detail_structured"
                rows = find_structured_by_desc(session, value, limit=limit)
                for ds in rows:
                    # Truncar descripción para respuesta ligera
                    desc = (ds.descripcion_bienes or "")
                    if desc and len(desc) > 300:
                        desc = desc[:300] + "…"
                    results.append({
                        "result_id": ds.result_id,
                        "numero_garantia": ds.numero_garantia,
                        "fecha_inscripcion": ds.fecha_inscripcion,
                        "otorgante_nombre": ds.otorgante_nombre,
                        "vigencia": ds.vigencia,
                        "descripcion_bienes": desc,
                    })
            else:
                raise ValueError("Modo de búsqueda no soportado para búsqueda local")
        except Exception as e:
            return {"ok": False, "error": str(e)}

        return {"ok": True, "source": source, "mode": mode, "count": len(results), "results": results}

    def register_vin(self, vin: str, batch_folio: str | None = None, meta: dict | None = None) -> dict:
        """Inserta un VIN en vin_uploads sin registrar detalle ni scrapear.
        Si no se provee batch_folio, se genera uno con prefijo 'VINBATCH-API-'.
        Puedes enviar meta opcional con claves: dealer_brand, manufacturer, model, model_year,
        origination_state_dealer, customer_state.
        """
        try:
            vin_str = (vin or "").strip().upper()
            if not vin_str:
                return {"ok": False, "error": "VIN requerido"}
            bf = batch_folio or f"VINBATCH-API-{datetime.now().strftime('%Y%m%d%H%M%S')}"
            with self.lock:
                ensure_vin_uploads_extra_columns(self.engine)
                try:
                    ensure_vin_uploads_status_column(self.engine)
                except Exception:
                    pass
                session = make_session(self.engine)
                try:
                    row = {"vin": vin_str}
                    if meta:
                        for k in [
                            "dealer_brand",
                            "manufacturer",
                            "model",
                            "model_year",
                            "origination_state_dealer",
                            "customer_state",
                        ]:
                            if k in meta:
                                row[k] = meta.get(k)
                    inserted = insert_vin_uploads(session, bf, [row])
                    session.commit()
                    return {"ok": True, "inserted": inserted, "batch_folio": bf}
                except Exception as e:
                    session.rollback()
                    return {"ok": False, "error": str(e)}
                finally:
                    session.close()
        except Exception as e:
            return {"ok": False, "error": str(e)}

    def complete_vin_desc_missing_details(self, batch_folio: str | None = None, vin_filter: str | None = None, limit: int | None = None) -> dict:
        """Busca detalle remoto y completa registros en vin_desc_matches donde detalle_faltante=1.
        Opcionalmente filtra por batch_folio y/o vin, y limita el número de registros."""
        try:
            session = make_session(self.engine)
            q = session.query(VINDescMatch).filter(VINDescMatch.detalle_faltante.is_(True))
            if batch_folio:
                q = q.filter(VINDescMatch.batch_folio == batch_folio)
            if vin_filter:
                q = q.filter(VINDescMatch.vin == vin_filter)
            if limit:
                try:
                    q = q.limit(int(limit))
                except Exception:
                    pass
            matches = q.all()
            selected = len(matches)
            processed = 0
            updated = 0
            skipped = 0
            errors = []

            for m in matches:
                try:
                    # Buscar filas remotas por descripción de bienes usando VIN
                    with self.lock:
                        self.ensure_session()
                        rows = self.bot.search_by_desc_bienes(m.vin)
                    if not rows:
                        skipped += 1
                        continue

                    # Seleccionar la fila que coincide por número de garantía
                    target = None
                    for row in rows:
                        num = (
                            row.get("Número de Garantía")
                            or row.get("Numero de Garantia")
                            or row.get("numero_garantia")
                            or row.get("col_0")
                        )
                        if num and str(num).strip() == str(m.numero_garantia).strip():
                            target = row
                            break
                    if not target:
                        skipped += 1
                        continue

                    detalle_url = target.get("__detail_url") or target.get("__detail_url__")
                    # Insertar/recuperar SearchResult para obtener result_id
                    try:
                        sr = insert_result_if_absent(session, target, detalle_url)
                        if sr is None:
                            sr = find_result_by_detalle_url(session, detalle_url)
                        if sr is None:
                            sr = insert_result(session, target, detalle_url)
                        session.commit()
                    except Exception as e:
                        session.rollback()
                        errors.append(f"result_insert m_id={getattr(m,'id',None)}: {e}")
                        skipped += 1
                        continue

                    # Detalle raw
                    try:
                        with self.lock:
                            detail_dict = self.bot.scrape_detail_page(detalle_url)
                        insert_detail(session, sr.id, detail_dict)
                        session.commit()
                    except Exception as e:
                        session.rollback()
                        errors.append(f"raw_detail m_id={getattr(m,'id',None)}: {e}")

                    # Detalle estructurado, cobros y resumen
                    try:
                        with self.lock:
                            struct_dict = self.bot.scrape_detail_structured(detalle_url)
                        ds = upsert_detail_structured(session, sr.id, struct_dict)
                        try:
                            upsert_summary_row(session, target)
                        except Exception:
                            pass
                        try:
                            num_gar = struct_dict.get("numero_garantia") or m.numero_garantia
                            if num_gar:
                                mark_summary_processed_by_garantia(session, num_gar)
                                mark_descripcion_bienes_procesada(session, num_gar)
                        except Exception:
                            pass
                        try:
                            cobros_items = RUGBot.parse_cobros_from_descripcion(struct_dict.get("descripcion_bienes"))
                            if cobros_items:
                                insert_cobro_items(session, sr.id, cobros_items)
                        except Exception:
                            pass

                        # Actualizar vin_desc_matches
                        try:
                            if ds:
                                m.structured_id = getattr(ds, "id", None) or m.structured_id
                            m.detalle_faltante = False
                            session.commit()
                            updated += 1
                        except Exception as e:
                            session.rollback()
                            errors.append(f"update_match m_id={getattr(m,'id',None)}: {e}")
                        processed += 1
                    except Exception as e:
                        session.rollback()
                        errors.append(f"struct_detail m_id={getattr(m,'id',None)}: {e}")
                        skipped += 1
                        continue
                except Exception as e:
                    session.rollback()
                    errors.append(f"general m_id={getattr(m,'id',None)}: {e}")
                    skipped += 1
                    continue

            return {
                "ok": True,
                "selected": selected,
                "processed": processed,
                "updated": updated,
                "skipped": skipped,
                "errors_count": len(errors),
                "errors": errors[:10],
            }
        except Exception as e:
            return {"ok": False, "error": str(e)}


session = RugSession()


class Handler(BaseHTTPRequestHandler):
    def _send_json(self, obj: dict, status: int = 200):
        data = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        parsed = urlparse(self.path)
        if parsed.path == "/status":
            info = {
                "logged_in": session.logged_in,
                "online": session.is_online(),
                "url": (session.bot.driver.current_url if session.bot else None),
                "fast_mode": session.cfg.fast_mode,
                "headless": session.cfg.headless,
            }
            return self._send_json({"ok": True, "status": info})
        return self._send_json({"ok": False, "error": "Not found"}, status=404)

    def do_POST(self):
        parsed = urlparse(self.path)
        length = int(self.headers.get("Content-Length", "0") or "0")
        raw = self.rfile.read(length) if length > 0 else b""
        try:
            body = json.loads(raw.decode("utf-8") or "{}")
        except Exception:
            body = {}

        if parsed.path == "/search":
            mode = (body.get("mode") or "").lower()
            value = body.get("value") or ""
            store = body.get("store", True)
            refresh = body.get("refresh", False)
            upsert = body.get("upsert", True)
            if not mode or not value:
                return self._send_json({"ok": False, "error": "Body JSON debe incluir 'mode' y 'value'"}, status=400)
            # Antes de proceder, verifica estado de sesión y trata de recuperarla
            session.ensure_session()
            if not session.is_online():
                return self._send_json({"ok": False, "online": False, "error": "Sesión offline: inicie sesión o verifique credenciales."}, status=503)
            try:
                resp = session.search_and_store(mode, value, store=store, refresh=refresh, upsert=upsert)
                return self._send_json(resp)
            except Exception as e:
                return self._send_json({"ok": False, "error": str(e)}, status=500)

        if parsed.path == "/search_local":
            mode = (body.get("mode") or "").lower()
            value = body.get("value") or ""
            limit = body.get("limit") or 100
            if not mode or not value:
                return self._send_json({"ok": False, "error": "Body JSON debe incluir 'mode' y 'value'"}, status=400)
            try:
                resp = session.search_local(mode, value, limit=limit)
                return self._send_json(resp)
            except Exception as e:
                return self._send_json({"ok": False, "error": str(e)}, status=500)

        if parsed.path in ("/vin_upload", "/vin/register"):
            vin = body.get("vin")
            batch_folio = body.get("batch_folio")
            meta = body.get("meta") or {}
            if not vin:
                return self._send_json({"ok": False, "error": "Body JSON debe incluir 'vin'"}, status=400)
            resp = session.register_vin(vin, batch_folio, meta)
            return self._send_json(resp, status=200 if resp.get("ok") else 400)

        if parsed.path in ("/vin_desc/complete_missing", "/vin_desc/complete"):
            batch_folio = body.get("batch_folio")
            vin = body.get("vin")
            limit = body.get("limit")
            # Verificar sesión
            session.ensure_session()
            if not session.is_online():
                return self._send_json({"ok": False, "online": False, "error": "Sesión offline: inicie sesión o verifique credenciales."}, status=503)
            try:
                resp = session.complete_vin_desc_missing_details(batch_folio=batch_folio, vin_filter=vin, limit=limit)
                return self._send_json(resp, status=200 if resp.get("ok") else 500)
            except Exception as e:
                return self._send_json({"ok": False, "error": str(e)}, status=500)

        return self._send_json({"ok": False, "error": "Not found"}, status=404)


def main(host: str = "0.0.0.0", port: int = 8000):
    server = ThreadingHTTPServer((host, port), Handler)
    print(f"RUG session server listening at http://{host}:{port}/ (FAST_MODE={session.cfg.fast_mode})")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        try:
            session.bot.close()
        except Exception:
            pass


if __name__ == "__main__":
    main()