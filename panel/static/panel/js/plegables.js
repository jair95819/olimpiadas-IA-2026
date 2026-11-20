/*
  Lo que se pliega y se despliega:
  - Los `<details data-recordar="clave">` (equipos de la Alineación, fases de la Competición) recuerdan en la sesión si quedaron abiertos o plegados;
    uno con errores de formulario se abre siempre.
  - La × de un formulario plegable (`<button data-cerrar-details>`) lo cierra.
  - Los desplegables de filtro (`details.filtro-desplegable`) se cierran al tocar fuera o con Escape (al elegir una opción la página se recarga sola).
*/

/** Los `<details data-recordar>` vuelven a como los dejó la persona en esta sesión del navegador (sessionStorage; si no hay, quedan como llegaron). */
export function iniciarRecordados() {
  document.querySelectorAll('details[data-recordar]').forEach((d) => {
    if (d.dataset.listo) return
    d.dataset.listo = '1'
    const clave = `panel:${d.dataset.recordar}`
    try {
      const guardado = sessionStorage.getItem(clave)
      if (guardado === '0') d.removeAttribute('open')
      else if (guardado === '1') d.setAttribute('open', '')
    } catch { /* sin almacenamiento: queda como llegó */ }
    if (d.querySelector('.errorlist, .con-error')) d.setAttribute('open', '') // lo que falló no se esconde
    d.addEventListener('toggle', () => {
      try { sessionStorage.setItem(clave, d.open ? '1' : '0') } catch { /* nada */ }
    })
  })
}

export function iniciarPlegables() {
  // La × de un formulario plegable: lo cierra
  document.addEventListener('click', (e) => {
    const boton = e.target.closest('[data-cerrar-details]')
    const d = boton && boton.closest('details')
    if (!d) return
    d.removeAttribute('open')
    d.querySelector('summary')?.focus()
  })

  // Desplegables de filtro: se cierran al tocar fuera o con Escape
  document.addEventListener('click', (e) => {
    document.querySelectorAll('details.filtro-desplegable[open]').forEach((d) => {
      if (!d.contains(e.target)) d.removeAttribute('open')
    })
  })
  document.addEventListener('keydown', (e) => {
    if (e.key !== 'Escape') return
    document.querySelectorAll('details.filtro-desplegable[open]').forEach((d) => d.removeAttribute('open'))
  })
}
