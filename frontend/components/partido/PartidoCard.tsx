import Link from 'next/link'
import type { Partido } from '@/lib/api'
import { DEPORTE, GENERO, fechaHora } from '@/lib/comun/formato'
import { IconoDeporte } from '@/components/iconos/IconoDeporte'
import { IconoSede } from '@/components/iconos/IconoSede'
import { Lado } from './Lado'
import { RelojPartido } from './RelojPartido'
import { relojEnVivo } from '@/lib/partido/reloj'
import { esFinal } from '@/lib/competicion/llaves'
import { resumen } from '@/lib/partido/marcador'

// A la derecha de los dos equipos apilados: «VS» si aún no empieza, «W.O.», o el tanteo de cada uno en la fila de su equipo.
function Tanteo({ partido: p }: { partido: Partido }) {
  const m = resumen(p)
  const sinTanteo = p.estado === 'programado' || m.a === null
  return (
    <>
      <div className="marcador">
        {sinTanteo ? <span className="marcador-unico">{p.estado === 'programado' ? 'vs' : m.nota}</span> : <><span>{m.a}</span><span>{m.b}</span></>}
      </div>
      {!sinTanteo && m.nota && <small className="marcador-nota">{m.nota}</small>}
    </>
  )
}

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
        <Lado equipo={p.equipo_b} gana={!!p.equipo_b && p.ganador === p.equipo_b.id} />
        <Tanteo partido={p} />
      </div>
    </Link>
  )
}
