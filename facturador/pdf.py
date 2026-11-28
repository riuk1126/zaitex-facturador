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


def _logo_sobre_color(path, color):
    """Logo para dibujar sobre un fondo de color: quita los píxeles casi iguales al fondo
    (así un logo azul sobre la franja azul no deja bordes visibles)."""
    for ruta in (path, LOGO_DEFECTO):
        if not (ruta and os.path.exists(ruta)):
            continue
        try:
            from PIL import Image
            im = Image.open(ruta).convert("RGBA")
            caja = im.getchannel("A").getbbox()
            if caja:
                im = im.crop(caja)
            fr, fg, fb = int(color.red * 255), int(color.green * 255), int(color.blue * 255)
            datos = []
            for r, g, b, a in im.getdata():
                d = abs(r - fr) + abs(g - fg) + abs(b - fb)
                if d < 60:
                    a = 0
                elif d < 140 and a > 0:   # borde suavizado: mezcla hacia transparente
                    a = int(a * (d - 60) / 80)
                datos.append((r, g, b, a))
            im.putdata(datos)
            caja = im.getchannel("A").getbbox()
            if caja:
                im = im.crop(caja)
            return ImageReader(im)
        except Exception:
            continue
    return None


def _logo_transparente(path):
    """True si el logo tiene fondo transparente (se dibuja directo sobre el color)."""
    for ruta in (path, LOGO_DEFECTO):
        if ruta and os.path.exists(ruta):
            try:
                from PIL import Image
                im = Image.open(ruta).convert("RGBA")
                return im.getchannel("A").getextrema()[0] < 200
            except Exception:
                return False
    return False


def _a4(ruta, emisor, comp, calc, leyenda, hash_, borrador):
    W, H = A4
    P = _paleta(emisor)
    cli = comp["cliente"]
    sim = _sim(comp)
    c = canvas.Canvas(ruta, pagesize=A4)
    c.setTitle(f"{SUBTITULO[comp['tipo']]} {_numero(comp)}")
    c.setAuthor(emisor.get("nombre_comercial") or emisor["razon_social"])
    img = _logo(emisor.get("logo"))

    ML = 44              # margen izquierdo
    XR = 470             # fin del contenido
    BX, BW = 500, 30     # banda vertical derecha
    T = lambda t: H - t  # noqa: E731

    def decorado(primera):
        c.setFillColor(white)
        c.rect(0, 0, W, H, stroke=0, fill=1)
        # banda vertical + cuadrado
        c.setFillColor(P["azul"])
        c.rect(BX, T(300), BW, 300, stroke=0, fill=1)
        c.setFillColor(P["oro"])
        c.rect(BX, T(352), BW, 34, stroke=0, fill=1)
        # título vertical
        titulo = TITULO[comp["tipo"]]
        c.saveState()
        c.translate(BX + BW / 2 + 14, 70)
        c.rotate(90)
        tam, esp = 44, 10
        ancho = c.stringWidth(titulo, F["b"], tam) + esp * (len(titulo) - 1)
        while ancho > T(380) - 70 and tam > 26:
            tam -= 1
            ancho = c.stringWidth(titulo, F["b"], tam) + esp * (len(titulo) - 1)
        t = c.beginText()
        t.setFont(F["b"], tam)
        t.setCharSpace(esp)
        t.setTextOrigin(0, 0)
        t.textOut(titulo)
        t.setCharSpace(0)
        c.setFillColor(P["noche"])
        c.drawText(t)
        c.restoreState()

    def encabezado():
        # logo + nombre
        x = ML
        nombre = emisor.get("nombre_comercial") or ""
        if img:
            c.setFillAlpha(1)
            iw, ih = img.getSize()
            alto = 40
            ancho = min(alto * iw / ih, 170)
            alto = ancho * ih / iw
            c.drawImage(img, ML, T(52) - alto / 2, ancho, alto, mask="auto")
            x = ML + ancho + 12
            if iw / ih > 1.8:   # logo con texto: no repetir el nombre
                nombre = ""
        if nombre or not img:
            c.setFillColor(P["noche"])
            c.setFont(F["b"], 20)
            c.drawString(x, T(59), nombre or emisor["razon_social"][:24])
        # datos del emisor a la derecha (como en la boleta de la SUNAT)
        y = T(40)
        y = _txt(c, emisor["razon_social"], XR, y, 220, F["b"], 8, 10.5, P["noche"], derecha=True)
        y = _txt(c, f"RUC {emisor['ruc']}", XR, y, 220, F["m"], 8, 10.5, P["azul"], derecha=True)
        if emisor.get("direccion"):
            _txt(c, emisor["direccion"], XR, y, 220, F["r"], 7.3, 9.5, P["gris"], derecha=True)

    decorado(True)
    encabezado()

    # ---------- Cliente y datos del comprobante ----------
    y0 = T(112)
    c.setFillColor(P["gris"])
    c.setFont(F["r"], 9)
    c.drawString(ML, y0, "Cliente")
    y = _txt(c, cli.get("nombre") or "CLIENTES VARIOS", ML, y0 - 16, 220, F["b"], 12, 15, P["noche"])
    doc = TIPOS_DOC.get(cli.get("tipo_doc", "-"), "Doc.")
    for k, v in ((doc, cli.get("num_doc") or "-"), ("Dirección", cli.get("direccion") or "-"),
                 ("Observación", comp.get("observacion") or "-")):
        c.setFillColor(P["azul"])
        c.rect(ML, y + 1, 4, 4, stroke=0, fill=1)
        c.setFillColor(P["noche"])
        c.setFont(F["m"], 7.8)
        c.drawString(ML + 10, y, k + ":")
        y = _txt(c, v, ML + 66, y, 160, F["r"], 7.8, 10.5, P["txt"]) - 2

    # derecha: número y fechas
    xd = 290
    c.setFillColor(P["gris"])
    c.setFont(F["r"], 9)
    c.drawString(xd, y0, SUBTITULO[comp["tipo"]])
    c.setFillColor(P["noche"])
    c.setFont(F["b"], 14)
    c.drawString(xd, y0 - 18, _numero(comp))
    fecha = f"{comp['fecha'][8:10]}/{comp['fecha'][5:7]}/{comp['fecha'][:4]}"
    venc = comp.get("vencimiento")
    venc = f"{venc[8:10]}/{venc[5:7]}/{venc[:4]}" if venc else "-"
    yd = y0 - 36
    for k, v in (("Fecha de emisión", fecha + (f"  {comp['hora'][:5]}" if comp.get("hora") else "")),
                 ("Fecha de vencimiento", venc), ("Tipo de moneda", "SOLES" if sim == "S/" else "DÓLARES"),
                 ("Forma de pago", "Contado")):
        c.setFillColor(P["gris"])
        c.setFont(F["r"], 7.8)
        c.drawString(xd, yd, k)
        c.drawString(xd + 98, yd, ":")
        c.setFillColor(P["noche"])
        c.setFont(F["m"], 7.8)
        c.drawRightString(XR, yd, v)
        yd -= 12

    # ---------- Tabla ----------
    cx = {"desc": ML + 14, "cant": ML + 262, "pu": ML + 340, "imp": XR - 10}

    def cabecera(y):
        c.setFillColor(P["noche"])
        c.setFont(F["b"], 10)
        c.drawString(cx["desc"], y, "Descripción")
        c.drawRightString(cx["cant"], y, "Cantidad")
        c.drawRightString(cx["pu"], y, "Precio")
        c.drawRightString(cx["imp"], y, "Importe")
        c.setStrokeColor(P["azul"])
        c.setLineWidth(1.2)
        c.line(ML, y - 12, XR, y - 12)
        return y - 12

    y = cabecera(min(y, yd) - 30)
    for ln in calc["lineas"]:
        dl = _lineas(ln["descripcion"], F["m"], 9.5, 190)
        afe = {"10": "Gravado", "20": "Exonerado", "30": "Inafecto"}[ln["afectacion"]]
        sub = (f"Unidad: UNIDAD  ·  Valor unit.(*) {sim} {ln['valor_unit']:,.2f}  ·  "
               f"Desc.(*) {sim} 0.00  ·  {afe}")
        sl = _lineas(sub, F["r"], 7, 200)
        alto = 16 + len(dl) * 12 + len(sl) * 9 + 10
        if y - alto < 270:
            c.showPage()
            decorado(False)
            y = cabecera(T(60))
        yy = y - 20
        c.setFillColor(P["noche"])
        for t in dl:
            c.setFont(F["m"], 9.5)
            c.drawString(cx["desc"], yy, t)
            yy -= 12
        c.setFillColor(P["gris"])
        for t in sl:
            c.setFont(F["r"], 7)
            c.drawString(cx["desc"], yy + 1, t)
            yy -= 9
        c.setFillColor(P["txt"])
        c.setFont(F["r"], 9.5)
        c.drawRightString(cx["cant"], y - 20, f"{ln['cantidad']:.2f}")
        c.drawRightString(cx["pu"], y - 20, f"{sim} {ln['precio']:,.2f}")
        c.setFillColor(P["noche"])
        c.setFont(F["b"], 9.5)
        c.drawRightString(cx["imp"], y - 20, f"{sim} {ln['importe']:,.2f}")
        y -= alto
        c.setStrokeColor(P["linea"])
        c.setLineWidth(0.6)
        c.line(ML, y, XR, y)
    c.setStrokeColor(P["azul"])
    c.setLineWidth(1.2)
    c.line(ML, y, XR, y)

    # ---------- Pago (izq.) y totales (der.) ----------
    if y < 300:
        c.showPage()
        decorado(False)
        y = T(60)
    y -= 22
    yl = y
    c.setFillColor(P["noche"])
    c.setFont(F["b"], 10)
    c.drawString(cx["desc"], yl, "Forma de pago")
    yl -= 15
    for k, v in (("Condición", "Contado"), ("Moneda", "Soles (PEN)" if sim == "S/" else "Dólares (USD)"),
                 ("Total a pagar", f"{sim} {calc['total']:,.2f}")):
        c.setFillColor(P["noche"])
        c.setFont(F["m"], 7.8)
        c.drawString(cx["desc"], yl, k)
        c.drawString(cx["desc"] + 62, yl, ":")
        c.setFillColor(P["txt"])
        c.setFont(F["r"], 7.8)
        c.drawString(cx["desc"] + 70, yl, v)
        yl -= 11.5
    yl -= 8
    c.setFillColor(P["noche"])
    c.setFont(F["b"], 10)
    c.drawString(cx["desc"], yl, "Importe en letras")
    yl = _txt(c, leyenda, cx["desc"], yl - 14, 170, F["r"], 7.8, 10.5, P["txt"])

    xt = 268
    yr = y
    filas = [("Op. Gravada", calc["gravado"]), ("Op. Exonerada", calc["exonerado"]),
             ("Op. Inafecta", calc["inafecto"]), ("ISC", 0), ("IGV", calc["igv"]), ("ICBPER", 0),
             ("Otros Cargos", 0), ("Otros Tributos", 0), ("Monto de Redondeo", 0)]
    for k, v in filas:
        activo = bool(v) or k in ("Op. Gravada", "IGV")
        c.setFillColor(P["noche"] if activo else P["gris"])
        c.setFont(F["m"] if activo else F["r"], 8.3 if activo else 7.5)
        c.drawRightString(cx["pu"] + 4, yr, k)
        c.drawRightString(cx["imp"], yr, f"{sim} {v:,.2f}")
        yr -= 12.5 if activo else 10.5
    yr -= 4
    c.setStrokeColor(P["linea"])
    c.setLineWidth(0.6)
    c.line(xt, yr + 8, XR, yr + 8)
    c.setFillColor(P["noche"])
    c.setFont(F["b"], 11)
    c.drawRightString(cx["pu"] + 4, yr - 6, "Importe Total")
    c.setFillColor(P["azul"])
    c.setFont(F["b"], 13)
    c.drawRightString(cx["imp"], yr - 6.5, f"{sim} {calc['total']:,.2f}")

    # ---------- Información SUNAT (izq.) y QR (der.) ----------
    yb = min(yl, yr - 20) - 26
    yb = min(yb, 250)
    c.setFillColor(P["noche"])
    c.setFont(F["b"], 10)
    c.drawString(ML, yb, "Información SUNAT")
    nombre_cpe = "la Boleta de Venta Electrónica" if comp["tipo"] == "03" else "la Factura Electrónica"
    yb = _txt(c, f"Esta es una representación impresa de {nombre_cpe}. El adquirente puede consultar su "
                 "validez en SUNAT Virtual: www.sunat.gob.pe, en Opciones sin Clave SOL / Consulta de "
                 "Validez del CPE. (*) Sin impuestos. (**) Incluye impuestos, de ser Op. Gravada.",
              ML, yb - 14, 250, F["r"], 7.3, 9.8, P["gris"])
    if hash_:
        yb = _txt(c, f"Hash: {hash_}", ML, yb - 1, 250, F["l"], 6.8, 9, P["gris"])
    c.setStrokeColor(P["azul"])
    c.setLineWidth(1.2)
    c.line(ML, yb - 2, ML + 40, yb - 2)
    yb -= 18
    for tipo, _, valor in _contactos(emisor)[:4]:
        _icono(c, tipo, ML, yb - 3, 11, P["azul"])
        _txt(c, valor, ML + 17, yb, 230, F["r"], 7.5, 9.5, P["txt"])
        yb -= 14

    q = 86
    qx, qy = XR - q - 22, 118
    _qr(c, _datos_qr(emisor, comp, calc, hash_), qx, qy, q)
    c.setStrokeColor(P["noche"])
    c.setLineWidth(0.6)
    c.line(qx - 14, qy - 8, qx + q + 14, qy - 8)
    c.setFillColor(P["noche"])
    c.setFont(F["b"], 8.5)
    c.drawCentredString(qx + q / 2, qy - 21, "Consulta en SUNAT")
    c.setFillColor(P["gris"])
    c.setFont(F["r"], 7)
    c.drawCentredString(qx + q / 2, qy - 31, "Escanea para validar")

    # ---------- Franja inferior y agradecimiento ----------
    c.setFillColor(P["azul"])
    c.rect(0, 52, 250, 14, stroke=0, fill=1)
    texto = emisor.get("pie") or "Gracias por su preferencia"
    tam = 14
    while c.stringWidth(texto, F["b"], tam) > XR - 262 and tam > 8:
        tam -= 0.5
    c.setFillColor(P["noche"])
    c.setFont(F["b"], tam)
    c.drawRightString(XR, 54, texto)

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
        transparente = _logo_transparente(emisor.get("logo"))
        lin_rs = _lineas(emisor["razon_social"], F["b"], 7.5, A)
        lin_dir = _lineas(emisor.get("direccion") or "", F["r"], 6.5, A) if emisor.get("direccion") else []
        alto_logo = 56 if img else 20
        alto_cab = 16 + alto_logo + 10 + len(lin_rs) * 9.5 + 11 + len(lin_dir) * 8.5 + 10
        c.setFillColor(P["azul"])
        c.rect(0, H - alto_cab, W, alto_cab, stroke=0, fill=1)
        y = H - 14
        if img:
            c.setFillAlpha(1)
            iw, ih = img.getSize()
            esc = min((A * 0.7) / iw, alto_logo / ih)
            w, h = iw * esc, ih * esc
            if transparente:
                img2 = _logo_sobre_color(emisor.get("logo"), P["azul"]) or img
                iw2, ih2 = img2.getSize()
                esc2 = min((A * 0.7) / iw2, alto_logo / ih2) * 0.8
                w2, h2 = iw2 * esc2, ih2 * esc2
                c.drawImage(img2, (W - w2) / 2, y - (h + h2) / 2, w2, h2, mask="auto")
            else:
                c.setFillColor(white)
                c.roundRect((W - w) / 2 - 6, y - h - 6, w + 12, h + 12, 8, stroke=0, fill=1)
                c.drawImage(img, (W - w) / 2, y - h, w, h, mask="auto")
            y -= alto_logo + 12
        else:
            c.setFillColor(white)
            c.setFont(F["b"], 14)
            c.drawCentredString(W / 2, y - 12, emisor.get("nombre_comercial") or "")
            y -= 30
        y = _txt(c, emisor["razon_social"], W / 2, y, A, F["b"], 7.5, 9.5, white, True)
        y = _txt(c, f"RUC {emisor['ruc']}", W / 2, y, A, F["m"], 7.5, 11, white, True)
        if lin_dir:
            _txt(c, emisor["direccion"], W / 2, y, A, F["r"], 6.5, 8.5, _alpha(white, 0.85), True)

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
        filas_cli = [("Señor(es):", cli.get("nombre") or "CLIENTES VARIOS"),
                     (TIPOS_DOC.get(cli.get("tipo_doc", "-"), "Doc.") + ":", cli.get("num_doc") or "-"),
                     ("Emisión:", fecha), ("Moneda:", "SOLES" if sim == "S/" else "DÓLARES"),
                     ("Pago:", "Contado")]
        if comp.get("observacion"):
            filas_cli.append(("Observación:", comp["observacion"]))
        for k, v in filas_cli:
            c.setFillColor(P["noche"])
            c.setFont(F["m"], 7.5)
            c.drawString(M, y, k)
            y = _txt(c, v, M + 50, y, A - 50, F["r"], 7.5, 10, P["txt"])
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
            c.drawString(M + 24, yy, f"{ln['cantidad']:.2f} UNIDAD x V.U. {ln['valor_unit']:,.2f}")
            c.setFillColor(P["txt"])
            c.setFont(F["m"], 7.8)
            c.drawRightString(W - M, yy, f"{sim} {ln['importe']:,.2f}")
            c.setStrokeColor(P["azul"])
            c.setLineWidth(0.7)
            c.line(M + 18, y - alto, W - M, y - alto)
            y -= alto
        y -= 14
        for k, v in (("Op. Gravada", calc["gravado"]), ("Op. Exonerada", calc["exonerado"]),
                     ("Op. Inafecta", calc["inafecto"]), ("ISC", 0), ("IGV", calc["igv"]), ("ICBPER", 0),
                     ("Otros Cargos", 0), ("Otros Tributos", 0), ("Monto de Redondeo", 0)):
            c.setFillColor(P["noche"] if v else P["gris"])
            c.setFont(F["m"] if v else F["r"], 7.4)
            c.drawString(M, y, k)
            c.drawRightString(W - M, y, f"{sim} {v:,.2f}")
            y -= 10.5
        c.setFillColor(P["azul"])
        c.rect(M, y - 22, A, 26, stroke=0, fill=1)
        c.setFillColor(white)
        c.setFont(F["m"], 9)
        c.drawString(M + 8, y - 12, "Importe Total:")
        c.setFont(F["b"], 12)
        c.drawRightString(W - M - 8, y - 13, f"{sim} {calc['total']:,.2f}")
        y -= 38
        y = _txt(c, leyenda, M, y, A, F["m"], 6.8, 9, P["noche"])
        y -= 6
        q = 90
        _qr(c, _datos_qr(emisor, comp, calc, hash_), (W - q) / 2, y - q, q)
        y -= q + 10
        c.setFillColor(P["noche"])
        c.setFont(F["m"], 6.8)
        c.drawCentredString(W / 2, y, "CONSULTA EN SUNAT")
        y -= 11
        nombre_cpe = "la Boleta de Venta Electrónica" if comp["tipo"] == "03" else "la Factura Electrónica"
        y = _txt(c, f"Representación impresa de {nombre_cpe}. Consulte su validez en SUNAT Virtual: "
                    "www.sunat.gob.pe, Opciones sin Clave SOL / Consulta de Validez del CPE.",
                 W / 2, y, A, F["r"], 6.4, 8.3, P["gris"], True)
        y = _txt(c, "(*) Sin impuestos. (**) Incluye impuestos, de ser Op. Gravada.", W / 2, y, A,
                 F["r"], 6.2, 8, P["gris"], True)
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
