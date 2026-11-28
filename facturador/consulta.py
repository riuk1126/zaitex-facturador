"""Consulta de RUC (SUNAT) y DNI (RENIEC) mediante un servicio externo con token."""
import requests

PROVEEDORES = {
    "decolecta": {
        "nombre": "Decolecta",
        "ruc": "https://api.decolecta.com/v1/sunat/ruc?numero={n}",
        "dni": "https://api.decolecta.com/v1/reniec/dni?numero={n}",
    },
    "apiinti": {
        "nombre": "apiinti.dev",
        "ruc": "https://app.apiinti.dev/api/v1/ruc/{n}",
        "dni": "https://app.apiinti.dev/api/v1/dni/{n}",
    },
}


class ErrorConsulta(Exception):
    pass


def ruc_valido(ruc):
    if not (ruc.isdigit() and len(ruc) == 11 and ruc[:2] in ("10", "15", "16", "17", "20")):
        return False
    factores = [5, 4, 3, 2, 7, 6, 5, 4, 3, 2]
    suma = sum(int(d) * f for d, f in zip(ruc[:10], factores))
    resto = 11 - suma % 11
    digito = 0 if resto == 10 else 1 if resto == 11 else resto
    return digito == int(ruc[10])


def _buscar(d, *claves):
    """Devuelve el primer valor no vacío entre varias claves posibles (también anidadas en 'data')."""
    fuentes = [d]
    if isinstance(d.get("data"), dict):
        fuentes.insert(0, d["data"])
    for f in fuentes:
        for k in claves:
            v = f.get(k)
            if isinstance(v, str) and v.strip() and v.strip() not in ("-", "--"):
                return v.strip()
    return ""


def _normalizar_ruc(d):
    nombre = _buscar(d, "razon_social", "razonSocial", "nombre_o_razon_social", "nombre", "name")
    direccion = _buscar(d, "direccion", "direccionCompleta", "direccion_completa", "domicilio_fiscal",
                        "domicilioFiscal", "address")
    direccion = " ".join(direccion.split())
    partes = [_buscar(d, "distrito"), _buscar(d, "provincia"), _buscar(d, "departamento")]
    partes = [p for p in partes if p]
    if direccion and partes and partes[0] not in direccion:
        direccion = f"{direccion}, {' - '.join(partes)}"
    return {
        "nombre": nombre,
        "direccion": direccion,
        "estado": _buscar(d, "estado", "estado_contribuyente", "estadoContribuyente").upper(),
        "condicion": _buscar(d, "condicion", "condicion_domicilio", "condicionDomicilio").upper(),
    }


def _normalizar_dni(d):
    nombre = _buscar(d, "full_name", "nombre_completo", "nombreCompleto", "nombre")
    if not nombre:
        nombres = _buscar(d, "first_name", "nombres", "names")
        ap1 = _buscar(d, "first_last_name", "apellido_paterno", "apellidoPaterno")
        ap2 = _buscar(d, "second_last_name", "apellido_materno", "apellidoMaterno")
        nombre = " ".join(p for p in (nombres, ap1, ap2) if p)
    else:
        # Decolecta devuelve "APELLIDOS NOMBRES": lo pasamos a "NOMBRES APELLIDOS"
        nombres = _buscar(d, "first_name", "nombres")
        ap1 = _buscar(d, "first_last_name", "apellido_paterno", "apellidoPaterno")
        ap2 = _buscar(d, "second_last_name", "apellido_materno", "apellidoMaterno")
        if nombres and ap1:
            nombre = " ".join(p for p in (nombres, ap1, ap2) if p)
    direccion = _buscar(d, "direccion", "direccion_completa", "domicilio")
    return {"nombre": nombre, "direccion": direccion, "estado": "", "condicion": ""}


def consultar(tipo_doc, numero, proveedor, token, timeout=12):
    """tipo_doc: '6' (RUC) o '1' (DNI). Devuelve dict con nombre, direccion, estado, condicion."""
    numero = (numero or "").strip()
    if tipo_doc == "6":
        if not ruc_valido(numero):
            raise ErrorConsulta("Ese RUC no es válido. Revisa los 11 números.")
        clave = "ruc"
    elif tipo_doc == "1":
        if not (numero.isdigit() and len(numero) == 8):
            raise ErrorConsulta("El DNI debe tener 8 números.")
        clave = "dni"
    else:
        raise ErrorConsulta("Solo se puede buscar por RUC o DNI.")
    if not token:
        raise ErrorConsulta("Falta la clave del servicio de consulta (Conexión SUNAT → Consulta de RUC y DNI).")
    p = PROVEEDORES.get(proveedor) or PROVEEDORES["decolecta"]
    try:
        r = requests.get(p[clave].format(n=numero), timeout=timeout,
                         headers={"Authorization": f"Bearer {token}", "Accept": "application/json"})
    except requests.RequestException:
        raise ErrorConsulta("Sin conexión con el servicio de consulta. Escribe los datos a mano.")
    if r.status_code in (401, 403):
        raise ErrorConsulta("La clave del servicio de consulta no es válida o venció.")
    if r.status_code in (402, 429):
        raise ErrorConsulta("Se acabaron las consultas del mes en tu plan. Escribe los datos a mano.")
    if r.status_code in (404, 422):
        raise ErrorConsulta("No se encontró ese número." if clave == "dni" else "No se encontró ese RUC en la SUNAT.")
    if r.status_code >= 400:
        raise ErrorConsulta(f"El servicio de consulta respondió con un error ({r.status_code}).")
    try:
        datos = r.json()
    except ValueError:
        raise ErrorConsulta("Respuesta inesperada del servicio de consulta.")
    if isinstance(datos, dict) and datos.get("success") is False:
        raise ErrorConsulta(datos.get("message") or "No se encontró ese número.")
    res = _normalizar_ruc(datos) if clave == "ruc" else _normalizar_dni(datos)
    if not res["nombre"]:
        raise ErrorConsulta("No se encontró ese número.")
    res["tipo_doc"], res["num_doc"] = tipo_doc, numero
    return res
