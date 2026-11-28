"""Servidor local (solo en tu computadora) que sirve la ventana del programa."""
import json
import mimetypes
import os
import platform
import subprocess
import tempfile
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from . import actualizador, consulta, firma, marca, montos, pdf, servicio

ventana = None  # proceso de la ventana del programa (lo asigna el lanzador)

WEB = Path(__file__).parent / "web"


def abrir_en_sistema(ruta):
    ruta = str(ruta)
    sistema = platform.system()
    if sistema == "Windows":
        os.startfile(ruta)  # noqa
    elif sistema == "Darwin":
        subprocess.Popen(["open", ruta])
    else:
        subprocess.Popen(["xdg-open", ruta])


class Manejador(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    # ---------- utilidades ----------
    def _json(self, data, code=200):
        body = json.dumps(data, ensure_ascii=False, default=str).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _archivo(self, ruta, tipo=None, descarga=None):
        ruta = Path(ruta)
        if not ruta.exists():
            return self._json({"error": "Archivo no encontrado"}, 404)
        data = ruta.read_bytes()
        self.send_response(200)
        self.send_header("Content-Type", tipo or mimetypes.guess_type(str(ruta))[0] or "application/octet-stream")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        if descarga:
            self.send_header("Content-Disposition", f'attachment; filename="{descarga}"')
        self.end_headers()
        self.wfile.write(data)

    def _cuerpo(self):
        n = int(self.headers.get("Content-Length") or 0)
        return self.rfile.read(n) if n else b""

    def _fila(self, id_):
        for f in servicio.historial():
            if f[0] == int(id_):
                return f
        return None

    def _seguro(self):
        # Solo se aceptan peticiones hechas desde la propia ventana del programa
        origen = self.headers.get("Origin")
        host = self.headers.get("Host", "")
        return origen is None or origen.endswith(host)

    # ---------- GET ----------
    def do_GET(self):
        u = urlparse(self.path)
        p = u.path
        try:
            if p in ("/", "/index.html"):
                return self._archivo(WEB / "index.html", "text/html; charset=utf-8")
            if p == "/api/config":
                cfg = servicio.leer_config()
                cfg["cert_clave"] = "••••" if cfg["cert_clave"] else ""
                cfg["clave_sol"] = "••••" if cfg["clave_sol"] else ""
                cfg["consulta_token"] = "••••" if cfg["consulta_token"] else ""
                cfg["tiene_logo"] = True   # si no subió uno, se usa el de Zaitex
                cfg["tiene_cert"] = bool(cfg["cert_ruta"] and os.path.exists(cfg["cert_ruta"]))
                cfg["carpeta"] = str(servicio.CARPETA)
                return self._json(cfg)
            if p in ("/api/icono", "/favicon.ico"):
                return self._archivo(pdf.LOGO_DEFECTO, "image/png")
            if p == "/api/logo":
                logo = servicio.leer_config()["logo"]
                if not (logo and os.path.exists(logo)):
                    logo = pdf.LOGO_DEFECTO
                return self._archivo(logo)
            if p == "/api/proximo":
                cfg = servicio.leer_config()
                return self._json({t: servicio.proximo(cfg, t) for t in ("01", "03")})
            if p == "/api/avisos":
                avisos = list(servicio.AVISOS)
                servicio.AVISOS.clear()
                return self._json(avisos)
            if p == "/api/actualizacion":
                return self._json(actualizador.estado)
            if p == "/api/consulta":
                q = parse_qs(u.query)
                try:
                    r = servicio.buscar_documento(servicio.leer_config(), q.get("tipo", [""])[0],
                                                  q.get("numero", [""])[0], q.get("forzar", ["0"])[0] == "1")
                    return self._json(r)
                except consulta.ErrorConsulta as e:
                    return self._json({"error": str(e)}, 400)
            if p == "/api/resumen":
                return self._json(servicio.resumen(servicio.leer_config()["entorno"]))
            if p == "/api/clientes":
                return self._json(servicio.clientes(parse_qs(u.query).get("q", [""])[0]))
            if p == "/api/productos":
                return self._json(servicio.productos())
            if p == "/api/historial":
                q = parse_qs(u.query).get("q", [""])[0]
                filas = servicio.historial(texto=q)
                claves = ["id", "tipo", "serie", "numero", "fecha", "cliente", "doc", "total",
                          "estado", "mensaje", "carpeta", "nombre", "entorno"]
                return self._json([dict(zip(claves, f)) for f in filas])
            if p.startswith("/api/archivo/"):
                _, _, _, id_, clase = p.split("/")
                f = self._fila(id_)
                if not f:
                    return self._json({"error": "No existe"}, 404)
                carpeta, nombre = Path(f[10]), f[11]
                if clase == "pdf":
                    return self._archivo(carpeta / (nombre + ".pdf"), "application/pdf")
                if clase == "xml":
                    return self._archivo(carpeta / (nombre + ".xml"), "application/xml", nombre + ".xml")
                if clase == "cdr":
                    return self._archivo(carpeta / ("R-" + nombre + ".zip"), "application/zip", "R-" + nombre + ".zip")
            return self._json({"error": "No encontrado"}, 404)
        except Exception as e:
            return self._json({"error": str(e)}, 500)

    # ---------- POST ----------
    def do_POST(self):
        if not self._seguro():
            return self._json({"error": "Origen no permitido"}, 403)
        u = urlparse(self.path)
        p = u.path
        try:
            if p == "/api/config":
                nuevo = json.loads(self._cuerpo() or b"{}")
                cfg = servicio.leer_config()
                for k in servicio.CONFIG_DEFECTO:
                    if k in nuevo and k not in ("logo", "cert_ruta"):
                        if k in ("cert_clave", "clave_sol", "consulta_token") and nuevo[k] == "••••":
                            continue
                        cfg[k] = str(nuevo[k]).strip()
                cfg["ruc"] = cfg["ruc"].replace(" ", "")
                cfg["serie_factura"] = cfg["serie_factura"].upper()
                cfg["serie_boleta"] = cfg["serie_boleta"].upper()
                servicio.guardar_config(cfg)
                if any(k in nuevo for k in ("usuario_sol", "clave_sol", "entorno")):
                    servicio.reactivar_pendientes()
                return self._json({"ok": True})

            if p == "/api/subir":
                q = parse_qs(u.query)
                clase = q.get("clase", [""])[0]
                nombre = q.get("nombre", ["archivo"])[0]
                ext = Path(nombre).suffix.lower()
                data = self._cuerpo()
                cfg = servicio.leer_config()
                if clase == "logo":
                    if ext not in (".png", ".jpg", ".jpeg"):
                        return self._json({"error": "El logo debe ser PNG o JPG."}, 400)
                    for viejo in servicio.CARPETA.glob("logo.*"):
                        viejo.unlink()
                    destino = servicio.CARPETA / ("logo" + ext)
                    destino.write_bytes(data)
                    cfg["logo"] = str(destino)
                elif clase == "cert":
                    if ext not in (".pfx", ".p12"):
                        return self._json({"error": "El certificado debe ser un archivo .pfx o .p12."}, 400)
                    destino = servicio.CARPETA / ("certificado" + ext)
                    destino.write_bytes(data)
                    cfg["cert_ruta"] = str(destino)
                else:
                    return self._json({"error": "Tipo no válido"}, 400)
                servicio.guardar_config(cfg)
                return self._json({"ok": True})

            if p == "/api/numeracion":
                d = json.loads(self._cuerpo())
                cfg = servicio.leer_config()
                for tipo, campo in (("03", "ultimo_boleta"), ("01", "ultimo_factura")):
                    if str(d.get(campo, "")).strip() == "":
                        continue
                    serie = cfg["serie_factura"] if tipo == "01" else cfg["serie_boleta"]
                    nuevo = int(d[campo])
                    actual = servicio.ultimo_local(tipo, serie, cfg["entorno"])
                    if nuevo < actual:
                        return self._json({"error": f"En {serie} ya vas en el {actual}: no se puede bajar la numeración."}, 400)
                    servicio.fijar_ultimo(tipo, serie, cfg["entorno"], nuevo)
                return self._json({t: servicio.proximo(cfg, t) for t in ("01", "03")})
            if p == "/api/verificar_numeracion":
                cfg = servicio.leer_config()
                for t in ("01", "03"):
                    servicio.verificar_numeracion(cfg, t, forzar=True)
                return self._json({t: servicio.proximo(cfg, t) for t in ("01", "03")})
            if p == "/api/buscar_actualizacion":
                actualizador.buscar_ahora()
                return self._json(actualizador.estado)
            if p == "/api/actualizar_ahora":
                if not actualizador.aplicar():
                    return self._json({"error": "La actualización aún no está lista."}, 400)
                self._json({"ok": True})
                def cerrar():
                    import time
                    time.sleep(1)
                    if ventana and ventana.poll() is None:
                        ventana.terminate()
                    else:
                        os._exit(0)
                threading.Thread(target=cerrar, daemon=True).start()
                return
            if p == "/api/colores_zaitex":
                cfg = servicio.leer_config()
                cfg.update(servicio.ZAITEX)
                servicio.guardar_config(cfg)
                return self._json(servicio.ZAITEX)
            if p == "/api/colores_del_logo":
                cfg = servicio.leer_config()
                colores = marca.colores_del_logo(cfg["logo"]) if cfg.get("logo") else None
                if not colores:
                    return self._json({"error": "Primero sube tu logo."}, 400)
                cfg.update(colores)
                servicio.guardar_config(cfg)
                return self._json(colores)
            if p == "/api/clientes":
                servicio.guardar_cliente(json.loads(self._cuerpo()))
                return self._json({"ok": True})
            if p == "/api/productos":
                servicio.guardar_producto(json.loads(self._cuerpo()))
                return self._json({"ok": True})
            if p.startswith("/api/eliminar_comprobante/"):
                servicio.eliminar_comprobante(int(p.rsplit("/", 1)[1]))
                return self._json({"ok": True})
            if p.startswith("/api/borrar/"):
                _, _, _, tabla, id_ = p.split("/")
                servicio.borrar(tabla, int(id_))
                return self._json({"ok": True})
            if p == "/api/probar_certificado":
                cfg = servicio.leer_config()
                key, cert = firma.cargar_certificado(cfg["cert_ruta"], cfg["cert_clave"])
                vence = cert.not_valid_after_utc.strftime("%d/%m/%Y")
                titular = cert.subject.rfc4514_string()
                return self._json({"ok": True, "titular": titular, "vence": vence})

            if p == "/api/vista_previa":
                d = json.loads(self._cuerpo())
                cfg = servicio.leer_config()
                if d.get("plantilla"):
                    cfg["plantilla"] = d["plantilla"]
                items = d.get("items") or [{"descripcion": "Curso de ejemplo", "cantidad": 1, "precio": 100}]
                calc = montos.calcular(items)
                tipo = d.get("tipo", "01")
                comp = {"tipo": tipo, "fecha": __import__("datetime").date.today().isoformat(),
                        "observacion": d.get("observacion", ""),
                        "serie": cfg["serie_factura"] if tipo == "01" else cfg["serie_boleta"],
                        "numero": 0, "moneda": "PEN",
                        "cliente": d.get("cliente") or {"tipo_doc": "6", "num_doc": "20000000001",
                                                         "nombre": "CLIENTE DE EJEMPLO S.A.C."}}
                datos = dict(cfg)
                if not datos["ruc"]:
                    datos["ruc"] = "00000000000"
                if not datos["razon_social"]:
                    datos["razon_social"] = "TU RAZÓN SOCIAL"
                tmp = Path(tempfile.gettempdir()) / "zaitex_vista_previa.pdf"
                pdf.generar_pdf(str(tmp), datos, comp, calc, montos.monto_en_letras(calc["total"]),
                                None, borrador=True)
                return self._archivo(tmp, "application/pdf")

            if p == "/api/emitir":
                d = json.loads(self._cuerpo())
                cfg = servicio.leer_config()
                r = servicio.emitir(cfg, d["tipo"], d["cliente"], d["items"],
                                    enviar=d.get("enviar", True), observacion=d.get("observacion", ""))
                return self._json(r)

            if p.startswith("/api/reenviar/"):
                id_ = int(p.rsplit("/", 1)[1])
                return self._json(servicio.enviar_a_sunat(servicio.leer_config(), id_))

            if p.startswith("/api/rehacer_pdf/"):
                id_ = int(p.rsplit("/", 1)[1])
                servicio.regenerar_pdf(servicio.leer_config(), id_)
                return self._json({"ok": True})

            if p.startswith("/api/abrir/"):
                _, _, _, id_, clase = p.split("/")
                f = self._fila(id_)
                ruta = Path(f[10]) if clase == "carpeta" else Path(f[10]) / (f[11] + ".pdf")
                abrir_en_sistema(ruta)
                return self._json({"ok": True})

            if p == "/api/abrir_carpeta_principal":
                abrir_en_sistema(servicio.CARPETA)
                return self._json({"ok": True})

            return self._json({"error": "No encontrado"}, 404)
        except (ValueError, firma.ErrorCertificado) as e:
            return self._json({"error": str(e)}, 400)
        except Exception as e:
            return self._json({"error": f"Ocurrió un problema: {e}"}, 500)


def iniciar(puerto=0, reintentos=True):
    servicio.preparar_carpeta()
    if reintentos:
        servicio.iniciar_reintentos()
    srv = ThreadingHTTPServer(("127.0.0.1", puerto), Manejador)
    hilo = threading.Thread(target=srv.serve_forever, daemon=True)
    hilo.start()
    return srv
