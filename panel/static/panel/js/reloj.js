/*
  Los relojes de fútbol (`[data-reloj]`, con sus marcas y la hora del servidor) se mueven cada segundo: dos tiempos de 15 minutos con segundos (07:32) y,
  pasado el tiempo sin que la Mesa lo finalice, tiempo adicional (15+00:30…). Es la misma regla de `torneo/reloj.py` y `frontend/lib/partido/reloj.ts`.
*/

const MINUTOS_POR_TIEMPO = 15

/** El texto del reloj en `ahora` (ms): «07:32», «15+00:30» (tiempo adicional) o «Entretiempo». Misma regla que `torneo/reloj.py`. */
function textoDelReloj(r, ahora) {
  const hora = (t) => (t ? Date.parse(t) : null)
  if (!r.inicio_1t) return ''
  if (!r.inicio_2t && r.fin_1t && !r.fin) return 'Entretiempo'
  const segundo = !!r.inicio_2t
  const desde = hora(segundo ? r.inicio_2t : r.inicio_1t)
  const hasta = (segundo ? hora(r.fin) : hora(r.fin_1t) ?? hora(r.fin)) ?? ahora
  const base = segundo ? MINUTOS_POR_TIEMPO : 0
  const segundos = Math.max(0, Math.floor((hasta - desde) / 1000))
  const dos = (n) => String(n).padStart(2, '0')
  if (segundos < MINUTOS_POR_TIEMPO * 60) {
    const total = base * 60 + segundos
    return `${dos(Math.floor(total / 60))}:${dos(total % 60)}`
  }
  const extra = segundos - MINUTOS_POR_TIEMPO * 60
  return `${base + MINUTOS_POR_TIEMPO}+${dos(Math.floor(extra / 60))}:${dos(extra % 60)}`
}

export function moverRelojes() {
  document.querySelectorAll('[data-reloj]').forEach((reloj) => {
    try {
      // La hora del servidor viene con la página: el reloj no depende de que este equipo tenga la hora bien puesta.
      reloj.datosDelReloj ||= { ...JSON.parse(reloj.dataset.reloj), llegada: Date.now() }
      const { reloj: marcas, ahora, llegada } = reloj.datosDelReloj
      const texto = reloj.querySelector('[data-reloj-texto]')
      const nuevo = textoDelReloj(marcas, ahora + (Date.now() - llegada))
      if (texto && nuevo && texto.textContent !== nuevo) texto.textContent = nuevo
    } catch {
      /* datos ilegibles: se queda el texto que trajo el servidor */
    }
  })
}

export function iniciarRelojes() {
  setInterval(moverRelojes, 1000)
}
