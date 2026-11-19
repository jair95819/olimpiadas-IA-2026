import Link from 'next/link'
import type { Partido } from '@/lib/api'
import { DEPORTE, GENERO, fechaHora } from '@/lib/formato'
import { IconoDeporte } from './IconoDeporte'
import { IconoSede } from './IconoSede'
import { Lado } from './Lado'
import { Marcador } from './Marcador'
import { RelojPartido } from './RelojPartido'
import { relojEnVivo } from '@/lib/reloj'
import { esFinal } from '@/lib/llaves'

// La línea pequeña de arriba (`partido-meta`) dice fase, día y hora, y la sede si ya se sabe.
// `conDeporte` pone arriba la etiqueta «Fútbol masculino» (la portada mezcla deportes; en una categoría ya se sabe).
export function PartidoCard({ partido: p, conDeporte }: { partido: Partido; conDeporte?: boolean }) {
  const { deporte, genero } = p.fase_grupo
  const reloj = relojEnVivo(p)
  const final = esFinal(p.fase_grupo)
  return (
    <Link href={`/partido/${p.id}`} className={`partido${final ? ' es-final' : ''}`}>
      {conDeporte && (
        <span className="partido-deporte">
          <IconoDeporte deporte={deporte} />
          {DEPORTE[deporte]} {GENERO[genero].toLowerCase()}
        </span>
      )}
      <div className="partido-meta">
        <span>
          {p.fase_grupo.nombre} · {fechaHora(p.fecha_hora)}
          {p.sede && <><span className="meta-punto"> · </span><span className="meta-sede"><IconoSede tamano={12} />{p.sede}</span></>}
        </span>
        {p.estado === 'en_vivo' && (
          <span className="estado vivo">
            En vivo{reloj && <RelojPartido reloj={reloj} ahora={Date.now()} compacto />}
          </span>
        )}
        {p.estado === 'finalizado' && <span className="estado">Finalizado</span>}
        {final && <span className="distintivo-final">Final</span>}
      </div>
      <div className="partido-equipos">
        <Lado equipo={p.equipo_a} gana={!!p.equipo_a && p.ganador === p.equipo_a.id} />
        <Marcador partido={p} />
        <Lado equipo={p.equipo_b} derecha gana={!!p.equipo_b && p.ganador === p.equipo_b.id} />
      </div>
    </Link>
  )
}
