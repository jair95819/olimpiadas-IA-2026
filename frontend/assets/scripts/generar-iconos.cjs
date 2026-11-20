// Desde el logo transparente de assets/origen/ (1024 px) genera:
//  - public/brand/logo-transparente.png (256 px de ancho, se muestra a 44–64 px): lo usan la barra, el panel y el admin;
//  - app/icon.png (512) y app/apple-icon.png (180): el logo centrado sobre bosque oscuro, opaco, con paleta reducida.
// Correr desde frontend/:  node assets/scripts/generar-iconos.cjs   (usa `sharp`, que ya trae Next)
const sharp = require('sharp')

const ORIGEN = 'assets/origen/logo-transparente-1024.png'
const BOSQUE = '#0f2f0a' // --bosque-950 de app/estilos/01-tokens-y-base.css

async function cuadrado(lado, destino) {
  const margen = Math.round(lado * 0.14)
  const logo = await sharp(ORIGEN)
    .resize({ width: lado - 2 * margen, height: lado - 2 * margen, fit: 'inside' })
    .toBuffer({ resolveWithObject: true })
  await sharp({ create: { width: lado, height: lado, channels: 3, background: BOSQUE } })
    .composite([{ input: logo.data, left: Math.round((lado - logo.info.width) / 2), top: Math.round((lado - logo.info.height) / 2) }])
    .png({ palette: true, quality: 90, compressionLevel: 9, effort: 10 })
    .toFile(destino)
}

;(async () => {
  await sharp(ORIGEN).resize({ width: 256 }).png({ palette: true, quality: 90, compressionLevel: 9, effort: 10 }).toFile('public/brand/logo-transparente.png')
  await cuadrado(512, 'app/icon.png')
  await cuadrado(180, 'app/apple-icon.png')
})().then(() => console.log('ok')).catch((e) => { console.error(e); process.exit(1) })
