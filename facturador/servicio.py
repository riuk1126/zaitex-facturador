"""Lógica principal: configuración, numeración, historial y emisión de comprobantes."""
import datetime
import json
import os
import shutil
import sqlite3
from pathlib import Path

from lxml import etree

from . import firma, montos, pdf, sunat, ubl

CARPETA = Path.home() / "Zaitex Facturador"
CONFIG = CARPETA / "config.json"
DB = CARPETA / "historial.db"

CONFIG_DEFECTO = {
    "ruc": "", "razon_social": "", "nombre_comercial": "ZAITEX", "direccion": "",
    "ubigeo": "", "telefono": "", "email": "", "web": "",
    "logo": "", "color_primario": "#1962EC", "color_secundario": "#F1F3F8",
    "color_acento": "#DC9A00", "color_oscuro": "#181935", "plantilla": "moderna", "diseno": 3,
    "pie": "Gracias por aprender con Zaitex",
    "serie_factura": "F001", "serie_boleta": "B001",
    "cert_ruta": "", "cert_clave": "", "usuario_sol": "", "clave_sol": "",
    "entorno": "beta",
    "consulta_proveedor": "decolecta", "consulta_token": "",
}


def preparar_carpeta():
    CARPETA.mkdir(parents=True, exist_ok=True)
    (CARPETA / "comprobantes").mkdir(exist_ok=True)
    with _db() as con:
        con.execute("""CREATE TABLE IF NOT EXISTS comprobantes (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            tipo TEXT, serie TEXT, numero INTEGER, fecha TEXT,
            cliente_doc TEXT, cliente_nombre TEXT, total REAL,
            estado TEXT, codigo TEXT, mensaje TEXT, hash TEXT,
            entorno TEXT, carpeta TEXT, nombre TEXT, datos TEXT,
            UNIQUE(tipo, serie, numero, entorno))""")
        columnas = [f[1] for f in con.execute("PRAGMA table_info(comprobantes)")]
        if "proximo" not in columnas:
            con.execute("ALTER TABLE comprobantes ADD COLUMN proximo TEXT")
        if "intentos" not in columnas:
            con.execute("ALTER TABLE comprobantes ADD COLUMN intentos INTEGER DEFAULT 0")
        con.execute("""CREATE TABLE IF NOT EXISTS clientes (
            id INTEGER PRIMARY KEY AUTOINCREMENT, tipo_doc TEXT, num_doc TEXT,
            nombre TEXT, direccion TEXT, email TEXT, usos INTEGER DEFAULT 0,
            UNIQUE(tipo_doc, num_doc))""")
        con.execute("""CREATE TABLE IF NOT EXISTS numeracion (
            tipo TEXT, serie TEXT, entorno TEXT, ultimo INTEGER, PRIMARY KEY(tipo, serie, entorno))""")
        con.execute("""CREATE TABLE IF NOT EXISTS consultas (
            tipo_doc TEXT, num_doc TEXT, nombre TEXT, direccion TEXT, estado TEXT,
            condicion TEXT, fecha TEXT, PRIMARY KEY(tipo_doc, num_doc))""")
        con.execute("""CREATE TABLE IF NOT EXISTS productos (
            id INTEGER PRIMARY KEY AUTOINCREMENT, descripcion TEXT UNIQUE,
            precio REAL, afectacion TEXT DEFAULT '10', usos INTEGER DEFAULT 0)""")


def _db():
    return sqlite3.connect(DB)


ZAITEX = {"color_primario": "#1962EC", "color_oscuro": "#181935",
          "color_acento": "#DC9A00", "color_secundario": "#F1F3F8"}


def leer_config():
    cfg = dict(CONFIG_DEFECTO)
    if CONFIG.exists():
        guardado = json.loads(CONFIG.read_text(encoding="utf-8"))
        cfg.update(guardado)
        if guardado.get("diseno", 0) < 3:   # al actualizar: aplicar el diseño y colores de Zaitex
            cfg.update(ZAITEX, diseno=3)
            CONFIG.write_text(json.dumps(cfg, indent=2, ensure_ascii=False), encoding="utf-8")
    return cfg


def guardar_config(cfg):
    # El logo y el certificado se copian a la carpeta del programa
    for clave, destino in (("logo", "logo"), ("cert_ruta", "certificado")):
        ruta = cfg.get(clave)
        if ruta and os.path.exists(ruta) and Path(ruta).parent != CARPETA:
            nuevo = CARPETA / (destino + Path(ruta).suffix.lower())
            shutil.copyfile(ruta, nuevo)
            cfg[clave] = str(nuevo)
    CONFIG.write_text(json.dumps(cfg, indent=2, ensure_ascii=False), encoding="utf-8")


def validar_config(cfg):
    faltan = []
    if not (cfg["ruc"].isdigit() and len(cfg["ruc"]) == 11):
        faltan.append("RUC de 11 dígitos")
    if not cfg["razon_social"].strip():
        faltan.append("razón social")
    if not cfg["cert_ruta"]:
        faltan.append("certificado digital (.pfx)")
    if cfg["entorno"] == "produccion" and not (cfg["usuario_sol"] and cfg["clave_sol"]):
        faltan.append("usuario secundario y clave SOL")
    return faltan


def ultimo_local(tipo, serie, entorno):
    with _db() as con:
        a = con.execute("SELECT MAX(numero) FROM comprobantes WHERE tipo=? AND serie=? AND entorno=?",
                        (tipo, serie, entorno)).fetchone()[0] or 0
        b = con.execute("SELECT ultimo FROM numeracion WHERE tipo=? AND serie=? AND entorno=?",
                        (tipo, serie, entorno)).fetchone()
    return max(a, b[0] if b else 0)


def fijar_ultimo(tipo, serie, entorno, ultimo):
    with _db() as con:
        con.execute("INSERT OR REPLACE INTO numeracion (tipo, serie, entorno, ultimo) VALUES (?,?,?,?)",
                    (tipo, serie, entorno, int(ultimo)))


def siguiente_numero(tipo, serie, entorno):
    return ultimo_local(tipo, serie, entorno) + 1


_VERIFICADAS = set()


def verificar_numeracion(cfg, tipo, forzar=False):
    """En producción pregunta a la SUNAT si el siguiente número ya fue usado
    (por ejemplo, desde otra computadora) y avanza hasta encontrar el libre."""
    serie = cfg["serie_factura"] if tipo == "01" else cfg["serie_boleta"]
    clave_v = (tipo, serie, cfg["ruc"])
    if cfg.get("entorno") != "produccion" or (clave_v in _VERIFICADAS and not forzar):
        return siguiente_numero(tipo, serie, cfg.get("entorno"))
    usuario, clave = _credenciales(cfg)
    if not (usuario and clave):
        return siguiente_numero(tipo, serie, cfg["entorno"])
    candidato = siguiente_numero(tipo, serie, cfg["entorno"])
    for _ in range(50):
        r = sunat.consultar_cdr(cfg["ruc"], usuario, clave, tipo, serie, candidato, timeout=12)
        existe = r.ok is not None or r.codigo in ("0001", "0002", "0003", "0004")
        if not existe:
            break
        fijar_ultimo(tipo, serie, cfg["entorno"], candidato)
        candidato += 1
    _VERIFICADAS.add(clave_v)
    return candidato


def proximo(cfg, tipo):
    serie = cfg["serie_factura"] if tipo == "01" else cfg["serie_boleta"]
    n = siguiente_numero(tipo, serie, cfg["entorno"])
    return {"serie": serie, "numero": n, "texto": f"{serie}-{n:08d}"}


def validar_cliente(tipo, cli, total):
    td, nd = cli.get("tipo_doc", "-"), (cli.get("num_doc") or "").strip()
    if tipo == "01":
        if td != "6" or not (nd.isdigit() and len(nd) == 11):
            return "Para una factura el cliente necesita un RUC de 11 dígitos."
        if not cli.get("nombre"):
            return "Escribe la razón social del cliente."
    else:
        if td == "1" and not (nd.isdigit() and len(nd) == 8):
            return "El DNI debe tener 8 dígitos."
        if total >= 700 and td == "-":
            return "Si la boleta es de S/ 700 o más, la SUNAT pide identificar al cliente (DNI u otro)."
    return None


def _credenciales(cfg):
    if cfg["entorno"] == "beta":
        return "MODDATOS", "moddatos"
    return cfg["usuario_sol"], cfg["clave_sol"]


def emitir(cfg, tipo, cliente, items, fecha=None, enviar=True, observacion=""):
    """Genera, firma, envía y guarda un comprobante. Devuelve un dict con el resultado."""
    faltan = validar_config(cfg)
    if faltan:
        raise ValueError("Falta completar en Configuración: " + ", ".join(faltan) + ".")
    if not items:
        raise ValueError("Agrega al menos un producto o servicio.")
    for it in items:
        if float(it.get("cantidad") or 0) <= 0:
            raise ValueError(f"La cantidad de «{it['descripcion']}» debe ser mayor a 0.")
        if float(it.get("precio") or 0) <= 0:
            raise ValueError(f"Escribe el precio de «{it['descripcion']}» (debe ser mayor a 0).")
    calc = montos.calcular(items)
    error = validar_cliente(tipo, cliente, calc["total"])
    if error:
        raise ValueError(error)

    ahora = datetime.datetime.now()
    serie = cfg["serie_factura"] if tipo == "01" else cfg["serie_boleta"]
    numero = verificar_numeracion(cfg, tipo)
    comp = {"tipo": tipo, "serie": serie, "numero": numero,
            "fecha": fecha or ahora.strftime("%Y-%m-%d"), "hora": ahora.strftime("%H:%M:%S"),
            "moneda": "PEN", "cliente": cliente, "observacion": (observacion or "").strip()[:200]}
    leyenda = montos.monto_en_letras(calc["total"])

    key, cert = firma.cargar_certificado(cfg["cert_ruta"], cfg["cert_clave"])
    root = ubl.construir_xml(cfg, comp, calc, leyenda)
    hash_ = firma.firmar(root, key, cert)
    xml = etree.tostring(root, xml_declaration=True, encoding="UTF-8")

    nombre = sunat.nombre_archivo(cfg["ruc"], tipo, serie, numero)
    carpeta = CARPETA / "comprobantes" / (comp["fecha"][:7] + ("" if cfg["entorno"] == "produccion" else "-PRUEBAS"))
    carpeta.mkdir(parents=True, exist_ok=True)
    (carpeta / (nombre + ".xml")).write_bytes(xml)
    pdf_ruta = carpeta / (nombre + ".pdf")
    pdf.generar_pdf(str(pdf_ruta), cfg, comp, calc, leyenda, hash_,
                    borrador=cfg["entorno"] != "produccion")

    datos = json.dumps({"comp": comp, "items": items}, ensure_ascii=False, default=str)
    with _db() as con:
        cur = con.execute("""INSERT INTO comprobantes (tipo, serie, numero, fecha, cliente_doc,
            cliente_nombre, total, estado, codigo, mensaje, hash, entorno, carpeta, nombre, datos)
            VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (tipo, serie, numero, comp["fecha"], cliente.get("num_doc", ""), cliente.get("nombre", ""),
             float(calc["total"]), "PENDIENTE", "", "Sin enviar", hash_, cfg["entorno"],
             str(carpeta), nombre, datos))
        id_ = cur.lastrowid
        if cliente.get("num_doc"):
            con.execute("""INSERT INTO clientes (tipo_doc, num_doc, nombre, direccion, usos)
                VALUES (?,?,?,?,1) ON CONFLICT(tipo_doc, num_doc) DO UPDATE SET
                nombre=excluded.nombre, direccion=COALESCE(NULLIF(excluded.direccion,''), clientes.direccion),
                usos=clientes.usos+1""",
                (cliente["tipo_doc"], cliente["num_doc"], cliente.get("nombre", ""), cliente.get("direccion", "")))
        for it in items:
            con.execute("""INSERT INTO productos (descripcion, precio, afectacion, usos) VALUES (?,?,?,1)
                ON CONFLICT(descripcion) DO UPDATE SET precio=excluded.precio,
                afectacion=excluded.afectacion, usos=productos.usos+1""",
                (it["descripcion"], float(it["precio"]), it.get("afectacion", "10")))

    resultado = {"id": id_, "nombre": nombre, "pdf": str(pdf_ruta), "estado": "PENDIENTE",
                 "mensaje": "Generado sin enviar", "total": calc["total"],
                 "serie_numero": f"{serie}-{numero}"}
    if enviar:
        resultado.update(enviar_a_sunat(cfg, id_))
    return resultado


AVISOS = []   # avisos para la ventana (comprobantes aceptados en segundo plano)


def _en_proceso(mensaje):
    m = (mensaje or "").lower()
    return "en proceso" in m or "vuelva a intentarlo" in m or "vuelva intentarlo" in m


def _error_de_acceso(r):
    m = (r.descripcion or "").lower()
    return (r.codigo.isdigit() and 100 <= int(r.codigo) <= 119) or "perfil" in m \
        or "usuario" in m and ("incorrect" in m or "no existe" in m or "suspendido" in m) \
        or "contraseña" in m or "clave" in m and "incorrect" in m


def reactivar_pendientes():
    """Tras corregir usuario o clave, los pendientes bloqueados vuelven a la cola."""
    with _db() as con:
        con.execute("UPDATE comprobantes SET proximo=NULL WHERE estado='PENDIENTE' AND proximo LIKE '9999%'")


def _registrado_antes(r):
    m = (r.descripcion or "").lower()
    return r.codigo in ("1032", "1033") or "registrado previamente" in m or "ya está informado" in m \
        or "ya esta informado" in m


def _guardar_resultado(id_, carpeta, nombre, r, estado, proximo=None):
    if r.cdr_zip:
        (Path(carpeta) / ("R-" + nombre + ".zip")).write_bytes(r.cdr_zip)
    mensaje = r.descripcion + ("" if not r.observaciones else " | Obs: " + "; ".join(r.observaciones))
    with _db() as con:
        con.execute("""UPDATE comprobantes SET estado=?, codigo=?, mensaje=?, proximo=?,
                       intentos=COALESCE(intentos,0)+1 WHERE id=?""",
                    (estado, r.codigo, mensaje, proximo, id_))
    return {"estado": estado, "codigo": r.codigo, "mensaje": mensaje}


import threading as _th
_ENVIANDO = set()
_LOCK = _th.Lock()


def enviar_a_sunat(cfg, id_, automatico=False):
    with _LOCK:
        if id_ in _ENVIANDO:
            return {"estado": "PENDIENTE", "codigo": "", "mensaje": "Ya se está enviando, espera un momento."}
        _ENVIANDO.add(id_)
    try:
        return _enviar_a_sunat(cfg, id_, automatico)
    finally:
        with _LOCK:
            _ENVIANDO.discard(id_)


def _enviar_a_sunat(cfg, id_, automatico=False):
    """Envía (o reenvía) un comprobante. En producción, si la SUNAT dice que ya lo tiene
    o que está en proceso, consulta directamente su constancia (CDR) sin esperar."""
    with _db() as con:
        tipo, serie, numero, carpeta, nombre, entorno, estado_previo, mensaje_previo = con.execute(
            """SELECT tipo, serie, numero, carpeta, nombre, entorno, estado, mensaje
               FROM comprobantes WHERE id=?""", (id_,)).fetchone()
    usuario, clave = _credenciales(dict(cfg, entorno=entorno))
    ahora = datetime.datetime.now()

    def consultar():
        if entorno != "produccion":
            return None
        c = sunat.consultar_cdr(cfg["ruc"], usuario, clave, tipo, serie, numero)
        if c.ok is None:
            return None if c.codigo != "NOEXISTE" else "NOEXISTE"
        return c

    # 1) Si antes quedó "en proceso", primero preguntamos por la constancia (rápido)
    if estado_previo == "PENDIENTE" and _en_proceso(mensaje_previo):
        c = consultar()
        if c not in (None, "NOEXISTE"):
            res = _guardar_resultado(id_, carpeta, nombre, c, "ACEPTADO" if c.ok and c.codigo in ("0", "")
                                     else "OBSERVADO" if c.ok else "RECHAZADO")
            _avisar(id_, serie, numero, res)
            return res

    xml = (Path(carpeta) / (nombre + ".xml")).read_bytes()
    r = sunat.enviar(entorno, cfg["ruc"], usuario, clave, nombre, xml)
    if r.ok:
        res = _guardar_resultado(id_, carpeta, nombre, r, "ACEPTADO" if r.codigo in ("0", "") else "OBSERVADO")
    elif _registrado_antes(r) or _en_proceso(r.descripcion):
        c = consultar()
        if c not in (None, "NOEXISTE"):
            res = _guardar_resultado(id_, carpeta, nombre, c, "ACEPTADO" if c.ok and c.codigo in ("0", "")
                                     else "OBSERVADO" if c.ok else "RECHAZADO")
        elif _registrado_antes(r) and entorno != "produccion":
            r.descripcion = "La SUNAT ya lo tenía registrado (prueba)."
            res = _guardar_resultado(id_, carpeta, nombre, r, "ACEPTADO")
        else:
            espera = 15 if _en_proceso(r.descripcion) else 5
            r.descripcion = (r.descripcion.rstrip(". ") + f". Se reintentará solo a las "
                             f"{(ahora + datetime.timedelta(minutes=espera)).strftime('%H:%M')}.")
            res = _guardar_resultado(id_, carpeta, nombre, r, "PENDIENTE",
                                     (ahora + datetime.timedelta(minutes=espera)).isoformat(timespec="seconds"))
    elif r.codigo == "0111" or "perfil" in (r.descripcion or "").lower():
        # Permiso del usuario secundario aún no activo (la SUNAT puede tardar hasta 24 h): reintento cada hora
        prox = ahora + datetime.timedelta(minutes=60)
        r.descripcion = ("El usuario secundario aún no tiene activo el permiso de envío (si es nuevo, la SUNAT "
                         f"puede tardar hasta 24 horas). Se reintentará solo a las {prox.strftime('%H:%M')}.")
        res = _guardar_resultado(id_, carpeta, nombre, r, "PENDIENTE", prox.isoformat(timespec="seconds"))
    elif _error_de_acceso(r):
        # usuario o clave incorrectos: no reintentar solo (la SUNAT podría bloquear el usuario)
        r.descripcion = (r.descripcion.rstrip(". ") + ". Revisa tu usuario secundario SOL y su clave "
                         "(Conexión SUNAT). Luego pulsa Reenviar.")
        res = _guardar_resultado(id_, carpeta, nombre, r, "PENDIENTE", "9999-12-31T00:00:00")
    elif r.codigo == "RED" or (r.codigo.isdigit() and int(r.codigo) < 2000) or not r.codigo.isdigit():
        r.descripcion = r.descripcion.rstrip(". ") + ". Se reintentará solo en unos minutos."
        res = _guardar_resultado(id_, carpeta, nombre, r, "PENDIENTE",
                                 (ahora + datetime.timedelta(minutes=3)).isoformat(timespec="seconds"))
    else:
        res = _guardar_resultado(id_, carpeta, nombre, r, "RECHAZADO")
    if automatico:
        _avisar(id_, serie, numero, res)
    return res


def _avisar(id_, serie, numero, res):
    if res["estado"] in ("ACEPTADO", "OBSERVADO", "RECHAZADO"):
        AVISOS.append({"id": id_, "comprobante": f"{serie}-{numero}", "estado": res["estado"],
                       "mensaje": res["mensaje"]})


def reintentar_pendientes(cfg):
    """Revisa los comprobantes pendientes (de los últimos 3 días) y los reenvía cuando toca."""
    limite = (datetime.date.today() - datetime.timedelta(days=3)).isoformat()
    ahora = datetime.datetime.now().isoformat(timespec="seconds")
    with _db() as con:
        ids = [f[0] for f in con.execute(
            """SELECT id FROM comprobantes WHERE estado='PENDIENTE' AND fecha >= ?
               AND (proximo IS NULL OR proximo <= ?) ORDER BY id""", (limite, ahora))]
    for id_ in ids:
        try:
            enviar_a_sunat(cfg, id_, automatico=True)
        except Exception:
            pass


def iniciar_reintentos():
    import threading
    import time

    def bucle():
        time.sleep(20)
        try:   # al abrir: confirmar con la SUNAT la numeración (solo producción)
            cfg = leer_config()
            for t in ("03", "01"):
                verificar_numeracion(cfg, t)
        except Exception:
            pass
        while True:
            try:
                reintentar_pendientes(leer_config())
            except Exception:
                pass
            time.sleep(60)
    threading.Thread(target=bucle, daemon=True).start()


def historial(entorno=None, texto=""):
    q = "SELECT id, tipo, serie, numero, fecha, cliente_nombre, cliente_doc, total, estado, mensaje, carpeta, nombre, entorno FROM comprobantes"
    cond, args = [], []
    if entorno:
        cond.append("entorno=?")
        args.append(entorno)
    if texto:
        cond.append("(cliente_nombre LIKE ? OR cliente_doc LIKE ? OR serie||'-'||numero LIKE ?)")
        args += [f"%{texto}%"] * 3
    if cond:
        q += " WHERE " + " AND ".join(cond)
    q += " ORDER BY id DESC"
    with _db() as con:
        return con.execute(q, args).fetchall()


def regenerar_pdf(cfg, id_):
    """Vuelve a crear el PDF con el diseño actual (por ejemplo, si cambiaste el logo)."""
    with _db() as con:
        carpeta, nombre, datos, hash_, entorno = con.execute(
            "SELECT carpeta, nombre, datos, hash, entorno FROM comprobantes WHERE id=?", (id_,)).fetchone()
    d = json.loads(datos)
    calc = montos.calcular(d["items"])
    ruta = Path(carpeta) / (nombre + ".pdf")
    pdf.generar_pdf(str(ruta), cfg, d["comp"], calc, montos.monto_en_letras(calc["total"]),
                    hash_, borrador=entorno != "produccion")
    return str(ruta)


# ---------------- Clientes y productos ----------------
def clientes(texto=""):
    with _db() as con:
        return [dict(zip(("id", "tipo_doc", "num_doc", "nombre", "direccion", "usos"), f)) for f in con.execute(
            """SELECT id, tipo_doc, num_doc, nombre, direccion, usos FROM clientes
               WHERE nombre LIKE ? OR num_doc LIKE ? ORDER BY usos DESC, nombre LIMIT 200""",
            (f"%{texto}%", f"%{texto}%"))]


def guardar_cliente(d):
    with _db() as con:
        if d.get("id"):
            con.execute("UPDATE clientes SET tipo_doc=?, num_doc=?, nombre=?, direccion=? WHERE id=?",
                        (d["tipo_doc"], d["num_doc"], d["nombre"], d.get("direccion", ""), d["id"]))
        else:
            con.execute("INSERT OR REPLACE INTO clientes (tipo_doc, num_doc, nombre, direccion) VALUES (?,?,?,?)",
                        (d["tipo_doc"], d["num_doc"], d["nombre"], d.get("direccion", "")))


def borrar(tabla, id_):
    assert tabla in ("clientes", "productos")
    with _db() as con:
        con.execute(f"DELETE FROM {tabla} WHERE id=?", (id_,))


def productos():
    with _db() as con:
        return [dict(zip(("id", "descripcion", "precio", "afectacion", "usos"), f)) for f in con.execute(
            "SELECT id, descripcion, precio, afectacion, usos FROM productos ORDER BY usos DESC, descripcion")]


def guardar_producto(d):
    with _db() as con:
        if d.get("id"):
            con.execute("UPDATE productos SET descripcion=?, precio=?, afectacion=? WHERE id=?",
                        (d["descripcion"], float(d["precio"]), d.get("afectacion", "10"), d["id"]))
        else:
            con.execute("""INSERT INTO productos (descripcion, precio, afectacion) VALUES (?,?,?)
                ON CONFLICT(descripcion) DO UPDATE SET precio=excluded.precio, afectacion=excluded.afectacion""",
                        (d["descripcion"], float(d["precio"]), d.get("afectacion", "10")))


def resumen(entorno):
    hoy = datetime.date.today()
    mes = hoy.strftime("%Y-%m")
    with _db() as con:
        tot_mes, n_mes = con.execute(
            """SELECT COALESCE(SUM(total),0), COUNT(*) FROM comprobantes
               WHERE entorno=? AND fecha LIKE ? AND estado IN ('ACEPTADO','OBSERVADO')""",
            (entorno, mes + "%")).fetchone()
        tot_hoy = con.execute(
            """SELECT COALESCE(SUM(total),0) FROM comprobantes WHERE entorno=? AND fecha=?
               AND estado IN ('ACEPTADO','OBSERVADO')""", (entorno, hoy.isoformat())).fetchone()[0]
        pendientes = con.execute(
            "SELECT COUNT(*) FROM comprobantes WHERE entorno=? AND estado='PENDIENTE'", (entorno,)).fetchone()[0]
        n_clientes = con.execute("SELECT COUNT(*) FROM clientes").fetchone()[0]
        dias = con.execute(
            """SELECT fecha, SUM(total) FROM comprobantes WHERE entorno=? AND fecha >= ?
               AND estado IN ('ACEPTADO','OBSERVADO') GROUP BY fecha""",
            (entorno, (hoy - datetime.timedelta(days=13)).isoformat())).fetchall()
    por_dia = dict(dias)
    serie = []
    for i in range(13, -1, -1):
        d = (hoy - datetime.timedelta(days=i)).isoformat()
        serie.append({"fecha": d, "total": round(por_dia.get(d, 0), 2)})
    return {"mes": round(tot_mes, 2), "n_mes": n_mes, "hoy": round(tot_hoy, 2),
            "pendientes": pendientes, "clientes": n_clientes, "dias": serie}


def eliminar_comprobante(id_):
    """Solo se pueden eliminar comprobantes de prueba o rechazados por la SUNAT.
    Los aceptados en producción no se borran: se anulan con una comunicación de baja o nota de crédito."""
    with _db() as con:
        fila = con.execute("SELECT entorno, estado, carpeta, nombre FROM comprobantes WHERE id=?", (id_,)).fetchone()
        if not fila:
            raise ValueError("No existe ese comprobante.")
        entorno, estado, carpeta, nombre = fila
        if entorno == "produccion" and estado != "RECHAZADO":
            raise ValueError("Este comprobante es real ante la SUNAT y no se puede eliminar. "
                             "Para anularlo se usa una comunicación de baja o una nota de crédito.")
        con.execute("DELETE FROM comprobantes WHERE id=?", (id_,))
    for f in (nombre + ".xml", nombre + ".pdf", "R-" + nombre + ".zip"):
        try:
            (Path(carpeta) / f).unlink()
        except OSError:
            pass


# ---------------- Búsqueda de RUC / DNI ----------------
def buscar_documento(cfg, tipo_doc, numero, forzar=False):
    """Primero busca en tus clientes y consultas guardadas (no gasta consultas);
    si no está, pregunta al servicio externo y guarda el resultado."""
    from . import consulta
    numero = (numero or "").strip()
    if not forzar:
        with _db() as con:
            f = con.execute("SELECT nombre, direccion FROM clientes WHERE tipo_doc=? AND num_doc=?",
                            (tipo_doc, numero)).fetchone()
            g = con.execute("""SELECT nombre, direccion, estado, condicion, fecha FROM consultas
                               WHERE tipo_doc=? AND num_doc=?""", (tipo_doc, numero)).fetchone()
        reciente = g and g[4] >= (datetime.date.today() - datetime.timedelta(days=30)).isoformat()
        if f and f[0] and (tipo_doc != "6" or reciente):
            return {"nombre": f[0], "direccion": f[1] or (g[1] if g else ""),
                    "estado": g[2] if g else "", "condicion": g[3] if g else "", "fuente": "guardado"}
        if g and reciente:
            return {"nombre": g[0], "direccion": g[1], "estado": g[2], "condicion": g[3], "fuente": "guardado"}
    r = consulta.consultar(tipo_doc, numero, cfg.get("consulta_proveedor"), cfg.get("consulta_token"))
    with _db() as con:
        con.execute("""INSERT OR REPLACE INTO consultas VALUES (?,?,?,?,?,?,?)""",
                    (tipo_doc, numero, r["nombre"], r["direccion"], r["estado"], r["condicion"],
                     datetime.date.today().isoformat()))
    r["fuente"] = "consulta"
    return r
