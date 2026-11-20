import type { Partido } from '@/lib/api'
import { fechaHora } from '@/lib/comun/formato'
import type { Cruce } from '@/lib/competicion/llaves'
import { resumen } from '@/lib/partido/marcador'

// Lo que se muestra a la derecha del equipo: goles o sets, o W.O. si ganó por walkover.
export function puntosDe(p: Partido | null, equipoId: number): string | null {
  if (!p || p.estado === 'programado') return null
  const m = resumen(p)
  if (m.a === null) return p.ganador === equipoId ? 'W.O.' : null
  return String(p.equipo_a?.id === equipoId ? m.a : m.b)
}

// Lo que va arriba de un cruce: En vivo, Finalizado o la hora.
export function Estado({ cruce }: { cruce: Cruce }) {
  const p = cruce.partido
  if (!p) return cruce.a.equipo && cruce.b.equipo ? <span>Por programar</span> : null
  if (p.estado === 'en_vivo') return <span className="estado vivo">En vivo</span>
  if (p.estado === 'finalizado') return <span>Finalizado</span>
  return <span>{fechaHora(p.fecha_hora)}</span>
}
