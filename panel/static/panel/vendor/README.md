# Código de terceros

## html5-qrcode 2.3.8

Lector de códigos de barras y QR con la cámara (`html5-qrcode-2.3.8.min.js`), usado en la pantalla de Validación de la Mesa de Control.

- Origen: paquete `html5-qrcode@2.3.8` del registro de npm (https://www.npmjs.com/package/html5-qrcode), archivo `html5-qrcode.min.js`.
- Licencia: Apache-2.0 (`html5-qrcode.LICENSE`).
- Integridad del paquete (`npm pack`, igual a `dist.integrity` del registro): `sha512-jsr4vafJhwoLVEDW3n1KvPnCCXWaQfRng0/EEYk1vNcQGcG/htAdhJX0be8YyqMoSz7+hZvOZSTAepsabiuhiQ==`
- SHA-256 de este archivo: `660b12437b1d747e3e68b8be0685c08cb728140110ad213f167b14b66f8b1d8e`
- No hace llamadas de red ni tiene dependencias: decodifica en el navegador, y la imagen de la cámara no sale del equipo.
- Se incluye en el proyecto (no se carga de un CDN) para que funcione en la sede sin internet.

Para actualizarlo: bajar la versión nueva con `npm pack html5-qrcode@<versión>`, comprobar la integridad contra el registro, reemplazar el archivo, cambiar la versión aquí y en `validacion.html`, y probar la lectura con la cámara.
