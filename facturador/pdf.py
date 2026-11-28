"""Representación impresa con el diseño de Zaitex.
Plantillas: 'moderna' (A4) y 'ticket' (80 mm)."""
import io
import os

from reportlab.graphics import renderPDF
from reportlab.graphics.barcode.qr import QrCodeWidget
from reportlab.graphics.shapes import Drawing
from reportlab.lib.colors import Color, HexColor, white
from reportlab.lib.pagesizes import A4
from reportlab.lib.units import mm
from reportlab.lib.utils import ImageReader, simpleSplit
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas

BASE = os.path.dirname(os.path.abspath(__file__))
LOGO_DEFECTO = os.path.join(BASE, "marca_zaitex", "logo.png")

TITULO = {"01": "FACTURA", "03": "BOLETA"}
SUBTITULO = {"01": "Factura electrónica", "03": "Boleta de venta electrónica"}
TIPOS_DOC = {"6": "RUC", "1": "DNI", "4": "C.E.", "7": "Pasaporte", "-": "Doc."}
MESES = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto",
         "septiembre", "octubre", "noviembre", "diciembre"]

# ---------------- Fuentes ----------------
F = {"r": "Helvetica", "m": "Helvetica-Bold", "b": "Helvetica-Bold", "l": "Helvetica"}


def _fuentes():
    carpeta = os.path.join(BASE, "fuentes")
    pares = {"r": "Poppins-Regular", "m": "Poppins-Medium", "b": "Poppins-Bold", "l": "Poppins-Light"}
    for clave, nombre in pares.items():
        ruta = os.path.join(carpeta, nombre + ".ttf")
        if os.path.exists(ruta):
            try:
                if nombre not in pdfmetrics.getRegisteredFontNames():
                    pdfmetrics.registerFont(TTFont(nombre, ruta))
                F[clave] = nombre
            except Exception:
                pass


_fuentes()


# ---------------- Utilidades ----------------
def _color(hexstr, defecto):
    try:
        return HexColor(hexstr or defecto)
    except Exception:
        return HexColor(defecto)


def _alpha(c, a):
    return Color(c.red, c.green, c.blue, alpha=a)


def _paleta(emisor):
    return {
        "azul": _color(emisor.get("color_primario"), "#1962EC"),
        "noche": _color(emisor.get("color_oscuro"), "#181935"),
        "oro": _color(emisor.get("color_acento"), "#DC9A00"),
        "fondo": _color(emisor.get("color_secundario"), "#F1F3F8"),
        "txt": HexColor("#22232E"),
        "gris": HexColor("#6E7280"),
        "linea": HexColor("#E3E5EC"),
    }


def _qr(c, data, x, y, size):
    w = QrCodeWidget(data, barLevel="M")
    w.barBorder = 0
    b = w.getBounds()
    d = Drawing(size, size, transform=[size / (b[2] - b[0]), 0, 0, size / (b[3] - b[1]), 0, 0])
    d.add(w)
    renderPDF.draw(d, c, x, y)


def _lineas(txt, fuente, tam, ancho):
    return simpleSplit(str(txt), fuente, tam, ancho) or [""]


def _txt(c, txt, x, y, ancho, fuente, tam, inter=None, color=None, centro=False, derecha=False):
    inter = inter or tam * 1.45
    if color is not None:
        c.setFillColor(color)
    for linea in _lineas(txt, fuente, tam, ancho):
        c.setFont(fuente, tam)
        if centro:
            c.drawCentredString(x, y, linea)
        elif derecha:
            c.drawRightString(x, y, linea)
        else:
            c.drawString(x, y, linea)
        y -= inter
    return y


def _logo(path):
    """Carga el logo recortando bordes transparentes o blancos sobrantes."""
    for ruta in (path, LOGO_DEFECTO):
        if not (ruta and os.path.exists(ruta)):
            continue
        try:
            from PIL import Image, ImageChops
            im = Image.open(ruta).convert("RGBA")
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
            continue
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


def _numero(comp):
    return f"{comp['serie']}-{int(comp['numero']):08d}"


def _sim(comp):
    return "S/" if comp.get("moneda", "PEN") == "PEN" else "US$"


def _marca_borrador(c, W, H, tam=90):
    c.saveState()
    c.setFillColor(_alpha(HexColor("#EF4444"), 0.10))
    c.setFont(F["b"], tam)
    c.translate(W / 2, H / 2)
    c.rotate(35)
    c.drawCentredString(0, 0, "BORRADOR")
    c.restoreState()


def _icono(c, tipo, x, y, s, fondo):
    """Iconito blanco sobre un cuadrado de color (x, y = esquina inferior izquierda)."""
    c.setFillColor(fondo)
    c.roundRect(x, y, s, s, 3.5, stroke=0, fill=1)
    c.setStrokeColor(white)
    c.setFillColor(white)
    c.setLineWidth(1)
    cx, cy = x + s / 2, y + s / 2
    u = s / 18
    if tipo == "correo":
        c.rect(cx - 5 * u, cy - 3.5 * u, 10 * u, 7 * u, stroke=1, fill=0)
        p = c.beginPath()
        p.moveTo(cx - 5 * u, cy + 3.5 * u)
        p.lineTo(cx, cy - 0.5 * u)
        p.lineTo(cx + 5 * u, cy + 3.5 * u)
        c.drawPath(p, stroke=1, fill=0)
    elif tipo == "ubicacion":
        c.circle(cx, cy + 1.5 * u, 3.6 * u, stroke=0, fill=1)
        p = c.beginPath()
        p.moveTo(cx - 3.2 * u, cy + 0.2 * u)
        p.lineTo(cx, cy - 5 * u)
        p.lineTo(cx + 3.2 * u, cy + 0.2 * u)
        p.close()
        c.drawPath(p, stroke=0, fill=1)
        c.setFillColor(fondo)
        c.circle(cx, cy + 1.5 * u, 1.4 * u, stroke=0, fill=1)
    elif tipo == "telefono":
        c.roundRect(cx - 3.2 * u, cy - 5 * u, 6.4 * u, 10 * u, 1.2 * u, stroke=1, fill=0)
        c.line(cx - 1 * u, cy - 3.5 * u, cx + 1 * u, cy - 3.5 * u)
    else:  # web
        c.circle(cx, cy, 5 * u, stroke=1, fill=0)
        c.ellipse(cx - 2.2 * u, cy - 5 * u, cx + 2.2 * u, cy + 5 * u, stroke=1, fill=0)
        c.line(cx - 5 * u, cy, cx + 5 * u, cy)


def _filas_totales(calc):
    filas = [("Op. gravadas", calc["gravado"])]
    if calc["exonerado"] > 0:
        filas.append(("Op. exoneradas", calc["exonerado"]))
    if calc["inafecto"] > 0:
        filas.append(("Op. inafectas", calc["inafecto"]))
    filas.append(("IGV (18%)", calc["igv"]))
    return filas


def _contactos(emisor):
    out = []
    if emisor.get("email"):
        out.append(("correo", "Correo", emisor["email"]))
    if emisor.get("telefono"):
        out.append(("telefono", "Teléfono", emisor["telefono"]))
    if emisor.get("web"):
        out.append(("web", "Web", emisor["web"]))
    if emisor.get("direccion"):
        out.append(("ubicacion", "Dirección", emisor["direccion"]))
    return out


# =====================================================================
#                                A4
# =====================================================================
def _logo_en_tarjeta(c, img, x, y, caja, radio=10):
    """Dibuja el logo sobre una tarjeta blanca (x, y = esquina inferior izquierda)."""
    c.setFillAlpha(1)
    c.setFillColor(white)
    c.roundRect(x, y, caja, caja, radio, stroke=0, fill=1)
    iw, ih = img.getSize()
    esc = min((caja - 14) / iw, (caja - 14) / ih)
    w, h = iw * esc, ih * esc
    c.drawImage(img, x + (caja - w) / 2, y + (caja - h) / 2, w, h, mask="auto")


def _corazon(c, cx, cy, s, color):
    c.setFillColor(color)
    r = s * 0.28
    c.circle(cx - r * 0.95, cy + r * 0.6, r, stroke=0, fill=1)
    c.circle(cx + r * 0.95, cy + r * 0.6, r, stroke=0, fill=1)
    p = c.beginPath()
    p.moveTo(cx - s * 0.52, cy + r * 0.35)
    p.lineTo(cx, cy - s * 0.48)
    p.lineTo(cx + s * 0.52, cy + r * 0.35)
    p.close()
    c.drawPath(p, stroke=0, fill=1)


def _titulo_espaciado(c, texto, x, y, fuente, tam, esp, color, derecha=None):
    c.setFillColor(color)
    t = c.beginText()
    t.setFont(fuente, tam)
    t.setCharSpace(esp)
    ancho = c.stringWidth(texto, fuente, tam) + esp * (len(texto) - 1)
    if derecha is not None:
        x = derecha - ancho
    t.setTextOrigin(x, y)
    t.textOut(texto)
    t.setCharSpace(0)
    c.drawText(t)
    return ancho


def _a4(ruta, emisor, comp, calc, leyenda, hash_, borrador):
    W, H = A4
    P = _paleta(emisor)
    cli = comp["cliente"]
    sim = _sim(comp)
    c = canvas.Canvas(ruta, pagesize=A4)
    c.setTitle(f"{SUBTITULO[comp['tipo']]} {_numero(comp)}")
    c.setAuthor(emisor.get("nombre_comercial") or emisor["razon_social"])
    img = _logo(emisor.get("logo"))

    SB = 168            # ancho de la franja lateral
    X0 = SB + 30        # inicio del contenido
    XR = W - 30         # margen derecho
    TX = 112            # donde empieza la tabla (dentro de la franja)
    T = lambda t: H - t  # noqa: E731

    def franja(primera):
        c.setFillColor(P["azul"])
        c.rect(0, 0, SB, H, stroke=0, fill=1)
        if not primera:
            return
        # logo y nombre
        if img:
            _logo_en_tarjeta(c, img, (SB - 74) / 2, T(112), 74, 14)
        c.setFillColor(white)
        nombre = emisor.get("nombre_comercial") or emisor["razon_social"]
        tam = 20
        while c.stringWidth(nombre, F["b"], tam) > SB - 30 and tam > 11:
            tam -= 1
        c.setFont(F["b"], tam)
        c.drawCentredString(SB / 2, T(140), nombre)
        if emisor.get("nombre_comercial"):
            _txt(c, emisor["razon_social"], SB / 2, T(156), SB - 30, F["r"], 7, 9.5,
                 _alpha(white, 0.85), True)
        # contactos abajo
        cy = 128
        for tipo, _, valor in _contactos(emisor)[:4]:
            c.setFillColor(P["noche"])
            c.circle(30, cy, 10.5, stroke=0, fill=1)
            _icono(c, tipo, 30 - 8.5, cy - 8.5, 17, P["noche"])
            lineas = _lineas(valor, F["r"], 7.8, SB - 58)[:3]
            yy = cy + 1 + (len(lineas) - 1) * 5
            for t in lineas:
                c.setFillColor(white)
                c.setFont(F["r"], 7.8)
                c.drawString(48, yy, t)
                yy -= 10
            cy -= 30 + max(0, len(lineas) - 2) * 6

    def pie_oscuro():
        c.setFillColor(P["noche"])
        c.rect(SB, 0, W - SB, 34, stroke=0, fill=1)
        texto = (emisor.get("pie") or "Gracias por su preferencia").upper()
        tam = 9
        while c.stringWidth(texto, F["m"], tam) > W - SB - 80 and tam > 6:
            tam -= 0.5
        ancho = c.stringWidth(texto, F["m"], tam)
        x = SB + (W - SB - ancho) / 2 + 9
        _corazon(c, x - 16, 15, 11, P["oro"])
        c.setFillColor(white)
        c.setFont(F["m"], tam)
        c.drawString(x, 13.5, texto)

    franja(True)
    pie_oscuro()

    # ---------- Título ----------
    _titulo_espaciado(c, TITULO[comp["tipo"]], 0, T(78), F["b"], 34, 7, P["noche"], derecha=XR)
    c.setFillColor(P["gris"])
    c.setFont(F["r"], 9)
    c.drawRightString(XR, T(96), SUBTITULO[comp["tipo"]])

    # ---------- Datos del cliente y del comprobante ----------
    col2 = X0 + 205
    y0 = T(132)
    c.setFillColor(P["azul"])
    c.setFont(F["m"], 9.5)
    c.drawString(X0, y0, "CLIENTE")
    c.drawString(col2, y0, "COMPROBANTE")
    c.setStrokeColor(P["oro"])
    c.setLineWidth(1.4)
    c.line(X0, y0 - 6, X0 + 18, y0 - 6)
    c.line(col2, y0 - 6, col2 + 18, y0 - 6)

    def campos(x, y, pares, ancho):
        for k, v in pares:
            c.setFillColor(P["noche"])
            c.setFont(F["m"], 8.5)
            c.drawString(x, y, k)
            kx = x + 58
            y = _txt(c, v, kx, y, ancho - 58, F["r"], 8.5, 12, P["txt"]) - 6
        return y

    doc = TIPOS_DOC.get(cli.get("tipo_doc", "-"), "Doc.")
    y_cli = campos(X0, y0 - 26, [
        ("Nombre:", cli.get("nombre") or "CLIENTES VARIOS"),
        (f"{doc}:", cli.get("num_doc") or "-"),
        ("Dirección:", cli.get("direccion") or "-"),
        ("Moneda:", "Soles (PEN)" if sim == "S/" else "Dólares (USD)"),
    ], col2 - X0 - 14)
    fecha = f"{comp['fecha'][8:10]}/{comp['fecha'][5:7]}/{comp['fecha'][:4]}"
    y_comp = campos(col2, y0 - 26, [
        ("R.U.C.:", emisor["ruc"]),
        ("Número:", _numero(comp)),
        ("Fecha:", fecha + (f"  {comp['hora'][:5]}" if comp.get("hora") else "")),
    ], XR - col2)
    # caja del total
    by = y_comp - 8
    c.setFillColor(P["azul"])
    c.rect(col2 - 10, by - 30, XR - col2 + 10, 30, stroke=0, fill=1)
    c.setFillColor(white)
    c.setFont(F["m"], 10)
    c.drawString(col2 + 4, by - 19.5, "Total:")
    c.setFont(F["b"], 12)
    c.drawRightString(XR - 12, by - 20, f"{sim} {calc['total']:,.2f}")

    # ---------- Tabla ----------
    top_tabla = min(y_cli, by - 30) - 30
    cols = {"n": (TX + SB) / 2, "desc": SB + 14, "pu": XR - 150, "cant": XR - 92, "imp": XR - 12}
    ancho_desc = cols["pu"] - 60 - cols["desc"]

    def cabecera(y):
        c.setFillColor(P["noche"])
        c.rect(TX, y - 34, XR - TX, 34, stroke=0, fill=1)
        c.setFillColor(white)
        c.setFont(F["m"], 9)
        c.drawCentredString(cols["n"], y - 21, "N.º")
        c.drawString(cols["desc"], y - 21, "Descripción")
        c.drawRightString(cols["pu"], y - 21, "P. Unit.")
        c.drawCentredString(cols["cant"], y - 21, "Cant.")
        c.drawRightString(cols["imp"], y - 21, "Importe")
        return y - 34

    y = cabecera(top_tabla)
    for ln in calc["lineas"]:
        dl = _lineas(ln["descripcion"], F["m"], 9.5, ancho_desc)
        alto = max(38, len(dl) * 13 + 22)
        if y - alto < 260:
            c.showPage()
            franja(False)
            pie_oscuro()
            y = cabecera(H - 40)
        # celda del número (oscura, dentro de la franja)
        c.setFillColor(P["noche"])
        c.rect(TX, y - alto, SB - TX, alto, stroke=0, fill=1)
        c.setStrokeColor(_alpha(white, 0.18))
        c.setLineWidth(0.6)
        c.line(TX, y - alto, SB, y - alto)
        c.setFillColor(white)
        c.setFont(F["m"], 9.5)
        c.drawCentredString(cols["n"], y - alto / 2 - 3.5, str(ln["n"]))
        # texto
        yy = y - alto / 2 + (len(dl) - 1) * 6.5 - 3.5
        c.setFillColor(P["noche"])
        for t in dl:
            c.setFont(F["m"], 9.5)
            c.drawString(cols["desc"], yy, t)
            yy -= 13
        ym = y - alto / 2 - 3.5
        c.setFillColor(P["txt"])
        c.setFont(F["r"], 9.5)
        c.drawRightString(cols["pu"], ym, f"{sim} {ln['precio']:,.2f}")
        c.drawCentredString(cols["cant"], ym, _cant(ln["cantidad"]))
        c.setFont(F["m"], 9.5)
        c.drawRightString(cols["imp"], ym, f"{sim} {ln['importe']:,.2f}")
        if ln["afectacion"] != "10":
            c.setFillColor(P["gris"])
            c.setFont(F["r"], 7)
            c.drawRightString(cols["imp"], ym - 10, "Exonerado" if ln["afectacion"] == "20" else "Inafecto")
        c.setStrokeColor(P["azul"])
        c.setLineWidth(0.9)
        c.line(SB, y - alto, XR, y - alto)
        y -= alto
    # remate oscuro bajo la columna de números
    c.setFillColor(P["noche"])
    c.rect(TX, y - 26, SB - TX, 26, stroke=0, fill=1)

    # ---------- Bloque inferior ----------
    y -= 30
    filas = _filas_totales(calc)
    alto_inf = 200
    if y - alto_inf < 40:
        c.showPage()
        franja(False)
        pie_oscuro()
        y = H - 50
    # izquierda: forma de pago, importe en letras, info SUNAT
    xl = X0
    ancho_l = col2 - X0 - 20
    yl = y - 4

    def seccion(titulo, yl):
        c.setFillColor(P["azul"])
        c.setFont(F["m"], 10)
        c.drawString(xl, yl, titulo)
        return yl - 15

    yl = seccion("Forma de pago", yl)
    for k, v in (("Condición:", "Contado"), ("Moneda:", "Soles" if sim == "S/" else "Dólares")):
        c.setFillColor(P["noche"])
        c.setFont(F["m"], 8.5)
        c.drawString(xl, yl, k)
        c.setFillColor(P["txt"])
        c.setFont(F["r"], 8.5)
        c.drawString(xl + 62, yl, v)
        yl -= 12
    yl -= 10
    yl = seccion("Importe en letras", yl)
    yl = _txt(c, leyenda.replace("SON: ", "").capitalize(), xl, yl, ancho_l, F["r"], 8.5, 12, P["txt"])
    yl -= 10
    yl = seccion("Información SUNAT", yl)
    yl = _txt(c, f"Representación impresa de la {SUBTITULO[comp['tipo']].lower()}. "
                 "Puede verificarla en www.sunat.gob.pe con el código QR.", xl, yl, ancho_l,
              F["r"], 7.8, 10.5, P["txt"])
    if hash_:
        _txt(c, f"Hash: {hash_}", xl, yl - 2, ancho_l, F["l"], 7.2, 9.5, P["gris"])

    # derecha: subtotales, total y QR
    xr = col2
    yr = y
    for k, v in filas:
        c.setFillColor(P["noche"])
        c.setFont(F["m"], 9)
        c.drawString(xr, yr, k)
        c.setFillColor(P["txt"])
        c.setFont(F["r"], 9)
        c.drawRightString(XR - 12, yr, f"{sim} {v:,.2f}")
        yr -= 16
    c.setFillColor(P["azul"])
    c.rect(xr - 10, yr - 26, XR - xr + 10, 34, stroke=0, fill=1)
    c.setFillColor(white)
    c.setFont(F["m"], 10.5)
    c.drawString(xr + 4, yr - 13, "Total:")
    c.setFont(F["b"], 13)
    c.drawRightString(XR - 12, yr - 14, f"{sim} {calc['total']:,.2f}")
    q = 84
    qy = yr - 40 - q
    qx = XR - q - (XR - xr - q) / 2 + 5
    _qr(c, _datos_qr(emisor, comp, calc, hash_), qx, qy, q)
    c.setStrokeColor(P["noche"])
    c.setLineWidth(0.6)
    c.line(xr, qy - 8, XR, qy - 8)
    c.setFillColor(P["noche"])
    c.setFont(F["m"], 7.5)
    c.drawCentredString((xr + XR) / 2, qy - 20, "CONSULTA EN SUNAT")

    if borrador:
        _marca_borrador(c, W, H)
    c.save()


# =====================================================================
#                           TICKET (80 mm)
# =====================================================================
def _ticket(ruta, emisor, comp, calc, leyenda, hash_, borrador):
    W = 80 * mm
    M = 12
    A = W - 2 * M
    P = _paleta(emisor)
    cli = comp["cliente"]
    sim = _sim(comp)
    img = _logo(emisor.get("logo"))

    def dibujar(c, H):
        alto_cab = 122 if img else 80
        c.setFillColor(P["azul"])
        c.rect(0, H - alto_cab, W, alto_cab, stroke=0, fill=1)
        y = H - 12
        if img:
            _logo_en_tarjeta(c, img, (W - 46) / 2, y - 46, 46, 9)
            y -= 62
        c.setFillColor(white)
        c.setFont(F["b"], 14)
        c.drawCentredString(W / 2, y, emisor.get("nombre_comercial") or emisor["razon_social"])
        y -= 12
        if emisor.get("nombre_comercial"):
            y = _txt(c, emisor["razon_social"], W / 2, y, A, F["r"], 6.5, 8.5, _alpha(white, 0.85), True)
        _txt(c, f"RUC {emisor['ruc']}", W / 2, y, A, F["m"], 7.5, 9, white, True)

        y = H - alto_cab - 28
        _titulo_espaciado(c, TITULO[comp["tipo"]], 0, y, F["b"], 19, 4, P["noche"],
                          derecha=(W + c.stringWidth(TITULO[comp["tipo"]], F["b"], 19)
                                   + 4 * (len(TITULO[comp["tipo"]]) - 1)) / 2)
        y -= 12
        c.setFillColor(P["gris"])
        c.setFont(F["r"], 7)
        c.drawCentredString(W / 2, y, SUBTITULO[comp["tipo"]] + "  ·  " + _numero(comp))
        y -= 20
        c.setFillColor(P["azul"])
        c.setFont(F["m"], 8)
        c.drawString(M, y, "CLIENTE")
        c.setStrokeColor(P["oro"])
        c.setLineWidth(1.2)
        c.line(M, y - 4, M + 14, y - 4)
        y -= 16
        fecha = f"{comp['fecha'][8:10]}/{comp['fecha'][5:7]}/{comp['fecha'][:4]}"
        if comp.get("hora"):
            fecha += f"  {comp['hora'][:5]}"
        for k, v in (("Nombre:", cli.get("nombre") or "CLIENTES VARIOS"),
                     (TIPOS_DOC.get(cli.get("tipo_doc", "-"), "Doc.") + ":", cli.get("num_doc") or "-"),
                     ("Fecha:", fecha), ("Pago:", "Contado")):
            c.setFillColor(P["noche"])
            c.setFont(F["m"], 7.5)
            c.drawString(M, y, k)
            y = _txt(c, v, M + 44, y, A - 44, F["r"], 7.5, 10, P["txt"])
        y -= 6
        c.setFillColor(P["noche"])
        c.rect(M, y - 18, A, 18, stroke=0, fill=1)
        c.setFillColor(white)
        c.setFont(F["m"], 7.5)
        c.drawString(M + 6, y - 12, "N.º")
        c.drawString(M + 24, y - 12, "Descripción")
        c.drawRightString(W - M - 6, y - 12, "Importe")
        y -= 18
        for ln in calc["lineas"]:
            dl = _lineas(ln["descripcion"], F["m"], 7.8, A - 30)
            alto = len(dl) * 9.5 + 20
            c.setFillColor(P["noche"])
            c.rect(M, y - alto, 18, alto, stroke=0, fill=1)
            c.setFillColor(white)
            c.setFont(F["m"], 7.5)
            c.drawCentredString(M + 9, y - alto / 2 - 2.5, str(ln["n"]))
            yy = y - 11
            c.setFillColor(P["noche"])
            for t in dl:
                c.setFont(F["m"], 7.8)
                c.drawString(M + 24, yy, t)
                yy -= 9.5
            c.setFillColor(P["gris"])
            c.setFont(F["r"], 7.2)
            c.drawString(M + 24, yy, f"{_cant(ln['cantidad'])} x {sim} {ln['precio']:,.2f}")
            c.setFillColor(P["txt"])
            c.setFont(F["m"], 7.8)
            c.drawRightString(W - M, yy, f"{sim} {ln['importe']:,.2f}")
            c.setStrokeColor(P["azul"])
            c.setLineWidth(0.7)
            c.line(M + 18, y - alto, W - M, y - alto)
            y -= alto
        y -= 14
        for k, v in _filas_totales(calc):
            c.setFillColor(P["noche"])
            c.setFont(F["m"], 7.8)
            c.drawString(M, y, k)
            c.setFillColor(P["txt"])
            c.setFont(F["r"], 7.8)
            c.drawRightString(W - M, y, f"{sim} {v:,.2f}")
            y -= 12
        c.setFillColor(P["azul"])
        c.rect(M, y - 22, A, 26, stroke=0, fill=1)
        c.setFillColor(white)
        c.setFont(F["m"], 9)
        c.drawString(M + 8, y - 12, "Total:")
        c.setFont(F["b"], 12)
        c.drawRightString(W - M - 8, y - 13, f"{sim} {calc['total']:,.2f}")
        y -= 38
        y = _txt(c, leyenda, M, y, A, F["r"], 6.8, 9, P["gris"])
        y -= 6
        q = 90
        _qr(c, _datos_qr(emisor, comp, calc, hash_), (W - q) / 2, y - q, q)
        y -= q + 10
        c.setFillColor(P["noche"])
        c.setFont(F["m"], 6.8)
        c.drawCentredString(W / 2, y, "CONSULTA EN SUNAT")
        y -= 11
        y = _txt(c, f"Representación impresa de la {SUBTITULO[comp['tipo']].lower()}. "
                    "Verifique en www.sunat.gob.pe", W / 2, y, A, F["r"], 6.6, 8.5, P["gris"], True)
        if hash_:
            y = _txt(c, f"Hash: {hash_}", W / 2, y, A, F["l"], 6, 8, P["gris"], True)
        contacto = " · ".join(v for v in (emisor.get("telefono"), emisor.get("web")) if v)
        if contacto:
            y = _txt(c, contacto, W / 2, y - 2, A, F["r"], 7, 9, P["txt"], True)
        # pie oscuro
        y -= 8
        texto = (emisor.get("pie") or "Gracias por su preferencia").upper()
        lineas = _lineas(texto, F["m"], 7, A - 20)
        alto_p = len(lineas) * 9 + 16
        c.setFillColor(P["noche"])
        c.rect(0, y - alto_p, W, alto_p, stroke=0, fill=1)
        _corazon(c, M + 4, y - alto_p / 2, 8, P["oro"])
        yy = y - 11 - (0 if len(lineas) > 1 else 0)
        for t in lineas:
            c.setFillColor(white)
            c.setFont(F["m"], 7)
            c.drawString(M + 14, yy, t)
            yy -= 9
        return y - alto_p

    medida = canvas.Canvas(io.BytesIO(), pagesize=(W, 3000))
    alto = 3000 - dibujar(medida, 3000)
    c = canvas.Canvas(ruta, pagesize=(W, alto))
    c.setTitle(f"{SUBTITULO[comp['tipo']]} {_numero(comp)}")
    dibujar(c, alto)
    if borrador:
        _marca_borrador(c, W, alto, 34)
    c.save()


def generar_pdf(ruta, emisor, comp, calc, leyenda, hash_=None, borrador=False):
    if emisor.get("plantilla") == "ticket":
        _ticket(ruta, emisor, comp, calc, leyenda, hash_, borrador)
    else:
        _a4(ruta, emisor, comp, calc, leyenda, hash_, borrador)
    return ruta
