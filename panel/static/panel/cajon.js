/*
  Cajón lateral del celular (panel y admin). El botón `[data-cajon-abrir]` lo abre; se cierra con la X, tocando el fondo,
  con Escape, al elegir un enlace o si la ventana se ensancha hasta el modo escritorio (`data-cajon-desde`, en px).
  Mientras está abierto, el foco no sale de él y la página de atrás no se desplaza.
*/
(() => {
  const burger = document.querySelector('[data-cajon-abrir]')
  const cajon = document.getElementById('cajon')
  const fondo = document.querySelector('.cajon-fondo')
  if (!burger || !cajon || !fondo) return

  let desplazamientoAnterior = ''
  const abierto = () => !cajon.hidden

  function abrir() {
    desplazamientoAnterior = document.body.style.overflow
    document.body.style.overflow = 'hidden'
    fondo.hidden = false
    cajon.hidden = false
    burger.setAttribute('aria-expanded', 'true')
    cajon.querySelector('[data-cajon-cerrar]')?.focus()
  }

  function cerrar(devolverFoco = false) {
    if (!abierto()) return
    cajon.hidden = true
    fondo.hidden = true
    document.body.style.overflow = desplazamientoAnterior
    burger.setAttribute('aria-expanded', 'false')
    if (devolverFoco) burger.focus()
  }

  burger.addEventListener('click', abrir)
  document.addEventListener('click', (e) => {
    if (!abierto()) return
    if (e.target.closest('[data-cajon-cerrar]')) cerrar(true)
    else if (e.target.closest('#cajon a[href]')) cerrar() // el enlace a la misma página no recarga: se cierra con el clic
  })

  document.addEventListener('keydown', (e) => {
    if (!abierto()) return
    if (e.key === 'Escape') return cerrar(true)
    if (e.key !== 'Tab') return
    const focos = [...cajon.querySelectorAll('a[href], button')]
    const primero = focos[0]
    const ultimo = focos[focos.length - 1]
    if (e.shiftKey && document.activeElement === primero) {
      e.preventDefault()
      ultimo.focus()
    } else if (!e.shiftKey && document.activeElement === ultimo) {
      e.preventDefault()
      primero.focus()
    }
  })

  // Si la ventana se ensancha hasta el modo escritorio, el cajón sobra.
  const ancho = window.matchMedia(`(min-width: ${burger.dataset.cajonDesde || 900}px)`)
  ancho.addEventListener('change', () => {
    if (ancho.matches) cerrar()
  })
  window.addEventListener('pageshow', () => cerrar()) // volver con «atrás» no debe dejar el cajón abierto
})()
