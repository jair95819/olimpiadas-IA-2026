// Descarga las banderas de Wikimedia Commons y las deja en public/banderas/ como WebP de 168×112 (3:2, recortadas con `cover`,
// que es como las muestra el CSS; 168×112 es el doble de la más grande, 84×56). Pesan 2–6 KB cada una.
// Correr desde frontend/:  node assets/scripts/preparar-banderas.cjs   (usa `sharp`, que ya trae Next, y necesita red)
// Para añadir un país: una línea abajo, correr el script y poner `banderas/<archivo>` en el campo «Bandera» del país (admin).
const fs = require('node:fs')
const path = require('node:path')
const sharp = require('sharp')

// archivo de salida → archivo de Commons (todas son banderas nacionales, dominio público en Commons).
const BANDERAS = {
  'portugal.webp': 'Flag_of_Portugal_(official).svg',
  'inglaterra.webp': 'Flag_of_England.svg',
  'brasil.webp': 'Flag_of_Brazil.svg',
  'francia.webp': 'Flag_of_France.svg',
  'japon.webp': 'Flag_of_Japan.svg',
  'espana.webp': 'Flag_of_Spain.svg',
  'mexico.webp': 'Flag_of_Mexico.svg',
  'belgica.webp': 'Flag_of_Belgium.svg',
}
const ANCHO = 168
const ALTO = 112
const DESTINO = path.join('public', 'banderas')

async function descargar(archivoCommons) {
  // Special:FilePath redirige a la miniatura PNG del ancho pedido (500 es un tamaño estándar de Commons).
  const url = `https://commons.wikimedia.org/wiki/Special:FilePath/${encodeURIComponent(archivoCommons)}?width=500`
  const r = await fetch(url, { headers: { 'User-Agent': 'olimpiadas-banderas/1.0 (script de una sola vez)' }, redirect: 'follow' })
  if (!r.ok) throw new Error(`${archivoCommons}: ${r.status}`)
  return Buffer.from(await r.arrayBuffer())
}

;(async () => {
  fs.mkdirSync(DESTINO, { recursive: true })
  for (const [salida, commons] of Object.entries(BANDERAS)) {
    const origen = await descargar(commons)
    const info = await sharp(origen)
      .resize(ANCHO, ALTO, { fit: 'cover' })
      .webp({ quality: 88, effort: 6 })
      .toFile(path.join(DESTINO, salida))
    console.log(salida.padEnd(16), `${(info.size / 1024).toFixed(1)} KB`)
  }
})().catch((e) => { console.error(e); process.exit(1) })
