/*
  Los formularios con `data-rapido` se envían por fetch y la página se actualiza con la respuesta (el servidor responde con la misma página ya cambiada,
  con su aviso de «guardado» o de error). Sin este archivo siguen funcionando como envíos normales. El formulario del lector (`form[data-escaner]`)
  manda cada lectura a la cola del lector.
*/

import { avisar } from './avisos.js'
import { encolar, reemplazarRegiones } from './lector.js'
import { reemplazarMain } from './refresco.js'

export function iniciarFormularios() {
  document.addEventListener('submit', async (e) => {
    const lector = e.target.closest('form[data-escaner]')
    if (lector) {
      e.preventDefault()
      const campo = lector.querySelector('[data-escaner-input]')
      const codigo = campo.value.trim()
      campo.value = '' // vacío ya: el lector puede mandar el siguiente código sin esperar
      encolar(codigo)
      return
    }
    const form = e.target.closest('form[data-rapido]')
    if (!form) return
    e.preventDefault()
    const botones = [...form.querySelectorAll('button')]
    botones.forEach((b) => (b.disabled = true))
    try {
      const r = await fetch(form.action, {
        method: 'POST', body: new FormData(form, e.submitter), credentials: 'same-origin',
        headers: { 'X-Requested-With': 'fetch' },
      })
      if (new URL(r.url).pathname.startsWith('/panel/entrar')) return void (location.href = r.url) // la sesión venció
      if (!r.ok) throw new Error(`código ${r.status}`)
      const html = await r.text()
      // `data-regiones`: solo se cambian las zonas marcadas (en Validación la cámara no debe reiniciarse).
      if (form.hasAttribute('data-regiones')) reemplazarRegiones(new DOMParser().parseFromString(html, 'text/html'))
      else reemplazarMain(html)
    } catch (err) {
      botones.forEach((b) => (b.disabled = false))
      avisar(`No se pudo guardar (${err.message}). Revisa la conexión e inténtalo de nuevo.`)
    }
  })
}
