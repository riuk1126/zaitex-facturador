"""Actualización automática desde GitHub Releases."""
import os
import platform
import subprocess
import sys
import tempfile
import threading
from pathlib import Path

import requests

from . import servicio

try:
    from .version import VERSION
except ImportError:
    VERSION = "dev"

REPO = "riuk1126/zaitex-facturador"
API = f"https://api.github.com/repos/{REPO}/releases/latest"

estado = {"actual": VERSION, "nueva": None, "estado": "sin_revisar", "archivo": None, "error": None}
_lock = threading.Lock()


def _tupla(v):
    try:
        return tuple(int(x) for x in v.lstrip("v").split("."))
    except ValueError:
        return (0,)


def _empaquetado():
    return getattr(sys, "frozen", False) and VERSION != "dev"


def _asset(release):
    sufijo = ".exe" if platform.system() == "Windows" else ".dmg"
    for a in release.get("assets", []):
        if a["name"].lower().endswith(sufijo):
            return a
    return None


def revisar_y_descargar():
    """Se ejecuta en segundo plano al abrir el programa."""
    if not _empaquetado():
        estado["estado"] = "desarrollo"
        return
    with _lock:
        try:
            estado["estado"] = "revisando"
            r = requests.get(API, timeout=15, headers={"Accept": "application/vnd.github+json"})
            r.raise_for_status()
            rel = r.json()
            nueva = rel["tag_name"].lstrip("v")
            if _tupla(nueva) <= _tupla(VERSION):
                estado["estado"] = "al_dia"
                return
            asset = _asset(rel)
            if not asset:
                estado["estado"] = "al_dia"
                return
            estado.update(nueva=nueva, estado="descargando")
            carpeta = servicio.CARPETA / "actualizacion"
            carpeta.mkdir(parents=True, exist_ok=True)
            destino = carpeta / asset["name"]
            temporal = destino.with_suffix(destino.suffix + ".parcial")
            with requests.get(asset["browser_download_url"], stream=True, timeout=60) as d:
                d.raise_for_status()
                with open(temporal, "wb") as f:
                    for trozo in d.iter_content(1024 * 256):
                        f.write(trozo)
            if destino.exists():
                destino.unlink()
            temporal.rename(destino)
            estado.update(estado="lista", archivo=str(destino))
        except Exception as e:  # sin internet, GitHub caído, etc.
            estado.update(estado="error", error=str(e))


def buscar_ahora():
    """Revisión manual (botón «Buscar actualizaciones»)."""
    if estado["estado"] in ("descargando", "instalando", "revisando"):
        return
    if estado["estado"] != "lista":
        estado["estado"] = "revisando"
        threading.Thread(target=revisar_y_descargar, daemon=True).start()


def iniciar_en_segundo_plano():
    def bucle():
        import time
        while True:
            if estado["estado"] not in ("lista", "instalando", "descargando"):
                revisar_y_descargar()
            time.sleep(30 * 60)   # vuelve a revisar cada 30 minutos
    threading.Thread(target=bucle, daemon=True).start()


def aplicar():
    """Lanza la instalación de la versión descargada. Luego el programa debe cerrarse."""
    archivo = estado.get("archivo")
    if estado.get("estado") != "lista" or not archivo or not os.path.exists(archivo):
        return False
    estado["estado"] = "instalando"
    if platform.system() == "Windows":
        DETACHED = 0x00000008 | 0x00000200
        subprocess.Popen([archivo, "/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART",
                          "/CLOSEAPPLICATIONS"], creationflags=DETACHED, close_fds=True)
        return True
    if platform.system() == "Darwin":
        # .../Zaitex Facturador.app/Contents/MacOS/Zaitex Facturador
        app = Path(sys.executable).resolve().parents[2]
        script = Path(tempfile.gettempdir()) / "zaitex_actualizar.sh"
        script.write_text(f"""#!/bin/bash
while kill -0 {os.getpid()} 2>/dev/null; do sleep 1; done
MNT=$(mktemp -d)
hdiutil attach -nobrowse -quiet -mountpoint "$MNT" "{archivo}" || exit 1
rm -rf "{app}.viejo"
mv "{app}" "{app}.viejo" && ditto "$MNT/Zaitex Facturador.app" "{app}" && rm -rf "{app}.viejo" || mv "{app}.viejo" "{app}"
hdiutil detach -quiet "$MNT"
xattr -dr com.apple.quarantine "{app}" 2>/dev/null
open "{app}"
""")
        script.chmod(0o755)
        subprocess.Popen(["/bin/bash", str(script)], start_new_session=True, close_fds=True)
        return True
    return False
