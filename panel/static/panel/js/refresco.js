/*
  Las páginas con `data-refrescar="<segundos>"` (la lista de partidos, los cambios por registrar) se actualizan solas, salvo que la persona esté escribiendo
  o tenga una ventana abierta. El <main> se reemplaza por el de la respuesta (misma estructura, datos nuevos), sin cerrar las listas «Ver más» abiertas, sin
  cerrar el panel de filtros del celular (`input.filtros-chk`) y sin mover las filas que se deslizan.
*/

import { mostrarAvisos } from './avisos.js'
import { iniciarDeslizables, posicionesDeslizables } from './desliza.js'
import { enfocarLector } from './lector.js'
import { iniciarRecordados } from './plegables.js'

/** Reemplaza el <main> por el de la respuesta y vuelve a conectar lo que el reemplazo se llevó. */
export function reemplazarMain(html) {
  const doc = new DOMParser().parseFromString(html, 'text/html')
  const nuevo = doc.querySelector('main')
  if (!nuevo) throw new Error('respuesta sin contenido')
  const abiertas = [...document.querySelectorAll('details[id][open]')].map((d) => d.id)
  const filtros = [...document.querySelectorAll('input.filtros-chk:checked')].map((c) => c.id)
  const desplazadas = posicionesDeslizables()
  document.querySelector('main').replaceWith(nuevo)
  document.title = doc.title
  abiertas.forEach((id) => document.getElementById(id)?.setAttribute('open', ''))
  filtros.forEach((id) => { const c = document.getElementById(id); if (c) c.checked = true })
  iniciarDeslizables(desplazadas)
  iniciarRecordados()
  mostrarAvisos()
  enfocarLector()
}

export function iniciarRefresco() {
  // Páginas que se actualizan solas, salvo que la persona esté escribiendo o tenga una ventana abierta.
  let ultimo = Date.now()
  setInterval(async () => {
    const main = document.querySelector('main[data-refrescar]')
    if (!main || document.hidden || document.querySelector('dialog[open]')) return
    if (Date.now() - ultimo < Number(main.dataset.refrescar) * 1000) return
    if (main.contains(document.activeElement) && document.activeElement.matches('input, select, textarea')) return
    ultimo = Date.now()
    try {
      const r = await fetch(location.href, { credentials: 'same-origin', headers: { 'X-Requested-With': 'fetch' } })
      if (r.ok && !new URL(r.url).pathname.startsWith('/panel/entrar')) reemplazarMain(await r.text())
    } catch {
      /* sin conexión: se reintenta en el próximo ciclo */
    }
  }, 2000)
}
