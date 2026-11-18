import { notFound } from 'next/navigation'
import { AutoRefresh } from '@/components/AutoRefresh'
import { DetallePartido, PartidoPorJugar } from '@/components/DetallePartido'
import { Forma } from '@/components/Forma'
import { IconoSede } from '@/components/IconoSede'
import { Lado } from '@/components/Lado'
import { Marcador } from '@/components/Marcador'
import { api, type DetalleFutbol, type DetalleVoley, type Partido, type PartidoDetalle } from '@/lib/api'
import { DEPORTE, GENERO, fechaHora } from '@/lib/formato'
import { rachaDe } from '@/lib/forma'
import { esWalkover } from '@/lib/marcador'

export default async function PartidoPagina({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params
  const p = await api.partido(id)
  if (!p) notFound()

  const { fase_grupo: fase } = p
  // Cómo llega cada equipo: sus últimos 3 partidos terminados antes de este.
  const categoria = await api.partidos({ disciplina: fase.disciplina, genero: fase.genero })
  const forma = (equipo: Partido['equipo_a']) => (equipo ? <Forma racha={rachaDe(equipo.id, categoria, { antesDe: p.fecha_hora })} /> : undefined)
  const nombre = (lado: 'A' | 'B') => (lado === 'A' ? p.equipo_a : p.equipo_b)?.pais.nombre ?? 'Por definir'

  return (
    <>
      <p className="suave">
        {DEPORTE[fase.deporte]} {GENERO[fase.genero].toLowerCase()} · {fase.nombre} · {fechaHora(p.fecha_hora)}
        {p.estado === 'en_vivo' && <> · <span className="estado vivo">En vivo</span></>}
        {p.estado === 'finalizado' && <> · Finalizado</>}
      </p>

      <div className="panel">
        <p className={`partido-sede${p.sede ? '' : ' sin-sede'}`}>
          <IconoSede tamano={18} />
          {p.sede || 'Sede por definir'}
        </p>
        <div className="partido-equipos">
          <Lado equipo={p.equipo_a} gana={!!p.equipo_a && p.ganador === p.equipo_a.id} forma={forma(p.equipo_a)} />
          <Marcador partido={p} />
          <Lado equipo={p.equipo_b} derecha gana={!!p.equipo_b && p.ganador === p.equipo_b.id} forma={forma(p.equipo_b)} />
        </div>
      </div>

      <Resultado partido={p} nombre={nombre} />
      {p.estado === 'en_vivo' && <AutoRefresh segundos={10} />}
    </>
  )
}

function Resultado({ partido: p, nombre }: { partido: PartidoDetalle; nombre: (lado: 'A' | 'B') => string }) {
  const d = p.detalle

  if (esWalkover(d)) {
    return (
      <div className="aviso">
        <strong>Walkover: gana {nombre(d.walkover)}.</strong>
        {d.notas_arbitro && <p>{d.notas_arbitro}</p>}
      </div>
    )
  }

  if (p.estado === 'programado') return <PartidoPorJugar partido={p} />

  switch (p.fase_grupo.deporte) {
    case 'futbol': {
      const f = d as DetalleFutbol
      const penales = p.estado === 'finalizado' && p.ganador && f.goles_a === f.goles_b
      return (
        <>
          {penales && <div className="aviso"><strong>Definido por penales: gana {p.ganador === p.equipo_a?.id ? nombre('A') : nombre('B')}.</strong></div>}
          <DetallePartido partido={p} incidencias={f.incidencias} />
        </>
      )
    }
    case 'voley': {
      const v = d as DetalleVoley
      return (
        <>
          <Parciales filas={v.parciales.map((x) => [x.set, x.puntos_a, x.puntos_b])} partido={p} />
          <DetallePartido partido={p} incidencias={v.incidencias} />
        </>
      )
    }
  }
}

function Parciales({ filas, partido: p }: { filas: [number, number, number][]; partido: Partido }) {
  if (!filas.length) return <p className="vacio">Aún no hay puntos registrados.</p>
  return (
    <>
      <h2>Puntos por set</h2>
      <div className="tabla-scroll">
        <table>
          <thead>
            <tr><th>Set</th><th>{p.equipo_a?.pais.nombre}</th><th>{p.equipo_b?.pais.nombre}</th></tr>
          </thead>
          <tbody>
            {filas.map(([etiqueta, a, b]) => (
              <tr key={etiqueta}><td>{etiqueta}</td><td>{a}</td><td>{b}</td></tr>
            ))}
          </tbody>
        </table>
      </div>
    </>
  )
}
