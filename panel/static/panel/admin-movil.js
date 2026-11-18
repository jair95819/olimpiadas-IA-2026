/*
  Admin en el celular: cada fila de una lista o de un inline en tabla se ve como una tarjeta («Sede: Cancha de fútbol»).
  El CSS (admin.css, bajo 768px) usa la etiqueta que este archivo pone en cada celda con el título de su columna.
  En escritorio no cambia nada: las tablas siguen siendo tablas.
*/
(() => {
  function etiquetar(tabla) {
    const titulos = {}
    let ultimo = ''
    tabla.querySelectorAll('thead th').forEach((th) => {
      const texto = (th.querySelector('.text')?.textContent ?? th.textContent).trim().replace(/\s+/g, ' ')
      ultimo = texto
      // La columna `column-sede` del encabezado se corresponde con las celdas `field-sede`.
      const clase = [...th.classList].find((c) => c.startsWith('column-'))
      if (clase && texto) titulos[clase.slice('column-'.length)] = texto
    })
    tabla.querySelectorAll('tbody tr').forEach((fila) => {
      fila.querySelectorAll(':scope > td').forEach((celda) => {
        const clase = [...celda.classList].find((c) => c.startsWith('field-'))
        // La celda de «¿Eliminar?» de un inline es la última columna y no trae clase de campo.
        const titulo = clase ? titulos[clase.slice('field-'.length)] : celda.classList.contains('delete') ? ultimo : ''
        if (titulo) celda.dataset.etiqueta = titulo
      })
    })
  }

  document.addEventListener('DOMContentLoaded', () => {
    document.querySelectorAll('#result_list, .tabular.inline-related table').forEach(etiquetar)
  })
})()
