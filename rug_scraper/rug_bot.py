from __future__ import annotations

import time
import json
import urllib.parse
from typing import Optional, List, Dict

from bs4 import BeautifulSoup
import os
from datetime import datetime
from selenium import webdriver
from selenium.webdriver.chrome.service import Service
from webdriver_manager.chrome import ChromeDriverManager
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait, Select
from selenium.webdriver.support import expected_conditions as EC
from selenium.common.exceptions import TimeoutException, NoSuchElementException, UnexpectedAlertPresentException
from selenium.webdriver.common.alert import Alert
from selenium.webdriver.common.keys import Keys


LOGIN_URL_DEFAULT = "https://rug.economia.gob.mx/Rug/home/login.do?"
BASE_URL_DEFAULT = "https://rug.economia.gob.mx"


class RUGBot:
    def __init__(self, headless: bool = True, base_url: str = BASE_URL_DEFAULT, login_url: str = LOGIN_URL_DEFAULT, chrome_binary: str | None = None, record: bool = False, fast_mode: bool = False, skip_menu: bool = False):
        self.base_url = base_url.rstrip("/")
        self.login_url = login_url
        self.fast_mode = fast_mode
        self.skip_menu = skip_menu
        opts = webdriver.ChromeOptions()
        if headless:
            # Headless moderno en Chrome
            opts.add_argument("--headless=new")
            # Mitigar 'unable to connect to renderer' en algunos entornos
            try:
                opts.add_argument("--disable-features=VizDisplayCompositor")
            except Exception:
                pass
        opts.add_argument("--window-size=1400,900")
        opts.add_argument("--disable-gpu")
        opts.add_argument("--no-sandbox")
        opts.add_argument("--disable-dev-shm-usage")
        # No usar software rasterizer para evitar problemas en algunos builds de Windows
        # Modo rápido: bloquear imágenes y cargar solo DOM principal
        if self.fast_mode:
            try:
                opts.add_experimental_option("prefs", {
                    "profile.managed_default_content_settings.images": 2
                })
            except Exception:
                pass
            try:
                opts.page_load_strategy = "eager"
            except Exception:
                pass
        # Habilitar logs de performance/DevTools si vamos a grabar
        if record:
            try:
                opts.set_capability('goog:loggingPrefs', {'performance': 'ALL'})
            except Exception:
                pass
        if chrome_binary:
            opts.binary_location = chrome_binary
        # Inicializar ChromeDriver con tolerancia: primero con webdriver-manager, luego Selenium Manager
        driver = None
        last_err = None
        try:
            driver = webdriver.Chrome(service=Service(ChromeDriverManager().install()), options=opts)
        except Exception as e:
            last_err = e
            try:
                driver = webdriver.Chrome(options=opts)
            except Exception as e2:
                last_err = e2

        # Fallback adicional: si falla en headless, intentar modo visible con perfil dedicado
        if driver is None and headless:
            try:
                opts2 = webdriver.ChromeOptions()
                opts2.add_argument("--window-size=1400,900")
                # Usar un perfil dedicado mejora la estabilidad de renderer en Windows
                try:
                    profile_dir = os.path.abspath("chrome_profile")
                    os.makedirs(profile_dir, exist_ok=True)
                    opts2.add_argument(f"--user-data-dir={profile_dir}")
                except Exception:
                    pass
                # Mantener flags mínimos y navegador visible
                opts2.add_argument("--no-sandbox")
                if chrome_binary:
                    opts2.binary_location = chrome_binary
                try:
                    driver = webdriver.Chrome(service=Service(ChromeDriverManager().install()), options=opts2)
                except Exception as e3:
                    last_err = e3
                    try:
                        driver = webdriver.Chrome(options=opts2)
                    except Exception as e4:
                        last_err = e4
            except Exception as e_fallback:
                last_err = e_fallback

        if driver is None:
            raise RuntimeError(f"No se pudo inicializar ChromeDriver: {last_err}")
        self.driver = driver
        # Timeouts por defecto y espera, ajustados a fast_mode
        self.default_timeout = 0 if self.fast_mode else 15
        self.short_timeout = 1 if self.fast_mode else 3
        self.wait = WebDriverWait(self.driver, self.default_timeout)
        try:
            self.driver.set_page_load_timeout(1 if self.fast_mode else 60)
        except Exception:
            pass
        self.record = record
        self.timeline: list[dict] = []
        self.session_ts = datetime.now().strftime("%Y%m%d-%H%M%S")
        # Activar Network en CDP si estamos en modo grabador
        if self.record:
            try:
                self.driver.execute_cdp_cmd('Network.enable', {})
            except Exception:
                pass

    def capture_debug(self, label: str = "snapshot") -> dict:
        """Guarda HTML, screenshot y cookies en carpeta ./snapshots para inspección."""
        try:
            os.makedirs("snapshots", exist_ok=True)
            ts = datetime.now().strftime("%Y%m%d-%H%M%S")
            base = os.path.join("snapshots", f"{ts}_{label}")
            html_path = base + ".html"
            png_path = base + ".png"
            cookies_path = base + ".cookies.json"
            meta_path = base + ".meta.json"

            # HTML
            html = self.driver.page_source
            with open(html_path, "w", encoding="utf-8") as f:
                f.write(html)

            # Screenshot (puede fallar en headless si no hay pintura)
            try:
                self.driver.save_screenshot(png_path)
            except Exception:
                png_path = None

            # Cookies
            cookies = []
            try:
                cookies = self.driver.get_cookies()
            except Exception:
                cookies = []
            import json as _json
            with open(cookies_path, "w", encoding="utf-8") as f:
                f.write(_json.dumps(cookies, ensure_ascii=False, indent=2))

            # Meta
            meta = {"url": self.driver.current_url, "label": label, "timestamp": ts}
            with open(meta_path, "w", encoding="utf-8") as f:
                f.write(_json.dumps(meta, ensure_ascii=False, indent=2))

            return {"html": html_path, "png": png_path, "cookies": cookies_path, "meta": meta_path}
        except Exception:
            return {}

    def _log_action(self, action: str, details: dict | None = None):
        try:
            self.timeline.append({
                'ts': datetime.now().isoformat(),
                'url': self.driver.current_url,
                'action': action,
                'details': details or {}
            })
        except Exception:
            pass

    def _inject_dom_recorder(self):
        script = r"""
        try {
          window._rugRecorder = window._rugRecorder || [];
          function safeValue(el){
            try {
              if (!el) return null;
              const t = (el.type||'').toLowerCase();
              if (t === 'password') return '<redacted>';
              return el.value ?? null;
            } catch(e){ return null; }
          }
          function push(evt, el){
            try {
              window._rugRecorder.push({
                time: Date.now(),
                url: location.href,
                type: evt,
                tag: el && el.tagName || null,
                id: el && el.id || null,
                name: el && el.name || null,
                value: safeValue(el),
                text: el && (el.innerText||'').slice(0,200) || null,
                href: el && el.href || null,
                className: el && el.className || null
              });
            } catch(e){}
          }
          if (!window._rugRecorderInstalled) {
            document.addEventListener('click', function(e){ push('click', e.target); }, true);
            document.addEventListener('change', function(e){ push('change', e.target); }, true);
            document.addEventListener('input', function(e){ push('input', e.target); }, true);
            document.addEventListener('submit', function(e){ push('submit', e.target); }, true);
            window._rugRecorderInstalled = true;
          }
        } catch(e){}
        """
        try:
            self.driver.execute_script(script)
        except Exception:
            pass

    def capture_dom_events(self, label: str = 'dom'):
        try:
            logs = self.driver.execute_script("return window._rugRecorder || [];")
        except Exception:
            logs = []
        try:
            os.makedirs("snapshots", exist_ok=True)
            base = os.path.join("snapshots", f"{self.session_ts}_{label}.json")
            with open(base, 'w', encoding='utf-8') as f:
                f.write(json.dumps({'events': logs}, ensure_ascii=False, indent=2))
        except Exception:
            pass

    def capture_network(self, label: str = 'net'):
        # Extrae eventos de DevTools performance logs y, si es posible, cuerpos de respuesta
        events = []
        try:
            perf = self.driver.get_log('performance')
        except Exception:
            perf = []
        for entry in perf:
            try:
                msg = json.loads(entry.get('message', '{}')).get('message', {})
                method = msg.get('method')
                params = msg.get('params', {})
                if method and method.startswith('Network.'):
                    events.append({'method': method, 'params': params})
            except Exception:
                pass
        # Intentar anexar cuerpos para respuestas
        enriched = []
        for ev in events:
            rec = ev.copy()
            if ev['method'] == 'Network.responseReceived':
                rid = ev['params'].get('requestId')
                if rid:
                    try:
                        body = self.driver.execute_cdp_cmd('Network.getResponseBody', {'requestId': rid})
                        rec['body'] = body
                    except Exception:
                        rec['body'] = None
            enriched.append(rec)
        try:
            os.makedirs('snapshots', exist_ok=True)
            base = os.path.join('snapshots', f"{self.session_ts}_network_{label}.json")
            with open(base, 'w', encoding='utf-8') as f:
                f.write(json.dumps({'events': enriched}, ensure_ascii=False, indent=2))
        except Exception:
            pass

    def save_recording(self, label: str = 'final'):
        try:
            # Timeline
            os.makedirs('snapshots', exist_ok=True)
            tl_path = os.path.join('snapshots', f"{self.session_ts}_timeline_{label}.json")
            with open(tl_path, 'w', encoding='utf-8') as f:
                f.write(json.dumps({'timeline': self.timeline}, ensure_ascii=False, indent=2))
        except Exception:
            pass
        # DOM events
        self.capture_dom_events(label='dom_'+label)
        # Network
        self.capture_network(label='net_'+label)

    def _handle_alert_if_present(self, auto_accept: bool = True) -> tuple[bool, str | None]:
        """Detecta y maneja una alerta de navegador si está presente."""
        try:
            alert: Alert = self.driver.switch_to.alert
            text = None
            try:
                text = alert.text
            except Exception:
                text = None
            if auto_accept:
                try:
                    alert.accept()
                except Exception:
                    pass
            else:
                try:
                    alert.dismiss()
                except Exception:
                    pass
            # Capturar estado post-alerta
            self.capture_debug("after_alert")
            print(f"Se mostró alerta: {text}")
            return True, text
        except Exception:
            return False, None

    def close(self):
        try:
            # Guardar grabaciones antes de cerrar
            if self.record:
                self.save_recording('final')
        except Exception:
            pass
        finally:
            try:
                self.driver.quit()
            except Exception:
                pass

    def go(self, url: str):
        # Evitar navegar a 'data:' o cadenas vacías; si sucede, no hará nada útil.
        if not url or not url.lower().startswith(("http://", "https://")):
            url = self.login_url if self.login_url.lower().startswith(("http://", "https://")) else (self.base_url + "/Rug/home/login.do?")
        self.driver.get(url)
        self._log_action('navigate', {'to': url})
        # Inyectar grabador de eventos DOM
        if self.record:
            self._inject_dom_recorder()

    def _try_find(self, by: By, value: str, timeout: int | None = None):
        try:
            t = timeout if timeout is not None else (1 if self.fast_mode else 10)
            return WebDriverWait(self.driver, t).until(EC.presence_of_element_located((by, value)))
        except TimeoutException:
            return None

    def _try_click_texts(self, texts: List[str]) -> bool:
        for t in texts:
            # links y botones por texto parcial o exacto
            for locator in [
                (By.PARTIAL_LINK_TEXT, t),
                (By.LINK_TEXT, t),
                (By.XPATH, f"//button[contains(normalize-space(.), '{t}')]"),
                (By.XPATH, f"//input[@type='submit' and contains(@value, '{t}')]"),
            ]:
                el = self._try_find(locator[0], locator[1], timeout=self.short_timeout)
                if el:
                    try:
                        el.click()
                        self._log_action('click', {'strategy': 'text', 'value': t})
                        return True
                    except Exception:
                        pass
        return False

    def wait_until_logged_in(self, timeout: int = 30) -> bool:
        start = time.time()
        while time.time() - start < timeout:
            url = self.driver.current_url
            if "login.do" not in url.lower():
                return True
            time.sleep(1)
        return False

    def login(self, username: Optional[str], password: Optional[str], allow_manual: bool = True) -> bool:
        self.go(self.login_url)

        # Intento de login automático (heurístico)
        user_candidates = [
            "input#usuario",
            "input[name='usuario']",
            "input[name='j_username']",
            "input[type='text']",
        ]
        pass_candidates = [
            "input#password",
            "input[name='password']",
            "input[name='j_password']",
            "input[type='password']",
        ]
        submit_candidates = [
            "button[type='submit']",
            "input[type='submit']",
        ]

        if username and password:
            user_el = None
            pass_el = None
            for css in user_candidates:
                user_el = self._try_find(By.CSS_SELECTOR, css, timeout=1 if self.fast_mode else 5)
                if user_el:
                    break
            for css in pass_candidates:
                pass_el = self._try_find(By.CSS_SELECTOR, css, timeout=1 if self.fast_mode else 5)
                if pass_el:
                    break

            if user_el and pass_el:
                try:
                    user_el.clear(); user_el.send_keys(username)
                    self._log_action('fill_username', {'selector': getattr(user_el, 'id', None) or 'input', 'value': '<redacted>'})
                    pass_el.clear(); pass_el.send_keys(password)
                    self._log_action('fill_password', {'selector': getattr(pass_el, 'id', None) or 'input', 'value': '<redacted>'})
                    # Fast-path: enviar Enter en el campo de password
                    try:
                        pass_el.send_keys(Keys.ENTER)
                        clicked = True
                        self._log_action('submit_login', {'strategy': 'enter_on_password'})
                    except Exception:
                        clicked = False
                    for css in submit_candidates:
                        if clicked:
                            break
                        btn = self._try_find(By.CSS_SELECTOR, css, timeout=self.short_timeout)
                        if btn:
                            try:
                                btn.click(); clicked = True; self._log_action('click_submit', {'selector': css}); break
                            except Exception:
                                pass
                    if not clicked:
                        # botón por texto
                        self._try_click_texts(["Entrar", "Iniciar", "Acceder", "Ingresar"])
                except Exception:
                    pass

        # Esperar a que cambie la URL (login exitoso) o permitir login manual
        if self.wait_until_logged_in(timeout=3 if self.fast_mode else 10):
            if self.record:
                self.capture_network('after_login')
            self._log_action('login_status', {'status': 'auto_ok'})
            return True

        if allow_manual:
            print("No se pudo completar login automático. Realiza el login manual en la ventana abierta. El script continuará en cuanto detecte que ya no estás en la página de login.")
            ok = self.wait_until_logged_in(timeout=60)
            if self.record:
                self.capture_network('after_manual_login')
            self._log_action('login_status', {'status': 'manual_ok' if ok else 'manual_fail'})
            return ok

        return False

    def navigate_to_search(self) -> bool:
        # Intentar acceso directo cuando skip_menu está activo
        try:
            if getattr(self, 'skip_menu', False):
                direct = self.base_url + "/Rug/home/busqueda.do"
                self.go(direct)
                self._log_action('navigate_to_search', {'strategy': 'skip_menu_direct', 'url': direct})
                return True
        except Exception:
            pass
        # Intentar acceder a la sección de consulta desde el menú
        if self._try_click_texts(["Consulta pública", "Consulta", "Búsqueda", "Buscar"]):
            self._log_action('navigate_to_search', {'strategy': 'menu'})
            # Verificar si ya estamos en la página de búsqueda; si no, ir directo
            try:
                cur = self.driver.current_url
                if 'busqueda.do' in cur:
                    return True
            except Exception:
                pass
            try:
                direct = self.base_url + "/Rug/home/busqueda.do"
                self.go(direct)
                self._log_action('navigate_to_search', {'strategy': 'direct_home_busqueda', 'url': direct})
                return True
            except Exception:
                pass
        # Sin fallback a consultaPublica; la página correcta es /home/busqueda.do
        try:
            direct = self.base_url + "/Rug/home/busqueda.do"
            self.go(direct)
            self._log_action('navigate_to_search', {'strategy': 'force_home_busqueda', 'url': direct})
            return True
        except Exception:
            return False

    def _fill_input_by_label(self, label_keywords: List[str], value: str) -> bool:
        # Buscar el input asociado a un label cuyo texto contenga ciertas palabras (ej. 'Folio')
        for kw in label_keywords:
            xpath = f"//label[contains(translate(normalize-space(.), 'FOLIOÁÉÍÓÚÜ', 'folioaéíóúü'), '{kw.lower()}')]/following::input[1]"
            el = self._try_find(By.XPATH, xpath, timeout=1)
            if el:
                try:
                    el.clear(); el.send_keys(value)
                    self._log_action('fill_input', {'label': kw, 'value': value})
                    return True
                except Exception:
                    pass
        # Si no hay label, intentar inputs generales
        el = self._try_find(By.CSS_SELECTOR, "input[type='text']", timeout=1)
        if el:
            try:
                el.clear(); el.send_keys(value)
                self._log_action('fill_input_generic', {'value': value})
                return True
            except Exception:
                pass
        return False

    def _click_search(self) -> bool:
        # Probar primero la función JS directa si está disponible (siempre)
        try:
            self.driver.execute_script("if (typeof busquedaJSP === 'function') { busquedaJSP(); }")
            handled, _ = self._handle_alert_if_present(auto_accept=True)
            if self.record:
                self.capture_network('after_search_click')
            self._log_action('click_search', {'strategy': 'js_first', 'func': 'busquedaJSP', 'alert': handled})
            return True
        except Exception:
            pass

        # Intento por textos comunes
        if self._try_click_texts(["Buscar", "Consultar", "Filtrar", "Continuar"]):
            handled, _ = self._handle_alert_if_present(auto_accept=True)
            if self.record:
                self.capture_network('after_search_click')
            self._log_action('click_search', {'strategy': 'texts', 'alert': handled})
            return True

        # Botones sin texto
        for xpath in [
            "//input[@type='submit']",
            "//button[@type='submit']",
            "//input[@type='button' and contains(@value,'Buscar')]",
            "//input[@type='button' and contains(@onclick,'busquedaJSP')]",
            "//input[@type='image' and (contains(@alt,'Buscar') or contains(@title,'Buscar'))]",
            "//a[contains(@onclick,'buscar') or contains(@href,'buscar')]",
        ]:
            el = self._try_find(By.XPATH, xpath, timeout=0.4)
            if el:
                try:
                    el.click()
                    handled, _ = self._handle_alert_if_present(auto_accept=True)
                    if self.record:
                        self.capture_network('after_search_click')
                    self._log_action('click_search', {'strategy': 'xpath', 'expr': xpath, 'alert': handled})
                    return True
                except Exception:
                    pass

        # Fallback: enviar Enter al primer input de texto
        text_input = self._try_find(By.CSS_SELECTOR, "input[type='text']", timeout=0.5)
        if text_input:
            try:
                text_input.send_keys(Keys.ENTER)
                handled, _ = self._handle_alert_if_present(auto_accept=True)
                if self.record:
                    self.capture_network('after_search_enter')
                self._log_action('click_search', {'strategy': 'enter_in_text', 'alert': handled})
                return True
            except Exception:
                pass
        return False

    def _select_persona_moral(self) -> bool:
        """Heurística para marcar 'Persona moral' si el formulario lo requiere."""
        # Intentar radio por valor/id/name que contenga 'moral' o 'M'
        for xpath in [
            "//input[@type='radio' and (contains(translate(@id,'MORAL','moral'),'moral') or contains(translate(@name,'MORAL','moral'),'moral'))]",
            "//input[@type='radio' and (@value='M' or contains(@value,'M'))]",
            "//label[contains(translate(normalize-space(.),'MORALÁÉÍÓÚÜ','moralaéíóúü'),'moral')]/preceding::input[@type='radio'][1]",
        ]:
            el = self._try_find(By.XPATH, xpath, timeout=1)
            if el:
                try:
                    el.click();
                    self._log_action('select_persona', {'type': 'radio_moral'})
                    return True
                except Exception:
                    pass
        # Intentar select con opción 'Persona Moral'
        sel = self._try_find(By.XPATH, "//select[@id='tipoPersona' or contains(@name,'tipoPersona')]")
        if sel:
            try:
                s = Select(sel)
                s.select_by_visible_text("Persona Moral")
                self._log_action('select_persona', {'type': 'select_moral'})
                return True
            except Exception:
                # fallback: elegir opción que contenga 'Moral'
                try:
                    options = sel.find_elements(By.TAG_NAME, "option")
                    for o in options:
                        if "moral" in (o.text or "").strip().lower():
                            o.click();
                            self._log_action('select_persona', {'type': 'select_moral_fallback'})
                            return True
                except Exception:
                    pass
        return False

    def search_by_folio(self, folio: str) -> List[Dict]:
        if not self.navigate_to_search():
            raise RuntimeError("No se pudo abrir la sección de consulta.")

        # Seleccionar 'Persona moral' si el formulario lo requiere
        #self._select_persona_moral()

        # Asegurar que el modo de búsqueda sea por Folio
        self._ensure_folio_mode()

        # Esperar visibilidad del input folioMercantil
        self._wait_for_folio_input(timeout=1)

        # Campo específico por id/name/xpath: folioMercantil
        el, how = self._find_folio_input()
        if el:
            try:
                el.clear(); el.send_keys(folio)
                self._log_action('fill_folio', {'selector': 'folioMercantil', 'how': how, 'value': folio})
                # Disparar la búsqueda como lo haría el usuario (Enter en el campo)
                try:
                    el.send_keys(Keys.ENTER)
                    handled, _ = self._handle_alert_if_present(auto_accept=True)
                    if self.record:
                        self.capture_network('after_search_enter')
                    self._log_action('click_search', {'strategy': 'enter_in_folioMercantil', 'alert': handled})
                except Exception:
                    pass
            except Exception:
                pass
        else:
            # Fallback por label y genérico, pero sin falso negativo del campo específico
            if not self._fill_input_by_label(["folio", "folio electrónico", "folio mercantil"], folio):
                print("No se localizó 'folioMercantil' (id/name). Intentando heurística por label y campo genérico.")

        if not self._click_search():
            print("No se encontró botón de búsqueda; intenta hacer clic manualmente en 'Buscar'. Esperando tabla de resultados...")
        rows = self._parse_results_table()
        # Anotar criterio de búsqueda para trazabilidad
        try:
            for r in rows:
                r['__search_folio__'] = folio
        except Exception:
            pass
        # Recorrer paginación y acumular todas las páginas
        return self._collect_all_pages(rows, tag_key="__search_folio__", tag_val=folio)

    def search_by_otorgante(self, otorgante: str) -> List[Dict]:
        if not self.navigate_to_search():
            raise RuntimeError("No se pudo abrir la sección de consulta.")

        if not self._fill_input_by_label(["otorgante", "deudor", "denominación"], otorgante):
            print("No se encontró campo de 'Otorgante/Deudor'; intentando campo genérico.")

        if not self._click_search():
            print("No se encontró botón de búsqueda; intenta hacer clic manualmente en 'Buscar'. Esperando tabla de resultados...")

        rows = self._parse_results_table()
        return self._collect_all_pages(rows)

    def search_by_desc_bienes(self, texto: str) -> List[Dict]:
        if not self.navigate_to_search():
            raise RuntimeError("No se pudo abrir la sección de consulta.")

        # Intentar localizar el textarea específico por id/name
        #area = self._try_find(By.CSS_SELECTOR, "#descBienes", timeout=0.2)
        area = self._try_find(By.CSS_SELECTOR, "#descBienes", timeout=15)
        if not area:
            area = self._try_find(By.CSS_SELECTOR, "textarea[name='descBienes']", timeout=5)
        if area:
            try:
                # Asignar valor por JS para evitar retrasos por eventos por tecla
                self.driver.execute_script(
                    "arguments[0].value = arguments[1]; "
                    "arguments[0].dispatchEvent(new Event('input', { bubbles: true })); "
                    "arguments[0].dispatchEvent(new Event('change', { bubbles: true })); ",
                    area, texto
                )
                self._log_action('fill_desc_bienes', {'selector': 'descBienes', 'value': texto[:50] + ('…' if len(texto)>50 else '')})
            except Exception:
                try:
                    area.clear(); area.send_keys(texto)
                    self._log_action('fill_desc_bienes', {'selector': 'descBienes', 'value': texto[:50] + ('…' if len(texto)>50 else '')})
                except Exception:
                    pass
        else:
            # Fallback por label que contenga "bienes"
            try:
                el = self._try_find(By.XPATH, "//label[contains(translate(normalize-space(.),'BIENESÁÉÍÓÚÜ','bienesaéíóúü'),'bienes')]/following::textarea[1]", timeout=3)
                if el:
                    try:
                        self.driver.execute_script(
                            "arguments[0].value = arguments[1]; "
                            "arguments[0].dispatchEvent(new Event('input', { bubbles: true })); "
                            "arguments[0].dispatchEvent(new Event('change', { bubbles: true })); ",
                            el, texto
                        )
                        self._log_action('fill_desc_bienes', {'selector': 'label_fallback', 'value': texto[:50] + ('…' if len(texto)>50 else '')})
                    except Exception:
                        el.clear(); el.send_keys(texto)
                        self._log_action('fill_desc_bienes', {'selector': 'label_fallback', 'value': texto[:50] + ('…' if len(texto)>50 else '')})
            except Exception:
                pass

        if not self._click_search():
            print("No se encontró botón de búsqueda; intenta hacer clic manualmente en 'Buscar'. Esperando tabla de resultados...")

        rows = self._parse_results_table()
        try:
            for r in rows:
                r['__search_desc_bienes__'] = texto
            
        except Exception:
            pass
        # Recorrer paginación y acumular todas las páginas
        return self._collect_all_pages(rows, tag_key="__search_desc_bienes__", tag_val=texto)

    def _parse_results_table(self) -> List[Dict]:
        # Buscar explícitamente la tabla que sigue al título "Resultado de la Búsqueda"
        table_el = None
        for xp in [
            "//*[contains(normalize-space(text()), 'Resultado de la Búsqueda')]/following::table[1]",
            "//*[contains(translate(normalize-space(text()), 'RESULTADO DE LA BÚSQUEDA', 'resultado de la búsqueda'), 'resultado de la búsqueda')]/following::table[1]",
            "//table[contains(., 'Número de Garantía') and contains(., 'Operación')]",
        ]:
            table_el = self._try_find(By.XPATH, xp, timeout=0.15)
            if table_el:
                break
        if not table_el:
            self.capture_debug("no_table")
            if self.record:
                self.capture_network('no_table')
            raise RuntimeError("No se encontró tabla de resultados.")

        # Tomar el HTML de la tabla específica
        html = table_el.get_attribute('outerHTML')
        soup = BeautifulSoup(html, "lxml")

        def strip_accents(s: str) -> str:
            try:
                import unicodedata
                return ''.join(c for c in unicodedata.normalize('NFD', s or '') if unicodedata.category(c) != 'Mn')
            except Exception:
                return s or ''

        def headers_for(tbl) -> List[str]:
            hs: List[str] = []
            thead = tbl.find("thead")
            if thead:
                tr = thead.find("tr")
                if tr:
                    hs = [th.get_text(strip=True) for th in tr.find_all(["th", "td"])]
            if not hs:
                tbody = tbl.find("tbody")
                first_tr = tbody.find("tr") if tbody else tbl.find("tr")
                if first_tr:
                    hs = [td.get_text(strip=True) for td in first_tr.find_all(["th", "td"])]
            return hs

        def has(norm: List[str], token: str) -> bool:
            return any(token in h for h in norm)

        def is_results_table(tbl) -> tuple[bool, List[str]]:
            hs = headers_for(tbl)
            norm = [strip_accents((h or '').lower()) for h in hs]
            if len(norm) < 6:
                return (False, hs)
            required = ["numero", "garant", "operaci", "folio"]
            if not all(any(r in h for h in norm) for r in required):
                return (False, hs)
            if not (has(norm, "otorgante") or has(norm, "deudor")):
                return (False, hs)
            # Checar enlaces característicos dentro de las filas (certificaTramite)
            has_cert = False
            try:
                for a in tbl.find_all("a"):
                    href = a.get("href") or ""
                    if "certificaTramite.do" in href:
                        has_cert = True
                        break
            except Exception:
                pass
            if not has_cert:
                return (False, hs)
            return (True, hs)

        tables = soup.find_all("table") or []
        table = None
        headers: List[str] = []
        for tbl in tables:
            ok, hs = is_results_table(tbl)
            if ok:
                table = tbl
                headers = hs
                break
        # Si no detectamos una tabla válida de resultados, no intentar parsear otra cosa
        if table is None:
            return []

        # Filas
        rows: List[Dict] = []
        tbody = table.find("tbody") or table
        # Si usamos la primera fila como encabezado, saltarla en el parsing
        header_used = False
        if tbody and headers:
            first_tr = tbody.find("tr")
            if first_tr:
                header_texts = [td.get_text(strip=True) for td in first_tr.find_all(["th", "td"])]
                # Comparar listas; si coinciden, omitimos esa fila
                if header_texts and len(header_texts) == len(headers) and all(ht == headers[i] for i, ht in enumerate(header_texts)):
                    header_used = True

        trs = tbody.find_all("tr")

        def normalize(s: str) -> str:
            return strip_accents((s or '').strip().lower())

        def is_digitish(val: str) -> bool:
            if not val:
                return False
            v = ''.join(ch for ch in str(val) if ch.isdigit())
            return len(v) >= 4

        def is_valid_row(d: Dict[str, str]) -> bool:
            # Requiere al menos dos de estos: numero de garantia, numero de operacion, folio electronico
            ng = None; no = None; fol = None
            for k, v in d.items():
                nk = normalize(k)
                if ng is None and ('numero' in nk and 'garant' in nk):
                    ng = v
                if no is None and ('numero' in nk and 'operaci' in nk):
                    no = v
                if fol is None and ('folio' in nk):
                    fol = v
            ok = sum([is_digitish(ng), is_digitish(no), is_digitish(fol)]) >= 2
            if not ok:
                return False
            # Evitar filas que son encabezados repetidos
            # Si todos los valores son textos largos o coinciden con headers, descartamos
            values = list(d.values())
            if values and all(len(str(x)) > 100 for x in values):
                return False
            return True
        for idx, tr in enumerate(trs):
            if header_used and idx == 0:
                continue
            cells = tr.find_all(["td", "th"])
            if not cells:
                continue
            data: Dict[str, str] = {}
            for i, cell in enumerate(cells):
                key = headers[i] if i < len(headers) else f"col_{i}"
                data[key] = cell.get_text(strip=True)
            # Link de detalle (primer <a> en la fila)
            a = tr.find("a")
            detail_url = None
            if a and a.get("href"):
                detail_url = self._resolve_app_url(a.get("href"))
            data["__detail_url__"] = detail_url
            # Enlace de Operación (ej. Certificación)
            op_url = None
            op_text = None
            try:
                for a2 in tr.find_all("a"):
                    href = a2.get("href") or ""
                    if "certificaTramite.do" in href:
                        op_url = self._resolve_app_url(href)
                        op_text = a2.get_text(strip=True)
                        break
            except Exception:
                pass
            if op_url:
                data["__operacion_url__"] = op_url
            if op_text:
                data["__operacion_text__"] = op_text
            if is_valid_row(data):
                rows.append(data)
        if self.record:
            self.capture_network('table_parsed')
        return rows

    def _collect_all_pages(self, first_rows: List[Dict], tag_key: str | None = None, tag_val: str | None = None) -> List[Dict]:
        """Recorre la paginación (si existe) y acumula resultados de todas las páginas.
        - Marca cada fila con "__page__".
        - Si se proporciona tag_key/tag_val, lo aplica también a filas de páginas subsiguientes.
        """
        # Página actual
        cur_page = 1
        try:
            cur_txt = self.driver.find_element(By.CSS_SELECTOR, ".pagination li.active a").text.strip()
            if cur_txt.isdigit():
                cur_page = int(cur_txt)
        except Exception:
            pass

        agg: List[Dict] = []
        for r in (first_rows or []):
            try:
                r['__page__'] = cur_page
            except Exception:
                pass
            agg.append(r)

        # Construir mapa de páginas -> JS onclick y deducir total de páginas desde pagBusquedaDwr(total,page,pageSize,...)
        mapping: dict[int, str] = {}
        max_page = cur_page
        total_records = None
        page_size = None
        try:
            import math, re
            anchors = self.driver.find_elements(By.CSS_SELECTOR, ".pagination li a")
            for a in anchors:
                txt = (a.text or "").strip()
                onclick = a.get_attribute("onclick") or ""
                # Mapear números visibles
                if txt.isdigit() and "pagBusquedaDwr" in onclick:
                    num = int(txt)
                    mapping[num] = onclick
                    if num > max_page:
                        max_page = num
                # Extraer parámetros globales desde cualquier anchor
                if "pagBusquedaDwr" in onclick and (total_records is None or page_size is None):
                    m = re.search(r"pagBusquedaDwr\((\d+)\s*,\s*(\d+)\s*,\s*(\d+)", onclick)
                    if m:
                        try:
                            total_records = int(m.group(1))
                            page_size = int(m.group(3))
                        except Exception:
                            total_records = total_records
                            page_size = page_size
            # Si se logró extraer total/page_size, recalcular max_page con ese dato
            if total_records and page_size:
                calc_pages = math.ceil(total_records / page_size)
                if calc_pages > max_page:
                    max_page = calc_pages
            try:
                print(f"[INFO] Total de páginas de la búsqueda: {max_page}")
            except Exception:
                pass
        except Exception:
            pass

        # Avanzar páginas
        for page in range(cur_page + 1, max_page + 1):
            onclick_js = mapping.get(page)
            if onclick_js:
                try:
                    self.driver.execute_script(onclick_js)
                    self._log_action('page_nav', {'to': page, 'strategy': 'onclick'})
                except Exception:
                    pass
            else:
                # Fallback: invocar pagBusquedaDwr(total,page,pageSize,'') si tenemos parámetros
                if total_records and page_size:
                    try:
                        self.driver.execute_script(f"pagBusquedaDwr({total_records},{page},{page_size},'')")
                        self._log_action('page_nav', {'to': page, 'strategy': 'direct_function'})
                    except Exception:
                        # Último recurso: usar enlace "Siguiente"
                        try:
                            nxt = self.driver.find_element(By.XPATH, "//div[contains(@class,'pagination')]//a[contains(translate(normalize-space(.),'SIGUIENTEÁÉÍÓÚÜ','siguienteaéíóúü'),'siguiente')]")
                            js = nxt.get_attribute("onclick") or ""
                            if js:
                                self.driver.execute_script(js)
                                self._log_action('page_nav', {'to': page, 'strategy': 'next'})
                        except Exception:
                            pass
                else:
                    # Último recurso: usar enlace "Siguiente"
                    try:
                        nxt = self.driver.find_element(By.XPATH, "//div[contains(@class,'pagination')]//a[contains(translate(normalize-space(.),'SIGUIENTEÁÉÍÓÚÜ','siguienteaéíóúü'),'siguiente')]")
                        js = nxt.get_attribute("onclick") or ""
                        if js:
                            self.driver.execute_script(js)
                            self._log_action('page_nav', {'to': page, 'strategy': 'next'})
                    except Exception:
                        pass

            # Manejar posibles alertas del portal
            try:
                self._handle_alert_if_present(auto_accept=True)
            except Exception:
                pass

            # Esperar que cambie el indicador de página activa
            try:
                WebDriverWait(self.driver, 6 if not self.fast_mode else 1).until(
                    lambda d: (d.find_element(By.CSS_SELECTOR, ".pagination li.active a").text.strip() == str(page))
                )
            except Exception:
                time.sleep(1.0)

            if self.record:
                try:
                    self.capture_network(f'after_page_nav_{page}')
                except Exception:
                    pass

            # Parsear la tabla de la página actual
            rows = self._parse_results_table()
            for r in rows:
                try:
                    r['__page__'] = page
                    if tag_key and tag_val is not None:
                        r[tag_key] = tag_val
                except Exception:
                    pass
            agg.extend(rows)

        try:
            print("[INFO] Paginación completada.")
        except Exception:
            pass
        return agg

    def _resolve_app_url(self, href: str | None) -> str | None:
        """Resuelve URLs relativas del RUG asegurando el prefijo '/Rug/home/'.
        Ejemplos:
        - 'detalle.do?...' -> 'https://host/Rug/home/detalle.do?...'
        - '/Rug/home/certificaTramite.do?...' -> 'https://host/Rug/home/certificaTramite.do?...'
        - 'https://rug.economia.gob.mx/Rug/home/...' -> se devuelve igual.
        """
        if not href:
            return None
        href = href.strip()
        try:
            if href.startswith("http://") or href.startswith("https://"):
                return href
            if href.startswith("/"):
                return urllib.parse.urljoin(self.base_url, href)
            # Ruta relativa sin prefijo; anteponer contexto de la aplicación
            return urllib.parse.urljoin(self.base_url, "/Rug/home/" + href)
        except Exception:
            return urllib.parse.urljoin(self.base_url, href or "")

    def scrape_detail_page(self, url: str) -> Dict:
        self.go(url)
        # Esperar a que cargue el detalle (puede redirigir a inicia.do y luego inyectar contenido)
        try:
            WebDriverWait(self.driver, 1).until(
                lambda d: (
                    d.find_elements(By.CSS_SELECTOR, "td.encabezadoTablaResumen")
                    or d.find_elements(By.CSS_SELECTOR, "#tiposbienes")
                    or d.find_elements(By.CSS_SELECTOR, "div.tituloHeader1")
                )
            )
        except Exception:
            pass
        if self.record:
            try:
                self.capture_network('after_detail_load')
            except Exception:
                pass
        html = self.driver.page_source
        soup = BeautifulSoup(html, "lxml")
        result: Dict[str, str] = {}

        # Extraer pares clave-valor desde tablas con dos columnas, y listas <dl>
        for table in soup.find_all("table"):
            for tr in table.find_all("tr"):
                cells = tr.find_all(["th", "td"])
                if len(cells) == 2:
                    k = cells[0].get_text(strip=True)
                    v = cells[1].get_text(strip=True)
                    if k:
                        result[k] = v

        for dl in soup.find_all("dl"):
            dts = dl.find_all("dt")
            dds = dl.find_all("dd")
            for dt, dd in zip(dts, dds):
                k = dt.get_text(strip=True)
                v = dd.get_text(strip=True)
                if k:
                    result[k] = v

        # Fallback: capturar todos los textos de filas con más columnas
        if not result:
            for table in soup.find_all("table"):
                for tr in table.find_all("tr"):
                    texts = [c.get_text(strip=True) for c in tr.find_all(["th", "td"])]
                    if len(texts) >= 2:
                        k = texts[0]
                        v = " | ".join(texts[1:])
                        if k:
                            result[k] = v

        result["__detail_url__"] = url
        return result

    def scrape_detail_structured(self, url: str) -> Dict:
        """Extrae campos estructurados específicos del detalle de la garantía mobiliaria.
        Devuelve un dict con claves esperadas para inserción en DB (rug_detail_structured).
        """
        import re
        self.go(url)
        # Esperar a que cargue el detalle (DWR inyecta tablas y textareas)
        try:
            WebDriverWait(self.driver, 1).until(
                lambda d: (
                    d.find_elements(By.CSS_SELECTOR, "td.encabezadoTablaResumen")
                    or d.find_elements(By.CSS_SELECTOR, "#tiposbienes")
                    or d.find_elements(By.CSS_SELECTOR, "div.tituloHeader1")
                )
            )
        except Exception:
            pass
        if self.record:
            try:
                self.capture_network('after_detail_load_struct')
            except Exception:
                pass
        html = self.driver.page_source
        soup = BeautifulSoup(html, "lxml")

        def strip_accents(s: str) -> str:
            try:
                import unicodedata
                return ''.join(c for c in unicodedata.normalize('NFD', s or '') if unicodedata.category(c) != 'Mn')
            except Exception:
                return s or ''

        def norm(s: str) -> str:
            return strip_accents((s or '').strip().lower())

        data: Dict[str, str | List[Dict] | List[str]] = {}

        # Garantía Mobiliaria No.
        try:
            for div in soup.find_all("div", class_="tituloHeader1"):
                txt = div.get_text(" ", strip=True)
                m = re.search(r"Garant[ií]a Mobiliaria No\.?\s*(\d+)", txt, flags=re.IGNORECASE)
                if m:
                    data["numero_garantia"] = m.group(1)
                    break
        except Exception:
            pass

        # Fecha de Inscripción / Fecha del último Asiento
        try:
            header_cells = soup.find_all("td", class_="encabezadoTablaResumen")
            for td in header_cells:
                htxt = norm(td.get_text())
                if "fecha de inscrip" in htxt:
                    table = td.find_parent("table")
                    vals = table.find_all("td", class_="cuerpo1TablaResumen")
                    if len(vals) >= 2:
                        data["fecha_inscripcion"] = vals[0].get_text(strip=True)
                        data["fecha_ultimo_asiento"] = vals[1].get_text(strip=True)
                    break
        except Exception:
            pass

        # Tipo de Asiento / Fecha
        try:
            header_cells = soup.find_all("td", class_="encabezadoTablaResumen")
            for td in header_cells:
                htxt = norm(td.get_text())
                if "tipo de asiento" in htxt:
                    table = td.find_parent("table")
                    vals = table.find_all("td", class_="cuerpo1TablaResumen")
                    if len(vals) >= 2:
                        data["tipo_asiento"] = vals[0].get_text(strip=True)
                        data["fecha_asiento"] = vals[1].get_text(strip=True)
                    break
        except Exception:
            pass

        # Nombre del Acreedor
        try:
            for td in soup.find_all("td", class_="encabezadoTablaResumen"):
                if "nombre del acreedor" in norm(td.get_text()):
                    table = td.find_parent("table")
                    val_td = table.find("td", class_="cuerpo1TablaResumen")
                    if val_td:
                        data["nombre_acreedor"] = val_td.get_text(strip=True)
                    break
        except Exception:
            pass

        # Vigencia
        try:
            for span in soup.find_all("span", class_="textoGeneralRojo"):
                if "vigencia" in norm(span.get_text()):
                    parent = span.find_parent("div") or span
                    full = parent.get_text(" ", strip=True)
                    # Obtener texto después de 'Vigencia:'
                    vig = re.sub(r"^\s*Vigencia:\s*", "", full, flags=re.IGNORECASE)
                    data["vigencia"] = vig
                    break
        except Exception:
            pass

        # Otorgante de la Garantía Mobiliaria (primera fila)
        try:
            # Ubicar encabezado de sección y la tabla inmediata siguiente
            heading = None
            for div in soup.find_all("div", class_="tituloHeader1"):
                if "otorgante de la garantia mobiliaria" in norm(div.get_text()):
                    heading = div; break
            table = heading.find_next("table") if heading else None
            if table:
                tbody = table.find("tbody") or table
                first = tbody.find("tr")
                cells = first.find_all("td") if first else []
                if len(cells) >= 4:
                    data["otorgante_nombre"] = cells[0].get_text(strip=True)
                    data["otorgante_tipo_persona"] = cells[1].get_text(strip=True)
                    data["otorgante_folio_electronico"] = cells[2].get_text(strip=True)
                    data["otorgante_tiene_rfc"] = cells[3].get_text(strip=True)
        except Exception:
            pass

        # Deudor(es) (todas las filas)
        deudores: List[Dict[str, str]] = []
        try:
            heading = None
            for div in soup.find_all("div", class_="tituloHeader1"):
                if "deudor" in norm(div.get_text()):
                    heading = div; break
            table = heading.find_next("table") if heading else None
            if table:
                tbody = table.find("tbody") or table
                for tr in tbody.find_all("tr"):
                    tds = tr.find_all("td")
                    if len(tds) >= 2:
                        deudores.append({
                            "nombre": tds[0].get_text(strip=True),
                            "tipo_persona": tds[1].get_text(strip=True),
                        })
            if deudores:
                data["deudores"] = deudores
        except Exception:
            pass

        # Acto o Contrato que crea la Garantía Mobiliaria (labels con textoGeneralRojo)
        try:
            found_obliga_section = False
            for div in soup.find_all("div", class_="textoGeneralRojo"):
                label = norm(div.get_text(" ", strip=True))
                nxt = div.find_next_sibling()
                # Saltar <p>&nbsp;</p> u otros vacíos
                while nxt and not getattr(nxt, 'get_text', None):
                    nxt = nxt.find_next_sibling()
                val_text = (nxt.get_text(" ", strip=True) if nxt else None)

                if "acto o contrato que crea la obligacion garantizada" in label:
                    found_obliga_section = True
                    data["obligacion_texto"] = val_text
                elif "tipo de garantia mobiliaria" in label:
                    data["tipo_garantia_mobiliaria"] = val_text
                elif "fecha de celebracion del acto o contrato" in label:
                    if not found_obliga_section and not data.get("acto_fecha_celebracion"):
                        data["acto_fecha_celebracion"] = val_text
                    else:
                        data["obligacion_fecha_celebracion"] = val_text
                elif "fecha de terminacion del acto o contrato" in label:
                    data["obligacion_fecha_terminacion"] = val_text
                elif "monto maximo garantizado" in label:
                    data["monto_maximo_garantizado"] = val_text
                elif "terminos y condiciones de la obligacion garantizada" in label:
                    data["terminos_obligacion"] = val_text
        except Exception:
            pass

        # Bienes Muebles objeto de la Garantía Mobiliaria (tabla de items)
        try:
            bienes_items: List[str] = []
            for div in soup.find_all("div", class_="textoGeneralRojo"):
                if "bienes muebles objeto de la garantia mobiliaria" in norm(div.get_text()):
                    table = div.find_next("table")
                    if table:
                        for sp in table.find_all("span", class_="contenidoNota"):
                            bienes_items.append(sp.get_text(strip=True))
                    break
            if bienes_items:
                data["bienes_objeto"] = ", ".join(bienes_items)
        except Exception:
            pass

        # Descripción de Bienes (textarea)
        try:
            area = soup.select_one("#tiposbienes") or soup.select_one("textarea#tiposbienes") or soup.select_one("textarea[name='tiposbienes']")
            if area:
                data["descripcion_bienes"] = (area.get_text() or "").strip()
        except Exception:
            pass

        # Histórico de Trámites (tabla con 4 columnas)
        try:
            hist_head = None
            # Buscar heading por texto
            for tag in soup.find_all(["div", "b", "p", "span", "h1", "h2", "h3"]):
                t = norm(tag.get_text())
                if "historico" in t and "tramite" in t:
                    hist_head = tag
                    break
            histo_rows: List[Dict[str, str]] = []
            if hist_head:
                table = hist_head.find_next("table")
                if table:
                    tbody = table.find("tbody") or table
                    for tr in tbody.find_all("tr"):
                        tds = tr.find_all(["td", "th"])
                        cells = [td.get_text(strip=True) for td in tds]
                        # Esperamos 4 columnas: número de garantía, número de operación, tipo, fecha
                        if len(cells) == 4 and cells[0] and cells[1]:
                            histo_rows.append({
                                "numero_garantia": cells[0],
                                "numero_operacion": cells[1],
                                "tipo_operacion": cells[2],
                                "fecha_creacion": cells[3],
                            })
            if histo_rows:
                data["historico"] = histo_rows
        except Exception:
            pass

        data["__detail_url__"] = url
        return data
    @staticmethod
    def parse_cobros_from_descripcion(texto: str) -> List[Dict]:
        """Parsea líneas tabulares dentro de 'descripcion_bienes' que contengan
        la tabla de 'Derecho al Cobro' con columnas como No. Identificación, No. Cliente,
        Arrendatario, Bien Arrendado, fechas, pagos y montos con IVA.

        Devuelve una lista de dicts con claves estandarizadas.
        """
        import re
        def strip_accents(s: str) -> str:
            try:
                import unicodedata
                return ''.join(c for c in unicodedata.normalize('NFD', s or '') if unicodedata.category(c) != 'Mn')
            except Exception:
                return s or ''
        def norm(s: str) -> str:
            return strip_accents((s or '').strip().lower())

        if not texto:
            return []
        lines = [ln.rstrip() for ln in texto.splitlines()]

        # Detectar encabezado característico
        header_idx = None
        for i, ln in enumerate(lines):
            n = norm(ln)
            if "identificacion del derecho al cobro" in n and "arrendatario" in n:
                header_idx = i
                break
        if header_idx is None:
            # Algunos textos usan tabs y encabezado puede estar en otra línea, buscar palabras clave separadas
            for i, ln in enumerate(lines):
                n = norm(ln)
                if ("derecho al cobro" in n or "identificacion del derecho" in n) and ("no. cliente" in n or "cliente" in n):
                    header_idx = i
                    break
        if header_idx is None:
            return []

        # Categorías comunes para 'Bien Arrendado'
        categorias = [
            'AUTO','CAMIONETA','TRACTOCAMION','TRACTOCAMIÓN','REMOLQUE','MOTOCICLETA','MAQUINARIA',
            'EQUIPO','VEHICULO','VEHÍCULO','TRAILER','CAMION','TRACTOR','AUTOBUS','AUTOBÚS'
        ]
        cat_re = re.compile(r"\b(" + "|".join(re.escape(c) for c in categorias) + r")\b", flags=re.IGNORECASE)
        date_re = re.compile(r"\b\d{2}/\d{2}/\d{4}\b")
        money_re = re.compile(r"\$\s*[\d\.,]+")

        items: List[Dict] = []
        for j in range(header_idx + 1, len(lines)):
            line = lines[j].strip()
            if not line:
                continue
            # Ignorar líneas que son solo fechas placeholder
            if re.fullmatch(r"0{2}/0{2}/\d{4}", line.replace(" ", "")):
                continue
            # Debe contener al menos dos fechas y 5 montos
            date_matches = list(date_re.finditer(line))
            money_matches = list(money_re.finditer(line))
            if len(date_matches) < 2 or len(money_matches) < 5:
                continue

            # Posiciones clave desde el final
            d_inicio = date_matches[-2]
            d_venc = date_matches[-1]
            m_last5 = money_matches[-5:]

            # Pagos pendientes: primer entero entre la segunda fecha y el primer monto de los últimos 5
            tail_between = line[d_venc.end(): m_last5[0].start()] if m_last5 else line[d_venc.end():]
            pagos = None
            m_pagos = re.search(r"(\d+)", tail_between)
            if m_pagos:
                try:
                    pagos = int(m_pagos.group(1))
                except Exception:
                    pagos = None

            # Parte izquierda con índices e identificadores
            left = line[:d_inicio.start()].strip()
            m_head = re.match(r"^(\d+)\s+(\S+)\s+(\S+)\s+(.*)$", left)
            if not m_head:
                # Intentar con tabs explícitos
                parts_tab = re.split(r"\t+", left)
                if len(parts_tab) >= 4:
                    indice = parts_tab[0]; ident = parts_tab[1]; cliente = parts_tab[2]; rest_left = " ".join(parts_tab[3:])
                else:
                    # No se puede parsear adecuadamente
                    continue
            else:
                indice = m_head.group(1)
                ident = m_head.group(2)
                cliente = m_head.group(3)
                rest_left = m_head.group(4)

            # Arrendatario, Bien Arrendado y Descripción
            bien = None; desc = None; arrendatario = None
            m_cat = cat_re.search(rest_left)
            if m_cat:
                arrendatario = rest_left[:m_cat.start()].strip()
                bien = m_cat.group(1).upper()
                desc = rest_left[m_cat.end():].strip()
            else:
                # Fallback por tabs o múltiples espacios
                parts = re.split(r"\t+|\s{2,}", rest_left)
                if len(parts) >= 2:
                    arrendatario = parts[0].strip()
                    bien = parts[1].strip()
                    desc = " ".join(parts[2:]).strip() if len(parts) > 2 else None
                else:
                    # Último fallback: todo como arrendatario
                    arrendatario = rest_left.strip()

            item = {
                "indice": int(indice) if str(indice).isdigit() else None,
                "no_identificacion": ident,
                "numero_cliente": cliente,
                "nombre_arrendatario": arrendatario,
                "bien_arrendado": bien,
                "descripcion_general": desc,
                "fecha_inicio": d_inicio.group(0),
                "fecha_vencimiento": d_venc.group(0),
                "pagos_pendientes": pagos,
                "monto_renta_iva": m_last5[0].group(0) if len(m_last5) >= 1 else None,
                "valor_factura_iva": m_last5[1].group(0) if len(m_last5) >= 2 else None,
                "valor_nominal_iva": m_last5[2].group(0) if len(m_last5) >= 3 else None,
                "valor_presente_iva": m_last5[3].group(0) if len(m_last5) >= 4 else None,
                "valor_residual_iva": m_last5[4].group(0) if len(m_last5) >= 5 else None,
            }

            # Validación mínima: debe tener identificación y cliente
            if item["no_identificacion"] and item["numero_cliente"]:
                items.append(item)

        return items
    def _ensure_folio_mode(self) -> bool:
        """Intentar seleccionar el modo 'Folio electrónico' si el formulario lo tiene como opción."""
        for xpath in [
            "//input[@type='radio' and (contains(translate(@id,'FOLIO','folio'),'folio') or contains(translate(@name,'FOLIO','folio'),'folio'))]",
            "//label[contains(translate(normalize-space(.),'FOLIOÁÉÍÓÚÜ','folioaéíóúü'),'folio')]/preceding::input[@type='radio'][1]",
            "//label[contains(translate(normalize-space(.),'FOLIOÁÉÍÓÚÜ','folioaéíóúü'),'folio electrónico')]/preceding::input[@type='radio'][1]",
        ]:
            el = self._try_find(By.XPATH, xpath, timeout=2)
            if el:
                try:
                    el.click();
                    self._log_action('select_search_mode', {'mode': 'folio'})
                    return True
                except Exception:
                    pass
        return False

    def _find_folio_input(self):
        """Localiza el input de folio por id, name o XPath antes de caer al label genérico."""
        # Por id exacto
        el = self._try_find(By.CSS_SELECTOR, "#folioMercantil", timeout=5)
        if el:
            return el, 'id'
        # Por name exacto
        el = self._try_find(By.CSS_SELECTOR, "input[name='folioMercantil']", timeout=2)
        if el:
            return el, 'name'
        # XPath por id/name
        el = self._try_find(By.XPATH, "//input[@id='folioMercantil' or @name='folioMercantil']", timeout=2)
        if el:
            return el, 'xpath'
        return None, None

    def _wait_for_folio_input(self, timeout: int = 10) -> bool:
        """Espera a que el input de folioMercantil sea visible/clickable."""
        try:
            WebDriverWait(self.driver, timeout).until(
                EC.visibility_of_element_located((By.CSS_SELECTOR, "#folioMercantil"))
            )
            return True
        except TimeoutException:
            pass
        try:
            WebDriverWait(self.driver, max(3, timeout // 2)).until(
                EC.visibility_of_element_located((By.CSS_SELECTOR, "input[name='folioMercantil']"))
            )
            return True
        except TimeoutException:
            return False