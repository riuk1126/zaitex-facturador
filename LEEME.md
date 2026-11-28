# Zaitex Facturador

Programa para emitir **facturas y boletas electrónicas** de Zaitex con tu propio diseño (logo, colores y mensaje al pie), enviadas directo a la SUNAT.

## Cómo abrirlo

1. Instala **Python 3.10 o superior** desde python.org (en Windows marca la casilla *Add python.exe to PATH*).
2. Descomprime esta carpeta donde quieras (por ejemplo, en Documentos).
3. Doble clic en:
   - **Windows:** `Abrir Zaitex Facturador (Windows).bat`
   - **Mac:** `Abrir Zaitex Facturador (Mac).command` (la primera vez: clic derecho → Abrir).
4. La primera vez instala sus componentes (1–2 minutos, necesita internet). Después abre directo.

Se abre en su propia ventana (usa el motor de Edge o Chrome). Al cerrar la ventana se cierra el programa.

## Qué trae

- **Inicio:** ventas del mes y de hoy, gráfico de los últimos 14 días y últimos comprobantes.
- **Emitir:** boletas y facturas; busca clientes guardados mientras escribes y agrega cursos con un clic.
- **Clientes** y **Cursos:** se guardan solos al emitir; también puedes agregarlos o editarlos.
- **Mi marca:** subes tu logo y el programa **toma sus colores automáticamente** para la ventana y los PDF. Puedes ajustar los 4 colores (principal, acento, oscuro y fondo suave).
- **Dos formatos de PDF:** A4 moderno (para correo o WhatsApp) y ticket de 80 mm (impresora térmica).

## Primeros pasos

1. **Mi marca:** sube tu logo y llena RUC, razón social, dirección y ubigeo. A la derecha ves cómo queda el comprobante.
2. **Cursos:** agrega tus cursos con su precio.
3. **Conexión SUNAT:** sube tu certificado `.pfx`, escribe su contraseña y pulsa *Probar certificado*.
4. Emite en **modo Pruebas** hasta que salgan "Aceptado". Esos PDF llevan la marca BORRADOR y no tienen valor tributario.
5. Cuando todo esté bien, pasa a **Producción** y escribe tu usuario secundario SOL.

## Lo que necesitas de la SUNAT (para Producción)

- **Certificado Digital Tributario** (gratuito): SUNAT Operaciones en Línea → Empresas → Comprobantes de pago → Certificado Digital Tributario.
- Estar afiliado al **Sistema de Emisión Electrónica desde los sistemas del contribuyente** y tener el certificado registrado.
- Un **usuario secundario SOL** con permiso de emisión electrónica.

## Dónde se guarda todo

En la carpeta **"Zaitex Facturador"** dentro de tu carpeta de usuario:
- `config.json`: tus datos y claves (solo en tu computadora; no compartas este archivo).
- `comprobantes/AAAA-MM/`: PDF, XML firmado y constancia de la SUNAT (CDR) de cada comprobante.
- `historial.db`: el registro de todo lo emitido.

Haz copia de seguridad de esa carpeta: la ley te pide conservar los XML y CDR.

## Estados

- **ACEPTADO / OBSERVADO:** válido ante la SUNAT.
- **PENDIENTE:** se generó pero no llegó (sin internet, SUNAT caída). Pulsa *Reenviar* en el Historial; tienes hasta 3 días.
- **RECHAZADO:** la SUNAT lo rechazó; pasa el puntero sobre el estado para ver el motivo.

## Aún no incluye

Notas de crédito, anulaciones (comunicación de baja), comprobantes en dólares y envío por correo. Se pueden agregar después.
