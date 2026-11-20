/*
  Avisos (pop-ups) arriba a la derecha: los de éxito se cierran solos a los 5 segundos y los de error o advertencia esperan a que se cierren con la ×.
  Se pasan a un contenedor fuera del <main>, así la actualización automática no los quita.
*/

function contenedorDeAvisos() {
  let caja = document.getElementById('avisos')
  if (!caja) {
    caja = document.createElement('div')
    caja.id = 'avisos'
    caja.className = 'avisos'
    caja.setAttribute('role', 'status')
    document.body.append(caja)
  }
  return caja
}

/** Hace que un aviso se pueda cerrar con la × y, si trae `data-cierra` (ms), que se cierre solo. */
function programarAviso(aviso) {
  if (aviso.dataset.listo) return
  aviso.dataset.listo = '1'
  const cerrar = () => {
    aviso.classList.add('sale')
    setTimeout(() => aviso.remove(), 250)
  }
  aviso.querySelector('.aviso-cerrar')?.addEventListener('click', cerrar)
  const ms = Number(aviso.dataset.cierra)
  if (ms) setTimeout(cerrar, ms)
}

/** Pasa los avisos que trae la página al contenedor fijo y los programa. */
export function mostrarAvisos() {
  document.querySelectorAll('main .avisos').forEach((trae) => {
    trae.querySelectorAll('.aviso-flotante').forEach((aviso) => {
      contenedorDeAvisos().append(aviso)
      programarAviso(aviso)
    })
    trae.remove()
  })
}

/** Un aviso de error armado en el navegador (por ejemplo, cuando falla un envío por fetch). */
export function avisar(texto) {
  const aviso = document.createElement('div')
  aviso.className = 'aviso-flotante error'
  const mensaje = document.createElement('span')
  mensaje.textContent = texto
  const cerrar = document.createElement('button')
  cerrar.type = 'button'
  cerrar.className = 'aviso-cerrar'
  cerrar.setAttribute('aria-label', 'Cerrar aviso')
  cerrar.textContent = '×'
  aviso.append(mensaje, cerrar)
  contenedorDeAvisos().append(aviso)
  programarAviso(aviso)
}
