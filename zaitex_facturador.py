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

from facturador import servicio, servidor  # noqa: E402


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


def main():
    srv = servidor.iniciar()
    url = f"http://127.0.0.1:{srv.server_address[1]}/"
    nav = buscar_navegador()
    print("Zaitex Facturador abierto en", url)
    if nav:
        perfil = servicio.CARPETA / ".ventana"
        proc = subprocess.Popen([nav, f"--app={url}", f"--user-data-dir={perfil}",
                                 "--window-size=1280,860", "--no-first-run",
                                 "--no-default-browser-check"])
        proc.wait()          # al cerrar la ventana, se cierra el programa
        time.sleep(0.5)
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
