/*
  Llaves de la eliminatoria en el celular (Competición): el botón de una fase (`[data-llave-fase]`) muestra solo los cruces de esa fase
  (`[data-llave-panel]`).
*/

export function iniciarLlaves() {
  document.addEventListener('click', (e) => {
    const boton = e.target.closest('[data-llave-fase]')
    const raiz = boton && boton.closest('[data-llave]')
    if (!raiz) return
    raiz.querySelectorAll('[data-llave-fase]').forEach((b) => (b === boton ? b.setAttribute('aria-current', 'true') : b.removeAttribute('aria-current')))
    raiz.querySelectorAll('[data-llave-panel]').forEach((p) => { p.hidden = p.dataset.llavePanel !== boton.dataset.llaveFase })
  })
}
