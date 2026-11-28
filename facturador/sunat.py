"""Envío de comprobantes al servicio web de la SUNAT (sendBill) y lectura del CDR."""
import base64
import io
import zipfile
from xml.sax.saxutils import escape

import requests
from lxml import etree

ENDPOINTS = {
    "beta": "https://e-beta.sunat.gob.pe/ol-ti-itcpfegem-beta/billService",
    "produccion": "https://e-factura.sunat.gob.pe/ol-ti-itcpfegem/billService",
}


class RespuestaSunat:
    def __init__(self, ok, codigo, descripcion, cdr_zip=None, observaciones=None):
        self.ok = ok              # True si fue ACEPTADO (código 0 u observado >= 4000)
        self.codigo = codigo
        self.descripcion = descripcion
        self.cdr_zip = cdr_zip    # bytes del zip R-*.zip
        self.observaciones = observaciones or []

    def __repr__(self):
        return f"<RespuestaSunat ok={self.ok} codigo={self.codigo} {self.descripcion!r}>"


def nombre_archivo(ruc, tipo, serie, numero):
    return f"{ruc}-{tipo}-{serie}-{int(numero)}"


def comprimir(nombre, xml_bytes):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr(nombre + ".xml", xml_bytes)
    return buf.getvalue()


def _sobre(usuario, clave, nombre_zip, contenido_b64):
    return f"""<?xml version="1.0" encoding="UTF-8"?>
<soapenv:Envelope xmlns:soapenv="http://schemas.xmlsoap.org/soap/envelope/" xmlns:ser="http://service.sunat.gob.pe" xmlns:wsse="http://docs.oasis-open.org/wss/2004/01/oasis-200401-wss-wssecurity-secext-1.0.xsd">
<soapenv:Header><wsse:Security><wsse:UsernameToken>
<wsse:Username>{escape(usuario)}</wsse:Username><wsse:Password>{escape(clave)}</wsse:Password>
</wsse:UsernameToken></wsse:Security></soapenv:Header>
<soapenv:Body><ser:sendBill><fileName>{nombre_zip}</fileName><contentFile>{contenido_b64}</contentFile></ser:sendBill></soapenv:Body>
</soapenv:Envelope>"""


def leer_cdr(cdr_zip):
    with zipfile.ZipFile(io.BytesIO(cdr_zip)) as z:
        xml_name = [n for n in z.namelist() if n.lower().endswith(".xml")][0]
        cdr = etree.fromstring(z.read(xml_name))
    cbc = "urn:oasis:names:specification:ubl:schema:xsd:CommonBasicComponents-2"
    codigo = cdr.findtext(".//{%s}ResponseCode" % cbc) or ""
    desc = cdr.findtext(".//{%s}Description" % cbc) or ""
    notas = [n.text for n in cdr.findall("{%s}Note" % cbc) if n.text]
    return codigo, desc, notas


def enviar(entorno, ruc, usuario_sol, clave_sol, nombre, xml_bytes, timeout=60):
    """usuario_sol: usuario secundario SOL (sin el RUC). En beta: MODDATOS / moddatos."""
    zip_bytes = comprimir(nombre, xml_bytes)
    sobre = _sobre(ruc + usuario_sol, clave_sol, nombre + ".zip",
                   base64.b64encode(zip_bytes).decode())
    try:
        r = requests.post(ENDPOINTS[entorno], data=sobre.encode("utf-8"), timeout=timeout,
                          headers={"Content-Type": "text/xml; charset=utf-8",
                                   "SOAPAction": "urn:sendBill"})
    except requests.RequestException as e:
        return RespuestaSunat(False, "RED", "No se pudo conectar con la SUNAT. Revisa tu conexión a internet; el comprobante quedó guardado para reenviarlo.")

    try:
        resp = etree.fromstring(r.content)
    except etree.XMLSyntaxError:
        return RespuestaSunat(False, str(r.status_code), r.text[:500])

    fault = resp.find(".//{http://schemas.xmlsoap.org/soap/envelope/}Fault")
    if fault is not None:
        code = (fault.findtext("faultcode") or "").split(".")[-1].split(":")[-1]
        msg = fault.findtext("faultstring") or ""
        return RespuestaSunat(False, code, msg)

    app = resp.find(".//applicationResponse")
    if app is None:
        return RespuestaSunat(False, str(r.status_code), "Respuesta inesperada de la SUNAT")
    cdr_zip = base64.b64decode(app.text)
    codigo, desc, notas = leer_cdr(cdr_zip)
    try:
        n = int(codigo)
    except ValueError:
        n = -1
    ok = n == 0 or n >= 4000
    return RespuestaSunat(ok, codigo, desc, cdr_zip, notas)


# ---------------- Consulta de constancia (CDR) ----------------
CONSULTA_CDR = "https://e-factura.sunat.gob.pe/ol-it-wsconscpegem/billConsultService"


def consultar_cdr(ruc, usuario_sol, clave_sol, tipo, serie, numero, timeout=40):
    """Pregunta a la SUNAT (solo producción) si el comprobante ya tiene constancia.
    Devuelve RespuestaSunat; ok=None si no se pudo saber."""
    sobre = f"""<?xml version="1.0" encoding="UTF-8"?>
<soapenv:Envelope xmlns:soapenv="http://schemas.xmlsoap.org/soap/envelope/" xmlns:ser="http://service.sunat.gob.pe" xmlns:wsse="http://docs.oasis-open.org/wss/2004/01/oasis-200401-wss-wssecurity-secext-1.0.xsd">
<soapenv:Header><wsse:Security><wsse:UsernameToken>
<wsse:Username>{escape(ruc + usuario_sol)}</wsse:Username><wsse:Password>{escape(clave_sol)}</wsse:Password>
</wsse:UsernameToken></wsse:Security></soapenv:Header>
<soapenv:Body><ser:getStatusCdr><rucComprobante>{ruc}</rucComprobante><tipoComprobante>{tipo}</tipoComprobante>
<serieComprobante>{serie}</serieComprobante><numeroComprobante>{int(numero)}</numeroComprobante></ser:getStatusCdr></soapenv:Body>
</soapenv:Envelope>"""
    try:
        r = requests.post(CONSULTA_CDR, data=sobre.encode("utf-8"), timeout=timeout,
                          headers={"Content-Type": "text/xml; charset=utf-8", "SOAPAction": "urn:getStatusCdr"})
        resp = etree.fromstring(r.content)
    except Exception as e:
        return RespuestaSunat(None, "RED", f"No se pudo consultar a la SUNAT: {e}")
    fault = resp.find(".//{http://schemas.xmlsoap.org/soap/envelope/}Fault")
    if fault is not None:
        return RespuestaSunat(None, "CONSULTA", fault.findtext("faultstring") or "")
    contenido = resp.findtext(".//content")
    codigo_estado = resp.findtext(".//statusCode") or ""
    mensaje = resp.findtext(".//statusMessage") or ""
    if contenido:
        cdr_zip = base64.b64decode(contenido)
        codigo, desc, notas = leer_cdr(cdr_zip)
        try:
            n = int(codigo)
        except ValueError:
            n = -1
        return RespuestaSunat(n == 0 or n >= 4000, codigo, desc, cdr_zip, notas)
    # 0011: el comprobante no existe en la SUNAT -> hay que enviarlo
    return RespuestaSunat(None, "NOEXISTE" if codigo_estado == "0011" else codigo_estado, mensaje)
