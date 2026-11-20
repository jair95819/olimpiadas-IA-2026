import type { Partido } from '@/lib/api'
import { resumen } from '@/lib/partido/marcador'

export function Marcador({ partido: p }: { partido: Partido }) {
  const m = resumen(p)
  if (p.estado === 'programado') return <div className="marcador">vs</div>
  if (m.a === null) return <div className="marcador">{m.nota}</div>
  return (
    <div className="marcador">
      {m.a} - {m.b}
      {m.nota && <small>{m.nota}</small>}
    </div>
  )
}
