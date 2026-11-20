/*
  Añadir inhabilitación (Mesa): país → equipo → jugador. Los jugadores vienen agrupados por equipo (`optgroup` con su país y su equipo); al elegir el país
  el equipo ofrece solo los de ese país, y al elegir el equipo el jugador ofrece solo los de ese equipo. Sin JS se elige el jugador de la lista agrupada.
*/

export function iniciarInhabilitar() {
  document.querySelectorAll('[data-inhabilitar]').forEach((form) => {
    const pais = form.querySelector('[data-sel-pais]')
    const equipo = form.querySelector('[data-sel-equipo]')
    const jugador = form.querySelector('[data-sel-jugador]')
    if (!pais || !equipo || !jugador) return
    const opcionesEquipo = [...equipo.querySelectorAll('option[data-pais]')]
    const grupos = [...jugador.querySelectorAll('optgroup')]
    const vacioJugador = jugador.querySelector('option[value=""]')
    const sinJugadores = document.createElement('option')
    sinJugadores.disabled = true
    sinJugadores.textContent = 'No hay jugadores registrados aquí'
    function filtrar(cambio) {
      if (cambio === 'pais') {
        const visibles = opcionesEquipo.filter((o) => !pais.value || o.dataset.pais === pais.value)
        equipo.replaceChildren(equipo.querySelector('option[value=""]'), ...visibles)
        // Un país con un solo equipo (un solo deporte): ya queda elegido.
        equipo.value = pais.value && visibles.length === 1 ? visibles[0].value : ''
      }
      const visibles = grupos.filter((g) => (!pais.value || g.dataset.pais === pais.value) && (!equipo.value || g.dataset.equipo === equipo.value))
      jugador.replaceChildren(vacioJugador, ...(visibles.length ? visibles : [sinJugadores]))
      jugador.value = ''
    }
    pais.addEventListener('change', () => filtrar('pais'))
    equipo.addEventListener('change', () => filtrar('equipo'))
  })
}
