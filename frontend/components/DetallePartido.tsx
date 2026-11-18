import { buscarJugador, hayAlineacion, marcasPorJugador, momento, momentoCorto, type Marca } from '@/lib/alineacion'
import type { AlineacionEquipo, Equipo, Incidencia, Jugador, PartidoDetalle } from '@/lib/api'
import { INCIDENCIA } from '@/lib/formato'
import { IconoIncidencia } from './IconoIncidencia'

// Lo que se ve dentro de un partido de fútbol o de vóley: de un lado las alineaciones de los dos equipos (titulares y
// suplentes; cada jugador con el ícono y el momento de sus goles, tarjetas y cambios) y del otro las incidencias en orden.
export function DetallePartido({ partido: p, incidencias }: { partido: PartidoDetalle; incidencias: Incidencia[] }) {
  return (
    <div className="partido-detalle">
      <Alineaciones partido={p} incidencias={incidencias} />
      <Incidencias partido={p} incidencias={incidencias} />
    </div>
  )
}

function Alineaciones({ partido: p, incidencias }: { partido: PartidoDetalle; incidencias: Incidencia[] }) {
  const marcas = marcasPorJugador(incidencias)
  return (
    <section>
      <h2>Alineaciones</h2>
      {hayAlineacion(p.alineacion.A) || hayAlineacion(p.alineacion.B) ? (
        <div className="alineaciones">
          <EquipoAlineado equipo={p.equipo_a} alineacion={p.alineacion.A} marcas={marcas} />
          <EquipoAlineado equipo={p.equipo_b} alineacion={p.alineacion.B} marcas={marcas} />
        </div>
      ) : (
        <p className="vacio">La alineación aún no está registrada.</p>
      )}
    </section>
  )
}

function EquipoAlineado({ equipo, alineacion, marcas }: {
  equipo: Equipo
  alineacion: AlineacionEquipo
  marcas: Map<number, Marca[]>
}) {
  return (
    <div className="alineacion">
      <h3>{equipo.pais.nombre}</h3>
      {hayAlineacion(alineacion) ? (
        <>
          <Jugadores titulo="Titulares" jugadores={alineacion.titulares} marcas={marcas} />
          <Jugadores titulo="Suplentes" jugadores={alineacion.suplentes} marcas={marcas} />
        </>
      ) : (
        <p className="vacio">Sin alineación.</p>
      )}
    </div>
  )
}

function Jugadores({ titulo, jugadores, marcas }: { titulo: string; jugadores: Jugador[]; marcas: Map<number, Marca[]> }) {
  if (!jugadores.length) return null
  return (
    <>
      <h4>{titulo}</h4>
      <ul className="jugadores">
        {jugadores.map((j) => (
          <li key={j.id}>
            <span className="dorsal">{j.dorsal ?? '–'}</span>
            <span className="jugador-nombre">{j.nombre}</span>
            <span className="sucesos">
              {(marcas.get(j.id) ?? []).map(({ incidencia: i, entra }, n) => (
                <span key={n} className="suceso">
                  <IconoIncidencia tipo={i.tipo} papel={i.tipo === 'CAMBIO' ? (entra ? 'entra' : 'sale') : undefined} />
                  {momentoCorto(i)}
                </span>
              ))}
            </span>
          </li>
        ))}
      </ul>
    </>
  )
}

function Incidencias({ partido: p, incidencias }: { partido: PartidoDetalle; incidencias: Incidencia[] }) {
  return (
    <section>
      <h2>Incidencias</h2>
      {incidencias.length ? (
        <ul className={`lista${p.fase_grupo.deporte === 'voley' ? ' con-set' : ''}`}>
          {incidencias.map((i, n) => {
            const alineacion = p.alineacion[i.equipo]
            const pais = (i.equipo === 'A' ? p.equipo_a : p.equipo_b).pais.nombre
            const jugador = buscarJugador(alineacion, i.jugador)
            const entra = buscarJugador(alineacion, i.entra)
            const cuando = momento(i)
            return (
              <li key={n}>
                <span>
                  {cuando.principal}
                  {cuando.detalle && <small>{cuando.detalle}</small>}
                </span>
                <div className="incidencia-fila">
                  <IconoIncidencia tipo={i.tipo} />
                  <div>
                    <strong>{INCIDENCIA[i.tipo]}</strong>
                    <span className="suave"> · {jugador && i.tipo !== 'CAMBIO' ? `${jugador.nombre} · ` : ''}{pais}</span>
                    {i.tipo === 'CAMBIO' && (
                      <div className="cambio">
                        <span><IconoIncidencia tipo="CAMBIO" papel="sale" tamano={14} /> {jugador?.nombre ?? '—'}</span>
                        <span><IconoIncidencia tipo="CAMBIO" papel="entra" tamano={14} /> {entra?.nombre ?? '—'}</span>
                      </div>
                    )}
                  </div>
                </div>
              </li>
            )
          })}
        </ul>
      ) : (
        <p className="vacio">Sin incidencias registradas.</p>
      )}
    </section>
  )
}
