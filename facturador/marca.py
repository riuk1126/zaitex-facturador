"""Extrae los colores de marca a partir del logo."""
import colorsys

from PIL import Image


def _hex(rgb):
    return "#%02X%02X%02X" % tuple(int(v) for v in rgb)


def _mezclar(rgb, con, t):
    return tuple(a + (b - a) * t for a, b in zip(rgb, con))


def colores_del_logo(ruta):
    """Devuelve {'color_primario','color_acento','color_secundario','color_oscuro'}."""
    img = Image.open(ruta).convert("RGBA")
    img.thumbnail((200, 200))
    fondo = Image.new("RGBA", img.size, (255, 255, 255, 255))
    pix = []
    for r, g, b, a in img.getdata():
        if a < 128:
            continue
        pix.append((r, g, b))
    if not pix:
        return None
    muestra = Image.new("RGB", (len(pix), 1))
    muestra.putdata(pix)
    pal = muestra.quantize(colors=8, method=Image.Quantize.MEDIANCUT)
    paleta = pal.getpalette()[:24]
    conteo = sorted(pal.getcolors(), reverse=True)
    candidatos = []
    for n, idx in conteo:
        rgb = tuple(paleta[idx * 3: idx * 3 + 3])
        h, l, s = colorsys.rgb_to_hls(*[v / 255 for v in rgb])
        if l > 0.92 or l < 0.08 or s < 0.18:   # descarta blancos, negros y grises
            continue
        # puntaje: presencia x saturación
        candidatos.append((n * (0.4 + s), rgb, h))
    candidatos.sort(reverse=True)
    if not candidatos:
        # logo en blanco y negro: usar el tono más oscuro como principal
        oscuro = min((tuple(paleta[i * 3:i * 3 + 3]) for _, i in conteo), key=sum)
        prim = oscuro if sum(oscuro) < 600 else (31, 41, 55)
        acento = prim
    else:
        prim = candidatos[0][1]
        acento = prim
        for _, rgb, h in candidatos[1:]:
            if min(abs(h - candidatos[0][2]), 1 - abs(h - candidatos[0][2])) > 0.08:
                acento = rgb
                break
    # Asegura contraste suficiente con texto blanco
    h, l, s = colorsys.rgb_to_hls(*[v / 255 for v in prim])
    if l > 0.55:
        prim = tuple(v * 255 for v in colorsys.hls_to_rgb(h, 0.45, s))
    return {
        "color_primario": _hex(prim),
        "color_acento": _hex(acento),
        "color_secundario": _hex(_mezclar(prim, (255, 255, 255), 0.92)),
        "color_oscuro": _hex(_mezclar(prim, (10, 10, 20), 0.55)),
    }
