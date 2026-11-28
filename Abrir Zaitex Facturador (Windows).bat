@echo off
title Zaitex Facturador
cd /d "%~dp0"
where python >nul 2>nul
if errorlevel 1 (
  echo.
  echo  Necesitas instalar Python ^(gratis^) para usar Zaitex Facturador.
  echo  Se abrira la pagina de descarga. Al instalar, marca la casilla "Add python.exe to PATH".
  echo.
  start https://www.python.org/downloads/
  pause
  exit /b
)
if not exist ".instalado" (
  echo Instalando componentes, solo la primera vez...
  python -m pip install --upgrade -r requirements.txt
  if errorlevel 1 (
    echo No se pudieron instalar los componentes. Revisa tu conexion a internet.
    pause
    exit /b
  )
  echo ok> .instalado
)
where pythonw >nul 2>nul
if errorlevel 1 (
  python zaitex_facturador.py
) else (
  start "" pythonw zaitex_facturador.py
)
