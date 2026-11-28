"""Representación impresa personalizada con los colores de la marca.
Plantillas: 'moderna' (A4) y 'ticket' (80 mm)."""
import os

from reportlab.graphics import renderPDF
from reportlab.graphics.barcode.qr import QrCodeWidget
from reportlab.graphics.shapes import Drawing
from reportlab.lib.colors import Color, HexColor, white
from reportlab.lib.pagesizes import A4
from reportlab.lib.units import mm
from reportlab.lib.utils import ImageReader, simpleSplit
from reportlab.pdfgen import canvas

TIPOS = {"01": "FACTURA ELECTRÓNICA", "03": "BOLETA DE VENTA ELECTRÓNICA"}
TIPOS_CORTO = {"01": "FACTURA", "03": "BOLETA DE VENTA"}
TIPOS_DOC = {"6": "RUC", "1": "DNI", "4": "C.E.", "7": "PASAPORTE", "-": "DOC."}
MESES = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto",
         "septiembre", "octubre", "noviembre", "diciembre"]
TEXTO = HexColor("#1F2330")
GRIS = HexColor("#6B7280")
LINEA = HexColor("#E5E7EB")


def _color(hexstr, defecto):
    try:
        return HexColor(hexstr or defecto)
    except Exception:
        return HexColor(defecto)


def _alpha(c, a):
    return Color(c.red, c.green, c.blue, alpha=a)


def _qr(c, data, x, y, size):
    w = QrCodeWidget(data, barLevel="M")
    b = w.getBounds()
    d = Drawing(size, size, transform=[size / (b[2] - b[0]), 0, 0, size / (b[3] - b[1]), 0, 0])
    d.add(w)
    renderPDF.draw(d, c, x, y)


def _lineas(txt, fuente, tam, ancho):
    return simpleSplit(str(txt), fuente, tam, ancho) or [""]


def _escribir(c, txt, x, y, ancho, fuente="Helvetica", tam=8.5, inter=11, centro=False):
    for linea in _lineas(txt, fuente, tam, ancho):
        c.setFont(fuente, tam)
        if centro:
            c.drawCentredString(x, y, linea)
        else:
            c.drawString(x, y, linea)
        y -= inter
    return y


def _logo(path):
    """Carga el logo recortando los bordes transparentes o blancos sobrantes."""
    if not (path and os.path.exists(path)):
        return None
    try:
        from PIL import Image, ImageChops
        im = Image.open(path).convert("RGBA")
        caja = im.getchannel("A").getbbox()
        if caja and caja != (0, 0) + im.size:
            im = im.crop(caja)
        else:
            fondo = Image.new("RGB", im.size, (255, 255, 255))
            caja = ImageChops.difference(im.convert("RGB"), fondo).getbbox()
            if caja:
                im = im.crop(caja)
        return ImageReader(im)
    except Exception:
        return None


def _datos_qr(emisor, comp, calc, hash_):
    cli = comp["cliente"]
    return "|".join([emisor["ruc"], comp["tipo"], comp["serie"], str(int(comp["numero"])),
                     f"{calc['igv']:.2f}", f"{calc['total']:.2f}", comp["fecha"],
                     cli.get("tipo_doc", "-"), cli.get("num_doc") or "-", hash_ or ""]) + "|"


def _fecha(f):
    y, m, d = f.split("-")
    return f"{int(d)} de {MESES[int(m) - 1]} de {y}"


def _cant(x):
    return f"{x.normalize():f}"


def _marca_borrador(c, W, H, tam=90):
    c.saveState()
    c.setFillColor(_alpha(HexColor("#EF4444"), 0.10))
    c.setFont("Helvetica-Bold", tam)
    c.translate(W / 2, H / 2)
    c.rotate(35)
    c.drawCentredString(0, 0, "BORRADOR")
    c.restoreState()


# =====================================================================
#                          PLANTILLA MODERNA (A4)
# =====================================================================
def _a4(ruta, emisor, comp, calc, leyenda, hash_, borrador):
    W, H = A4
    M = 34
    prim = _color(emisor.get("color_primario"), "#6C2BD9")
    acen = _color(emisor.get("color_acento"), emisor.get("color_primario") or "#6C2BD9")
    suave = _color(emisor.get("color_secundario"), "#F3EEFC")
    osc = _color(emisor.get("color_oscuro"), "#2A1460")
    cli = comp["cliente"]
    sim = "S/" if comp.get("moneda", "PEN") == "PEN" else "US$"
    numero = f"{comp['serie']}-{int(comp['numero']):08d}"
    c = canvas.Canvas(ruta, pagesize=A4)
    c.setTitle(f"{TIPOS[comp['tipo']]} {numero}")
    c.setAuthor(emisor.get("nombre_comercial") or emisor["razon_social"])

    # ---------- Cabecera de color ----------
    HB = 150
    c.setFillColor(prim)
    c.rect(0, H - HB, W, HB, stroke=0, fill=1)
    # detalle geométrico sutil
    c.setFillColor(_alpha(white, 0.06))
    c.circle(W - 40, H + 10, 150, stroke=0, fill=1)
    c.circle(W - 210, H - HB - 20, 60, stroke=0, fill=1)
    c.setFillColor(acen)
    c.rect(0, H - HB - 4, W, 4, stroke=0, fill=1)

    x = M
    img = _logo(emisor.get("logo"))
    if img:
        iw, ih = img.getSize()
        caja = 78
        esc = min((caja - 16) / iw, (caja - 16) / ih)
        lw, lh = iw * esc, ih * esc
        if iw / ih > 1.6:   # logo horizontal: caja más ancha
            caja_w = min(150, lw + 16 + (caja - 16) * (iw / ih - 1))
            esc = min((caja_w - 16) / iw, (caja - 16) / ih)
            lw, lh = iw * esc, ih * esc
        else:
            caja_w = caja
        cy = H - 34 - caja
        c.setFillColor(white)
        c.roundRect(M, cy, caja_w, caja, 12, stroke=0, fill=1)
        c.drawImage(img, M + (caja_w - lw) / 2, cy + (caja - lh) / 2, lw, lh, mask="auto")
        x = M + caja_w + 16

    ancho_txt = W - M - 205 - x
    c.setFillColor(white)
    nombre = emisor.get("nombre_comercial") or emisor["razon_social"]
    c.setFont("Helvetica-Bold", 20)
    c.drawString(x, H - 52, nombre[:28])
    y = H - 68
    c.setFillColor(_alpha(white, 0.92))
    if emisor.get("nombre_comercial"):
        y = _escribir(c, emisor["razon_social"], x, y, ancho_txt, "Helvetica-Bold", 8.5, 11)
    if emisor.get("direccion"):
        y = _escribir(c, emisor["direccion"], x, y, ancho_txt, tam=8, inter=10.5)
    for dato in (emisor.get("telefono"), emisor.get("email"), emisor.get("web")):
        if dato:
            y = _escribir(c, dato, x, y, ancho_txt, tam=8, inter=10.5)

    # Tarjeta blanca: RUC / tipo / número
    bw, bh = 190, 96
    bx, by = W - M - bw, H - 30 - bh
    c.setFillColor(_alpha(osc, 0.25))
    c.roundRect(bx + 2, by - 3, bw, bh, 12, stroke=0, fill=1)
    c.setFillColor(white)
    c.roundRect(bx, by, bw, bh, 12, stroke=0, fill=1)
    c.setFillColor(GRIS)
    c.setFont("Helvetica", 8)
    c.drawCentredString(bx + bw / 2, by + bh - 18, "R.U.C.")
    c.setFillColor(TEXTO)
    c.setFont("Helvetica-Bold", 13)
    c.drawCentredString(bx + bw / 2, by + bh - 33, emisor["ruc"])
    c.setFillColor(prim)
    c.setFont("Helvetica-Bold", 9 if comp["tipo"] == "03" else 10.5)
    c.drawCentredString(bx + bw / 2, by + 38, TIPOS[comp["tipo"]])
    c.setFillColor(suave)
    c.roundRect(bx + 14, by + 9, bw - 28, 22, 6, stroke=0, fill=1)
    c.setFillColor(osc)
    c.setFont("Helvetica-Bold", 13)
    c.drawCentredString(bx + bw / 2, by + 15.5, numero)

    # ---------- Tarjetas de cliente y detalle ----------
    top = H - HB - 24
    ch = 74
    cw1 = (W - 2 * M) * 0.62
    cw2 = (W - 2 * M) - cw1 - 12
    for (cx, cw, titulo) in ((M, cw1, "CLIENTE"), (M + cw1 + 12, cw2, "DETALLE")):
        c.setFillColor(suave)
        c.roundRect(cx, top - ch, cw, ch, 10, stroke=0, fill=1)
        c.setFillColor(prim)
        c.rect(cx, top - ch + 10, 3, ch - 20, stroke=0, fill=1)
        c.setFont("Helvetica-Bold", 7.5)
        c.drawString(cx + 14, top - 16, titulo)
    c.setFillColor(TEXTO)
    c.setFont("Helvetica-Bold", 10.5)
    c.drawString(M + 14, top - 32, (cli.get("nombre") or "CLIENTES VARIOS")[:62])
    c.setFont("Helvetica", 8.5)
    c.setFillColor(GRIS)
    c.drawString(M + 14, top - 46, f"{TIPOS_DOC.get(cli.get('tipo_doc', '-'), 'DOC.')}: {cli.get('num_doc') or '-'}")
    if cli.get("direccion"):
        c.drawString(M + 14, top - 59, str(cli["direccion"])[:85])
    dx = M + cw1 + 26
    for i, (k, v) in enumerate((("Fecha", _fecha(comp["fecha"])),
                                ("Moneda", "Soles (PEN)" if sim == "S/" else "Dólares (USD)"),
                                ("Pago", "Contado"))):
        yy = top - 32 - i * 13
        c.setFont("Helvetica", 8.5)
        c.setFillColor(GRIS)
        c.drawString(dx, yy, k)
        c.setFillColor(TEXTO)
        c.setFont("Helvetica-Bold", 8.5)
        c.drawRightString(M + cw1 + 12 + cw2 - 14, yy, v)

    # ---------- Tabla ----------
    y = top - ch - 30
    cols = [("#", M + 4, "l"), ("DESCRIPCIÓN", M + 24, "l"), ("CANT.", M + 330, "r"),
            ("P. UNIT.", M + 395, "r"), ("IGV", M + 450, "r"), ("IMPORTE", W - M - 4, "r")]
    c.setFont("Helvetica-Bold", 7.5)
    c.setFillColor(prim)
    for t, cx, al in cols:
        (c.drawString if al == "l" else c.drawRightString)(cx, y, t)
    c.setStrokeColor(prim)
    c.setLineWidth(1.5)
    c.line(M, y - 7, W - M, y - 7)
    y -= 24
    for ln in calc["lineas"]:
        dl = _lineas(ln["descripcion"], "Helvetica", 9, 270)
        alto = len(dl) * 11.5 + 10
        if y - alto < 210:
            c.showPage()
            y = H - M - 10
        c.setFillColor(GRIS)
        c.setFont("Helvetica", 8.5)
        c.drawString(M + 4, y, str(ln["n"]))
        c.setFillColor(TEXTO)
        yy = y
        for i, t in enumerate(dl):
            c.setFont("Helvetica-Bold" if i == 0 and len(dl) == 1 else "Helvetica", 9)
            c.drawString(M + 24, yy, t)
            yy -= 11.5
        c.setFont("Helvetica", 9)
        c.drawRightString(M + 330, y, _cant(ln["cantidad"]))
        c.drawRightString(M + 395, y, f"{ln['precio']:,.2f}")
        c.setFillColor(GRIS)
        c.drawRightString(M + 450, y, f"{ln['igv']:,.2f}" if ln["afectacion"] == "10"
                          else ("EXO." if ln["afectacion"] == "20" else "INA."))
        c.setFillColor(TEXTO)
        c.setFont("Helvetica-Bold", 9)
        c.drawRightString(W - M - 4, y, f"{ln['importe']:,.2f}")
        y -= alto
        c.setStrokeColor(LINEA)
        c.setLineWidth(0.6)
        c.line(M, y + 8, W - M, y + 8)

    # ---------- Totales ----------
    y -= 8
    filas = [("Op. gravadas", calc["gravado"])]
    if calc["exonerado"] > 0:
        filas.append(("Op. exoneradas", calc["exonerado"]))
    if calc["inafecto"] > 0:
        filas.append(("Op. inafectas", calc["inafecto"]))
    filas.append(("IGV 18%", calc["igv"]))
    tw = 210
    tx = W - M - tw
    th = len(filas) * 15 + 50
    c.setFillColor(suave)
    c.roundRect(tx, y - th, tw, th, 10, stroke=0, fill=1)
    yy = y - 18
    for k, v in filas:
        c.setFont("Helvetica", 9)
        c.setFillColor(GRIS)
        c.drawString(tx + 14, yy, k)
        c.setFillColor(TEXTO)
        c.drawRightString(W - M - 14, yy, f"{sim} {v:,.2f}")
        yy -= 15
    c.setFillColor(prim)
    c.roundRect(tx + 6, y - th + 6, tw - 12, 30, 8, stroke=0, fill=1)
    c.setFillColor(white)
    c.setFont("Helvetica-Bold", 10)
    c.drawString(tx + 18, y - th + 17, "TOTAL")
    c.setFont("Helvetica-Bold", 14)
    c.drawRightString(W - M - 18, y - th + 16, f"{sim} {calc['total']:,.2f}")
    # monto en letras a la izquierda
    c.setFillColor(GRIS)
    c.setFont("Helvetica-Bold", 7.5)
    c.drawString(M, y - 18, "IMPORTE EN LETRAS")
    c.setFillColor(TEXTO)
    _escribir(c, leyenda.replace("SON: ", ""), M, y - 32, tx - M - 20, "Helvetica-Bold", 9, 12)

    # ---------- Pie ----------
    PH = 112
    c.setFillColor(osc)
    c.rect(0, 0, W, PH, stroke=0, fill=1)
    c.setFillColor(acen)
    c.rect(0, PH, W, 3, stroke=0, fill=1)
    c.setFillColor(white)
    c.roundRect(M, 16, 80, 80, 8, stroke=0, fill=1)
    _qr(c, _datos_qr(emisor, comp, calc, hash_), M + 4, 20, 72)
    tx = M + 96
    ty = 82
    c.setFillColor(white)
    nombre_tipo = "Factura Electrónica" if comp["tipo"] == "01" else "Boleta de Venta Electrónica"
    ty = _escribir(c, f"Representación impresa de la {nombre_tipo}", tx, ty, W - tx - M, "Helvetica-Bold", 9, 12)
    c.setFillColor(_alpha(white, 0.75))
    ty = _escribir(c, "Puede verificar este comprobante en www.sunat.gob.pe", tx, ty, W - tx - M, tam=8, inter=10.5)
    if hash_:
        ty = _escribir(c, f"Hash: {hash_}", tx, ty, W - tx - M, tam=7.5, inter=10.5)
    if emisor.get("pie"):
        c.setFillColor(acen if acen != prim else white)
        _escribir(c, emisor["pie"], tx, ty - 6, W - tx - M, "Helvetica-Bold", 9.5, 12)

    if borrador:
        _marca_borrador(c, W, H)
    c.save()


# =====================================================================
#                          PLANTILLA TICKET (80 mm)
# =====================================================================
def _ticket(ruta, emisor, comp, calc, leyenda, hash_, borrador):
    W = 80 * mm
    M = 10
    A = W - 2 * M
    prim = _color(emisor.get("color_primario"), "#6C2BD9")
    cli = comp["cliente"]
    sim = "S/" if comp.get("moneda", "PEN") == "PEN" else "US$"
    img = _logo(emisor.get("logo"))

    def dibujar(c, H):
        y = H - 12
        if img:
            iw, ih = img.getSize()
            lw = min(A * 0.55, 46 * iw / ih)
            lh = lw * ih / iw
            c.drawImage(img, (W - lw) / 2, y - lh, lw, lh, mask="auto")
            y -= lh + 14
        c.setFillColor(prim)
        y = _escribir(c, emisor.get("nombre_comercial") or emisor["razon_social"], W / 2, y, A,
                      "Helvetica-Bold", 11, 13, True)
        c.setFillColor(TEXTO)
        if emisor.get("nombre_comercial"):
            y = _escribir(c, emisor["razon_social"], W / 2, y, A, "Helvetica", 7, 9, True)
        y = _escribir(c, f"RUC {emisor['ruc']}", W / 2, y, A, "Helvetica-Bold", 7.5, 9.5, True)
        if emisor.get("direccion"):
            y = _escribir(c, emisor["direccion"], W / 2, y, A, "Helvetica", 7, 9, True)
        contacto = " · ".join(v for v in (emisor.get("telefono"), emisor.get("web")) if v)
        if contacto:
            y = _escribir(c, contacto, W / 2, y, A, "Helvetica", 7, 9, True)
        y -= 4
        c.setFillColor(prim)
        c.roundRect(M, y - 26, A, 28, 5, stroke=0, fill=1)
        c.setFillColor(white)
        c.setFont("Helvetica-Bold", 7.5)
        c.drawCentredString(W / 2, y - 9, TIPOS[comp["tipo"]])
        c.setFont("Helvetica-Bold", 9.5)
        c.drawCentredString(W / 2, y - 20, f"{comp['serie']}-{int(comp['numero']):08d}")
        y -= 38
        c.setFillColor(TEXTO)
        for k, v in (("Fecha", "/".join(comp["fecha"].split("-")[::-1])),
                     ("Cliente", cli.get("nombre") or "CLIENTES VARIOS"),
                     (TIPOS_DOC.get(cli.get("tipo_doc", "-"), "DOC."), cli.get("num_doc") or "-")):
            c.setFont("Helvetica-Bold", 7)
            c.drawString(M, y, k + ":")
            y = _escribir(c, v, M + 34, y, A - 34, "Helvetica", 7, 9)
        y -= 2
        c.setStrokeColor(prim)
        c.setLineWidth(1)
        c.line(M, y, W - M, y)
        y -= 11
        for ln in calc["lineas"]:
            c.setFillColor(TEXTO)
            y = _escribir(c, ln["descripcion"], M, y, A, "Helvetica-Bold", 7.5, 9)
            c.setFont("Helvetica", 7)
            c.setFillColor(GRIS)
            c.drawString(M, y, f"{_cant(ln['cantidad'])} x {ln['precio']:,.2f}")
            c.setFillColor(TEXTO)
            c.drawRightString(W - M, y, f"{ln['importe']:,.2f}")
            y -= 12
        c.setStrokeColor(LINEA)
        c.line(M, y + 4, W - M, y + 4)
        y -= 6
        filas = [("Op. gravadas", calc["gravado"])]
        if calc["exonerado"] > 0:
            filas.append(("Op. exoneradas", calc["exonerado"]))
        if calc["inafecto"] > 0:
            filas.append(("Op. inafectas", calc["inafecto"]))
        filas.append(("IGV 18%", calc["igv"]))
        for k, v in filas:
            c.setFont("Helvetica", 7.5)
            c.drawString(M, y, k)
            c.drawRightString(W - M, y, f"{sim} {v:,.2f}")
            y -= 10
        c.setFillColor(prim)
        c.setFont("Helvetica-Bold", 11)
        c.drawString(M, y - 4, "TOTAL")
        c.drawRightString(W - M, y - 4, f"{sim} {calc['total']:,.2f}")
        y -= 18
        c.setFillColor(TEXTO)
        y = _escribir(c, leyenda, M, y, A, "Helvetica", 6.5, 8)
        y -= 4
        q = 88
        _qr(c, _datos_qr(emisor, comp, calc, hash_), (W - q) / 2, y - q, q)
        y -= q + 8
        nombre_tipo = "Factura Electrónica" if comp["tipo"] == "01" else "Boleta de Venta Electrónica"
        y = _escribir(c, f"Representación impresa de la {nombre_tipo}. Consulte en www.sunat.gob.pe",
                      W / 2, y, A, "Helvetica", 6.5, 8, True)
        if hash_:
            c.setFillColor(GRIS)
            y = _escribir(c, f"Hash: {hash_}", W / 2, y, A, "Helvetica", 6, 7.5, True)
        if emisor.get("pie"):
            c.setFillColor(prim)
            y = _escribir(c, emisor["pie"], W / 2, y - 4, A, "Helvetica-Bold", 7.5, 9, True)
        return y

    # 1ª pasada para medir el alto, 2ª para dibujar
    import io
    medida = canvas.Canvas(io.BytesIO(), pagesize=(W, 3000))
    alto = 3000 - dibujar(medida, 3000) + 14
    c = canvas.Canvas(ruta, pagesize=(W, alto))
    c.setTitle(f"{TIPOS_CORTO[comp['tipo']]} {comp['serie']}-{comp['numero']}")
    dibujar(c, alto)
    if borrador:
        _marca_borrador(c, W, alto, 32)
    c.save()


def generar_pdf(ruta, emisor, comp, calc, leyenda, hash_=None, borrador=False):
    if emisor.get("plantilla") == "ticket":
        _ticket(ruta, emisor, comp, calc, leyenda, hash_, borrador)
    else:
        _a4(ruta, emisor, comp, calc, leyenda, hash_, borrador)
    return ruta
