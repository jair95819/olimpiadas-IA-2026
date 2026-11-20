// Genera app/icon.png (512) y app/apple-icon.png (180): el logo transparente centrado sobre bosque oscuro, opaco.
// Correr desde frontend/:  node assets/scripts/generar-iconos.cjs   (usa `sharp`, que ya trae Next)
const sharp = require('sharp')

const BOSQUE = '#0f2f0a' // --bosque-950 de app/estilos/01-tokens-y-base.css

async function cuadrado(lado, destino) {
  const margen = Math.round(lado * 0.14)
  const logo = await sharp('public/brand/logo-transparente.png')
    .resize({ width: lado - 2 * margen, height: lado - 2 * margen, fit: 'inside' })
    .toBuffer({ resolveWithObject: true })
  await sharp({ create: { width: lado, height: lado, channels: 3, background: BOSQUE } })
    .composite([{ input: logo.data, left: Math.round((lado - logo.info.width) / 2), top: Math.round((lado - logo.info.height) / 2) }])
    .png({ compressionLevel: 9 })
    .toFile(destino)
}

;(async () => {
  await cuadrado(512, 'app/icon.png')
  await cuadrado(180, 'app/apple-icon.png')
})().then(() => console.log('ok')).catch((e) => { console.error(e); process.exit(1) })
