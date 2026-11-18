// Prepara el patrón del brand (assets/origen/olim-post.png, el fondo del póster de redes de la promoción) como fondo de la web.
// Uso: node assets/scripts/preparar-patron.cjs   (necesita `npm install`: usa sharp, que Next ya trae)
//
// El patrón original es casi blanco (pasteles, canales entre 228 y 255). La web lo mezcla con `background-blend-mode: multiply`
// sobre el color de cada sección (claro, bosque, azul, rosa del Reinado): las formas quedan como variaciones tonales del color,
// igual que en el póster. Para que la variación se note sobre colores oscuros se refuerza el contraste; sobre el fondo claro se usa una versión más suave.
// Además se espeja hacia abajo: así el mosaico se repite en vertical sin costura.

const path = require('node:path')
const sharp = require('sharp')

const origen = path.join(__dirname, '..', 'origen', 'olim-post.png')
const carpeta = path.join(__dirname, '..', '..', 'public', 'brand')
// 1 = original; más alto = formas más marcadas
const versiones = [
  { archivo: 'patron-26.webp', refuerzo: 2.2 }, // bandas oscuras
  { archivo: 'patron-26-claro.webp', refuerzo: 1.35 }, // fondo claro
]

async function generar({ archivo, refuerzo }) {
  const base = sharp(origen).removeAlpha()
  const { width, height } = await base.metadata()
  const reforzado = await base
    .linear(refuerzo, 255 * (1 - refuerzo)) // v' = 255 - (255 - v) × refuerzo
    .png()
    .toBuffer()
  const espejo = await sharp(reforzado).flip().png().toBuffer()
  const info = await sharp({ create: { width, height: height * 2, channels: 3, background: '#ffffff' } })
    .composite([{ input: reforzado, top: 0, left: 0 }, { input: espejo, top: height, left: 0 }])
    .webp({ quality: 92, smartSubsample: false })
    .toFile(path.join(carpeta, archivo))
  console.log('escrito', archivo, `${info.width}×${info.height}`, `${Math.round(info.size / 1024)} KB`)
}

;(async () => { for (const v of versiones) await generar(v) })()
