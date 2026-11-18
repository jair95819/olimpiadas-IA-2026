import { notFound } from 'next/navigation'
import { AutoRefresh } from '@/components/AutoRefresh'
import { Lado } from '@/components/Lado'
import { Marcador } from '@/components/Marcador'
import { api, type DetalleFutbol, type DetalleVoley, type Incidencia, type Partido } from '@/lib/api'
import { DEPORTE, GENERO, fechaHora } from '@/lib/formato'
import { esWalkover } from '@/lib/marcador'

const TIPO_INCIDENCIA: Record<Incidencia['tipo'], string> = {
  GOL: 'Gol',
  AUTOGOL: 'Autogol',
  PENAL: 'Gol de penal',
  AMARILLA: 'Tarjeta amarilla',
  ROJA: 'Tarjeta roja',
}

export default async function PartidoPagina({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params
  const p = await api.partido(id)
  if (!p) notFound()

  const { fase_grupo: fase } = p
  const nombre = (lado: 'A' | 'B') => (lado === 'A' ? p.equipo_a : p.equipo_b).pais.nombre

  return (
    <>
      <p className="suave">
        {DEPORTE[fase.deporte]} {GENERO[fase.genero].toLowerCase()} · {fase.nombre} · {fechaHora(p.fecha_hora)}
        {p.estado === 'en_vivo' && <> · <span className="estado vivo">En vivo</span></>}
        {p.estado === 'finalizado' && <> · Finalizado</>}
      </p>

      <div className="panel">
        <div className="partido-equipos">
          <Lado equipo={p.equipo_a} gana={p.ganador === p.equipo_a.id} />
          <Marcador partido={p} />
          <Lado equipo={p.equipo_b} derecha gana={p.ganador === p.equipo_b.id} />
        </div>
      </div>

      <Resultado partido={p} nombre={nombre} />
      {p.estado === 'en_vivo' && <AutoRefresh segundos={10} />}
    </>
  )
}

function Resultado({ partido: p, nombre }: { partido: Partido; nombre: (lado: 'A' | 'B') => string }) {
  const d = p.detalle

  if (esWalkover(d)) {
    return (
      <div className="aviso">
        <strong>Walkover: gana {nombre(d.walkover)}.</strong>
        {d.notas_arbitro && <p>{d.notas_arbitro}</p>}
      </div>
    )
  }

  switch (p.fase_grupo.deporte) {
    case 'futbol': {
      const f = d as DetalleFutbol
      const penales = p.estado === 'finalizado' && p.ganador && f.goles_a === f.goles_b
      return (
        <>
          {penales && <div className="aviso"><strong>Definido por penales: gana {p.ganador === p.equipo_a.id ? nombre('A') : nombre('B')}.</strong></div>}
          <h2>Incidencias</h2>
          {f.incidencias.length ? (
            <ul className="lista">
              {f.incidencias.map((i, n) => (
                <li key={n}>
                  <span>{i.minuto}&apos;</span>
                  <span>{TIPO_INCIDENCIA[i.tipo]} · {i.jugador ? `${i.jugador} · ` : ''}{nombre(i.equipo)}</span>
                </li>
              ))}
            </ul>
          ) : (
            <p className="vacio">Sin incidencias registradas.</p>
          )}
        </>
      )
    }
    case 'voley': {
      const v = d as DetalleVoley
      return <Parciales filas={v.parciales.map((x) => [x.set, x.puntos_a, x.puntos_b])} partido={p} />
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
            <tr><th>Set</th><th>{p.equipo_a.pais.nombre}</th><th>{p.equipo_b.pais.nombre}</th></tr>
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
