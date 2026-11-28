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
        con.execute("""CREATE TABLE IF NOT EXISTS clientes (
            id INTEGER PRIMARY KEY AUTOINCREMENT, tipo_doc TEXT, num_doc TEXT,
            nombre TEXT, direccion TEXT, email TEXT, usos INTEGER DEFAULT 0,
            UNIQUE(tipo_doc, num_doc))""")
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


def siguiente_numero(tipo, serie, entorno):
    with _db() as con:
        r = con.execute("SELECT MAX(numero) FROM comprobantes WHERE tipo=? AND serie=? AND entorno=?",
                        (tipo, serie, entorno)).fetchone()
    return (r[0] or 0) + 1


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
    numero = siguiente_numero(tipo, serie, cfg["entorno"])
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


def enviar_a_sunat(cfg, id_):
    with _db() as con:
        carpeta, nombre, entorno = con.execute(
            "SELECT carpeta, nombre, entorno FROM comprobantes WHERE id=?", (id_,)).fetchone()
    xml = (Path(carpeta) / (nombre + ".xml")).read_bytes()
    usuario, clave = _credenciales(dict(cfg, entorno=entorno))
    r = sunat.enviar(entorno, cfg["ruc"], usuario, clave, nombre, xml)
    if r.ok:
        estado = "ACEPTADO" if r.codigo in ("0", "") else "OBSERVADO"
    elif r.codigo == "RED" or (r.codigo.isdigit() and int(r.codigo) < 2000):
        estado = "PENDIENTE"   # no llegó o error temporal: se puede reenviar
    else:
        estado = "RECHAZADO"
    if r.cdr_zip:
        (Path(carpeta) / ("R-" + nombre + ".zip")).write_bytes(r.cdr_zip)
    mensaje = r.descripcion + ("" if not r.observaciones else " | Obs: " + "; ".join(r.observaciones))
    with _db() as con:
        con.execute("UPDATE comprobantes SET estado=?, codigo=?, mensaje=? WHERE id=?",
                    (estado, r.codigo, mensaje, id_))
    return {"estado": estado, "codigo": r.codigo, "mensaje": mensaje}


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
