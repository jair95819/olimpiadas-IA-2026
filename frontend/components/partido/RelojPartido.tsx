'use client'

import { useEffect, useState } from 'react'
import type { RelojFutbol } from '@/lib/api'
import { estadoReloj } from '@/lib/partido/reloj'

/**
 * El reloj de un partido de fútbol en vivo: «1T 23'», «15+2'», «Entretiempo»… Se mueve solo cada segundo.
 * `ahora` es la hora del servidor al armar la página (ms): así el reloj no depende de que este equipo tenga la hora bien
 * puesta. Con `compacto` es solo el minuto, para ir en la etiqueta «En vivo» de una tarjeta.
 */
export function RelojPartido({ reloj, ahora, compacto }: { reloj: RelojFutbol; ahora: number; compacto?: boolean }) {
  // Primero se pinta con la hora del servidor (lo mismo en el servidor y en el navegador) y luego corre.
  const [ms, setMs] = useState(ahora)
  useEffect(() => {
    const llegada = Date.now()
    const mover = () => setMs(ahora + (Date.now() - llegada))
    mover()
    const id = setInterval(mover, 1000)
    return () => clearInterval(id)
  }, [ahora])

  const e = estadoReloj(reloj, ms)
  if (!e.texto) return null
  if (compacto) return <span className="reloj-mini"> · {e.texto}</span>
  return (
    <div className="reloj-partido" role="timer" aria-label="Reloj del partido">
      {e.periodo !== 'entretiempo' && <span className="reloj-periodo">{e.etiqueta}</span>}
      <strong className="reloj-texto">{e.texto}</strong>
      {e.anunciado > 0 && <span className="reloj-anuncio" title="Tiempo adicional que anunció el árbitro">Adicional +{e.anunciado}</span>}
    </div>
  )
}
