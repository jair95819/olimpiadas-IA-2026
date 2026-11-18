import Link from 'next/link'
import type { Partido } from '@/lib/api'
import { DEPORTE, GENERO, fechaHora } from '@/lib/formato'
import { IconoDeporte } from './IconoDeporte'
import { Lado } from './Lado'
import { Marcador } from './Marcador'

// `conDeporte` pone arriba la etiqueta «Fútbol masculino» (la portada mezcla deportes; en una categoría ya se sabe).
export function PartidoCard({ partido: p, conDeporte }: { partido: Partido; conDeporte?: boolean }) {
  const { deporte, genero } = p.fase_grupo
  return (
    <Link href={`/partido/${p.id}`} className="partido">
      {conDeporte && (
        <span className="partido-deporte">
          <IconoDeporte deporte={deporte} />
          {DEPORTE[deporte]} {GENERO[genero].toLowerCase()}
        </span>
      )}
      <div className="partido-meta">
        <span>{p.fase_grupo.nombre} · {fechaHora(p.fecha_hora)}</span>
        {p.estado === 'en_vivo' && <span className="estado vivo">En vivo</span>}
        {p.estado === 'finalizado' && <span className="estado">Finalizado</span>}
      </div>
      <div className="partido-equipos">
        <Lado equipo={p.equipo_a} gana={p.ganador === p.equipo_a.id} />
        <Marcador partido={p} />
        <Lado equipo={p.equipo_b} derecha gana={p.ganador === p.equipo_b.id} />
      </div>
    </Link>
  )
}
