# assets/: material de diseño (fuente, Next no lo sirve)

- `origen/logotipo.png`: logo oficial de la promoción (2000×2000, fondo blanco), tal como lo entregó Jair.
- `fuentes/`: tipografías libres (SIL OFL, con su `OFL-*.txt`). `Anton` (títulos) y `Montserrat` (texto). El navegador no las carga de aquí: `app/fonts/*.woff2` son subconjuntos latinos de estas.
- `origen/logo-transparente-1024.png`: el logo con el blanco convertido en transparencia, a 1024 px (provisional). `scripts/generar-iconos.cjs` saca de él `public/brand/logo-transparente.png` (256 px, el que se muestra a 44–64 px), `app/icon.png` y `app/apple-icon.png`.
- `scripts/preparar-banderas.cjs`: descarga las banderas de Wikimedia Commons y las deja en `public/banderas/` (WebP de 168×112). Para un país nuevo: una línea en el script, correrlo y poner `banderas/<archivo>` en el campo «Bandera» del país (admin).

- `extraidos/trofeo.png`: trofeo del póster (con borde blanco tipo sticker, borde inferior recto). De él sale `public/brand/trofeo.webp` (portada, anclado al borde inferior de la banda).
- `origen/olim-post.png`: patrón del brand de Jair (fondo del póster de redes, 1080×1350, pasteles casi blancos). `scripts/preparar-patron.cjs` lo convierte en `public/brand/patron-26.webp` (contraste marcado, para bandas oscuras) y `patron-26-claro.webp` (suave, para el fondo claro), espejados en vertical. La web los multiplica sobre el color de cada sección.
- `public/brand/patron-lamina.svg`: formas geométricas dibujadas a mano para los bordes de la lámina (aproximan los gráficos de Jair; si pasa el original, se reemplaza).

## Pendientes

- El logo transparente es provisional (blanco convertido en transparencia). Si llega el SVG o PNG transparente oficial, reemplaza `origen/logo-transparente-1024.png` y se corre `generar-iconos.cjs`.
- Los títulos del póster usan **Extenda 30 Deca** (Canva), sin licencia web confirmada; Anton la sustituye.
- Regenerar el subconjunto de una fuente: `pip install fonttools brotli`, luego
  `pyftsubset assets/fuentes/Anton-Regular.ttf --unicodes="U+0020-007E,U+00A0-00FF,U+2013-2014,U+2018-201E,U+2022,U+2026,U+20AC" --flavor=woff2 --output-file=app/fonts/Anton-latin.woff2`
  (para Montserrat agregar `--layout-features='kern,liga,tnum,lnum,case'`).

## Colores (medidos sobre el logo y el póster)

Viven como tokens en `app/estilos/01-tokens-y-base.css`: `bosque-700 #256117` («OLIMPIADAS»), `bosque-600 #356e1d` (banda), `hoja #83ac55`, `azul #3c7470`, `lima #dae423` (logo), `lima-titulo #b6ce20` («INGENIERÍA»). `bosque-950 #0f2f0a` y `bosque-800 #1b4a10` son oscurecidos de bosque para barra y marcador.
