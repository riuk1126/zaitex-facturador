"""Zaitex Facturador — abre el programa en su propia ventana.

Ejecuta:  python zaitex_facturador.py
"""
import os
import platform
import shutil
import subprocess
import sys
import time
import webbrowser

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from facturador import actualizador, servicio, servidor  # noqa: E402


def buscar_navegador():
    s = platform.system()
    if s == "Windows":
        bases = [os.environ.get(v, "") for v in ("PROGRAMFILES(X86)", "PROGRAMFILES", "LOCALAPPDATA")]
        rutas = []
        for b in bases:
            rutas += [os.path.join(b, "Microsoft", "Edge", "Application", "msedge.exe"),
                      os.path.join(b, "Google", "Chrome", "Application", "chrome.exe")]
    elif s == "Darwin":
        rutas = ["/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
                 "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge",
                 "/Applications/Brave Browser.app/Contents/MacOS/Brave Browser"]
    else:
        rutas = [shutil.which(n) or "" for n in ("google-chrome", "chromium", "chromium-browser", "microsoft-edge")]
    for r in rutas:
        if r and os.path.exists(r):
            return r
    return None


def autoprueba():
    """Genera un PDF de ejemplo y sale. Lo usa GitHub para comprobar el instalador."""
    import tempfile
    from facturador import montos, pdf, ubl  # noqa: F401
    from facturador import firma, sunat, marca, servidor as _s  # noqa: F401
    items = [{"descripcion": "Prueba", "cantidad": 1, "precio": 100}]
    calc = montos.calcular(items)
    comp = {"tipo": "03", "serie": "B001", "numero": 1, "fecha": "2026-01-01", "hora": "10:00:00",
            "cliente": {"tipo_doc": "1", "num_doc": "12345678", "nombre": "Prueba"}}
    emisor = {"ruc": "20000000001", "razon_social": "PRUEBA"}
    ubl.construir_xml(emisor, comp, calc, montos.monto_en_letras(calc["total"]))
    for plantilla in ("moderna", "ticket"):
        emisor["plantilla"] = plantilla
        ruta = os.path.join(tempfile.gettempdir(), f"zaitex_autoprueba_{plantilla}.pdf")
        pdf.generar_pdf(ruta, emisor, comp, calc, "SON: CIEN CON 00/100 SOLES", "hash", True)
        assert os.path.getsize(ruta) > 1000
    assert pdf.F["b"].startswith("Poppins"), "Faltan las fuentes Poppins"
    assert os.path.exists(pdf.LOGO_DEFECTO), "Falta el logo de Zaitex"
    with open(os.path.join(tempfile.gettempdir(), "zaitex_autoprueba.ok"), "w") as f:
        f.write("ok")


def main():
    if "--autoprueba" in sys.argv:
        return autoprueba()
    srv = servidor.iniciar()
    actualizador.iniciar_en_segundo_plano()
    url = f"http://127.0.0.1:{srv.server_address[1]}/"
    nav = buscar_navegador()
    print("Zaitex Facturador abierto en", url)
    if nav:
        perfil = servicio.CARPETA / ".ventana"
        proc = subprocess.Popen([nav, f"--app={url}", f"--user-data-dir={perfil}",
                                 "--window-size=1280,860", "--no-first-run",
                                 "--no-default-browser-check"])
        servidor.ventana = proc
        proc.wait()          # al cerrar la ventana, se cierra el programa
        time.sleep(0.5)
        actualizador.aplicar()   # si se descargó una versión nueva, se instala ahora
    else:
        webbrowser.open(url)
        print("Para salir, cierra esta ventana.")
        try:
            while True:
                time.sleep(3600)
        except KeyboardInterrupt:
            pass
    srv.shutdown()


if __name__ == "__main__":
    main()
