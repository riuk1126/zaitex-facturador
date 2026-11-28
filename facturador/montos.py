"""Cálculo de montos (IGV) y monto en letras para comprobantes SUNAT."""
from decimal import Decimal, ROUND_HALF_UP

IGV_TASA = Decimal("0.18")

# Afectación del IGV (Catálogo 07 SUNAT) -> datos del tributo (Catálogo 05)
AFECTACIONES = {
    "10": {"nombre": "Gravado", "tributo": "1000", "tnombre": "IGV", "tcodigo": "VAT"},
    "20": {"nombre": "Exonerado", "tributo": "9997", "tnombre": "EXO", "tcodigo": "VAT"},
    "30": {"nombre": "Inafecto", "tributo": "9998", "tnombre": "INA", "tcodigo": "FRE"},
}


def r2(x):
    return Decimal(x).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def calcular(items):
    """items: lista de dicts con descripcion, cantidad, precio (precio unitario
    FINAL, con IGV incluido si es gravado), afectacion ('10','20','30'), unidad.
    Devuelve dict con líneas calculadas y totales."""
    lineas = []
    tot = {"10": Decimal("0"), "20": Decimal("0"), "30": Decimal("0")}
    igv_total = Decimal("0")
    for i, it in enumerate(items, start=1):
        cant = Decimal(str(it["cantidad"]))
        precio = Decimal(str(it["precio"]))
        afe = it.get("afectacion", "10")
        if afe == "10":
            valor_unit = precio / (1 + IGV_TASA)
        else:
            valor_unit = precio
        valor_venta = r2(cant * valor_unit)
        # El IGV se obtiene por diferencia para que el importe sea exactamente
        # cantidad x precio (lo que el cliente ve y paga).
        igv = (r2(cant * precio) - valor_venta) if afe == "10" else Decimal("0.00")
        lineas.append({
            "n": i,
            "codigo": it.get("codigo", "") or f"P{i:03d}",
            "descripcion": it["descripcion"],
            "unidad": it.get("unidad", "NIU"),
            "cantidad": cant,
            "precio": r2(precio),
            "valor_unit": valor_unit.quantize(Decimal("0.0000000001")),
            "valor_venta": valor_venta,
            "igv": igv,
            "afectacion": afe,
            "importe": valor_venta + igv,
        })
        tot[afe] += valor_venta
        igv_total += igv
    valor = tot["10"] + tot["20"] + tot["30"]
    total = valor + igv_total
    return {
        "lineas": lineas,
        "gravado": r2(tot["10"]),
        "exonerado": r2(tot["20"]),
        "inafecto": r2(tot["30"]),
        "igv": r2(igv_total),
        "valor": r2(valor),
        "total": r2(total),
    }


# ---------------- Monto en letras ----------------
_UNI = ["", "UNO", "DOS", "TRES", "CUATRO", "CINCO", "SEIS", "SIETE", "OCHO", "NUEVE",
        "DIEZ", "ONCE", "DOCE", "TRECE", "CATORCE", "QUINCE", "DIECISEIS", "DIECISIETE",
        "DIECIOCHO", "DIECINUEVE", "VEINTE", "VEINTIUNO", "VEINTIDOS", "VEINTITRES",
        "VEINTICUATRO", "VEINTICINCO", "VEINTISEIS", "VEINTISIETE", "VEINTIOCHO", "VEINTINUEVE"]
_DEC = ["", "", "", "TREINTA", "CUARENTA", "CINCUENTA", "SESENTA", "SETENTA", "OCHENTA", "NOVENTA"]
_CEN = ["", "CIENTO", "DOSCIENTOS", "TRESCIENTOS", "CUATROCIENTOS", "QUINIENTOS",
        "SEISCIENTOS", "SETECIENTOS", "OCHOCIENTOS", "NOVECIENTOS"]


def _menor_mil(n):
    if n == 0:
        return ""
    if n == 100:
        return "CIEN"
    c, resto = divmod(n, 100)
    partes = [_CEN[c]] if c else []
    if resto < 30:
        if resto:
            partes.append(_UNI[resto])
    else:
        d, u = divmod(resto, 10)
        partes.append(_DEC[d] + (" Y " + _UNI[u] if u else ""))
    return " ".join(partes)


def _entero_a_letras(n):
    if n == 0:
        return "CERO"
    millones, resto = divmod(n, 1_000_000)
    miles, unidades = divmod(resto, 1000)
    partes = []
    if millones:
        partes.append("UN MILLON" if millones == 1 else _entero_a_letras(millones) + " MILLONES")
    if miles:
        partes.append("MIL" if miles == 1 else _menor_mil(miles) + " MIL")
    if unidades:
        partes.append(_menor_mil(unidades))
    texto = " ".join(partes)
    # "VEINTIUNO MIL" -> "VEINTIUN MIL", "UNO MIL" no ocurre
    return texto.replace("UNO MIL", "UN MIL").replace("UNO MILLONES", "UN MILLONES")


def monto_en_letras(total, moneda="PEN"):
    total = r2(total)
    entero = int(total)
    cent = int((total - entero) * 100)
    nombre = "SOLES" if moneda == "PEN" else "DOLARES AMERICANOS"
    return f"SON: {_entero_a_letras(entero)} CON {cent:02d}/100 {nombre}"
