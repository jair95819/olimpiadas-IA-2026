/*
  Las filas `[data-desliza]` (pestañas de un partido, deporte de la Mesa, vistas de la Competición) van siempre en una sola fila: si no caben se
  deslizan y una flecha tenue (`mas-izq` / `mas-der`) avisa que hay más opciones hacia ese lado. La opción elegida queda a la vista.
*/

/** Dónde estaba cada fila deslizable, para devolverla ahí cuando la página se actualiza sola. */
export function posicionesDeslizables() {
  return [...document.querySelectorAll('[data-desliza] > nav')].map((n) => n.scrollLeft)
}

/** Marca cada fila `[data-desliza]` con `mas-izq` / `mas-der` según le quede por mostrar a cada lado, y conecta sus flechas.
 * `posiciones` (opcional) devuelve cada fila a donde estaba; si no, deja a la vista la opción elegida. */
export function iniciarDeslizables(posiciones = []) {
  document.querySelectorAll('[data-desliza]').forEach((caja, n) => {
    const fila = caja.querySelector('nav')
    if (!fila || caja.dataset.listo) return
    caja.dataset.listo = '1'
    const medir = () => {
      const sobra = fila.scrollWidth - fila.clientWidth
      caja.classList.toggle('mas-izq', fila.scrollLeft > 4)
      caja.classList.toggle('mas-der', fila.scrollLeft < sobra - 4)
    }
    const elegida = fila.querySelector('[aria-current]')
    if (posiciones[n] !== undefined) fila.scrollLeft = posiciones[n]
    else if (elegida) fila.scrollLeft = elegida.offsetLeft - (fila.clientWidth - elegida.offsetWidth) / 2
    fila.addEventListener('scroll', medir, { passive: true })
    new ResizeObserver(medir).observe(fila) // al girar el celular o cambiar el ancho (y al primer pintado)
    caja.querySelectorAll('[data-desliza-paso]').forEach((flecha) => {
      flecha.addEventListener('click', () => {
        fila.scrollBy({ left: Number(flecha.dataset.deslizaPaso) * fila.clientWidth * 0.7, behavior: 'smooth' })
      })
    })
    medir()
  })
}
