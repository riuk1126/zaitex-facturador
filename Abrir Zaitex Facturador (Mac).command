#!/bin/bash
cd "$(dirname "$0")"
if ! command -v python3 >/dev/null 2>&1; then
  echo "Necesitas instalar Python. Se abrirá la página de descarga."
  open "https://www.python.org/downloads/"
  read -p "Presiona Enter para salir"
  exit 1
fi
if [ ! -f .instalado ]; then
  echo "Instalando componentes, solo la primera vez..."
  python3 -m pip install --user --upgrade -r requirements.txt || { echo "No se pudieron instalar los componentes."; read -p "Enter para salir"; exit 1; }
  touch .instalado
fi
python3 zaitex_facturador.py
