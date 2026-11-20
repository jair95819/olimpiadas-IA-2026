import { buscarJugador, hayAlineacion, lineaDeTiempo, marcasPorJugador, momento, momentoCorto, type Marca } from '@/lib/partido/alineacion'
import type { AlineacionEquipo, Equipo, Incidencia, Jugador, PartidoDetalle, RelojFutbol } from '@/lib/api'
import { ANULADA, INCIDENCIA, RAZON_ANULACION } from '@/lib/comun/formato'
import { NombreEquipo } from '@/components/navegacion/Enlaces'
import { IconoIncidencia } from '@/components/iconos/IconoIncidencia'
import { IconoReloj } from '@/components/iconos/IconoReloj'

// Lo que se ve dentro de un partido de fútbol o de vóley: de un lado las alineaciones de los dos equipos (titulares y
// suplentes; cada jugador con el ícono y el momento de sus goles, tarjetas y cambios) y del otro las incidencias en orden.
// En fútbol, `reloj` pone entre las incidencias el inicio y el fin de cada tiempo.
export function DetallePartido({ partido: p, incidencias, reloj }: { partido: PartidoDetalle; incidencias: Incidencia[]; reloj?: RelojFutbol | null }) {
  return (
    <div className="partido-detalle">
      <Alineaciones partido={p} incidencias={incidencias} />
      <Incidencias partido={p} incidencias={incidencias} reloj={reloj} />
    </div>
  )
}

// Vista previa de un partido que aún no empieza: sus equipos pueden estar por definir y la alineación sin registrar,
// así que solo se muestra lo que ya existe (la alineación, si ya se cargó) y un aviso de qué falta.
export function PartidoPorJugar({ partido: p }: { partido: PartidoDetalle }) {
  if (hayAlineacion(p.alineacion.A) || hayAlineacion(p.alineacion.B)) return <Alineaciones partido={p} incidencias={[]} />
  return (
    <p className="vacio">
      {p.equipo_a && p.equipo_b
        ? 'El partido aún no empieza. La alineación aparecerá aquí cuando se registre.'
        : p.equipo_a || p.equipo_b
          ? 'Falta definir al otro equipo: se sabrá al terminar la fase anterior.'
          : 'Los equipos de este partido aún no están definidos: se sabrán al terminar la fase anterior.'}
    </p>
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
  equipo: Equipo | null
  alineacion: AlineacionEquipo
  marcas: Map<number, Marca[]>
}) {
  return (
    <div className="alineacion">
      <h3><NombreEquipo equipo={equipo} /></h3>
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

function Incidencias({ partido: p, incidencias, reloj }: { partido: PartidoDetalle; incidencias: Incidencia[]; reloj?: RelojFutbol | null }) {
  const filas = lineaDeTiempo(incidencias, reloj)
  return (
    <section>
      <h2>Incidencias</h2>
      {filas.length ? (
        <ul className={`lista${p.fase_grupo.deporte === 'voley' ? ' con-set' : ''}`}>
          {filas.map((fila, n) => {
            if ('hito' in fila) {
              // El reloj marca el inicio y el fin de cada tiempo
              return (
                <li key={n} className="hito">
                  <span>{fila.hito.texto}</span>
                  <div className="incidencia-fila">
                    <span className="incidencia incidencia-hito" aria-hidden="true"><IconoReloj tamano={16} /></span>
                    <strong>{fila.hito.etiqueta}</strong>
                  </div>
                </li>
              )
            }
            const i = fila.incidencia
            const alineacion = p.alineacion[i.equipo]
            const equipo = i.equipo === 'A' ? p.equipo_a : p.equipo_b
            const jugador = buscarJugador(alineacion, i.jugador)
            const entra = buscarJugador(alineacion, i.entra)
            const asistente = buscarJugador(alineacion, i.asistencia)
            const cuando = momento(i)
            const anulada = 'anulada' in i && i.anulada
            const anula = 'anula' in i ? i.anula : undefined
            const razon = 'razon' in i && i.razon ? RAZON_ANULACION[i.razon] : undefined
            return (
              <li key={n} className={anulada ? 'anulada' : undefined}>
                <span>
                  {cuando.principal}
                  {cuando.detalle && <small>{cuando.detalle}</small>}
                </span>
                <div className="incidencia-fila">
                  <IconoIncidencia tipo={i.tipo} />
                  <div>
                    <strong>{i.tipo === 'ANULACION' && anula ? ANULADA[anula] : INCIDENCIA[i.tipo]}</strong>
                    {anulada && <span className="sello-anulada">Anulada</span>}
                    <span className="suave"> · {jugador && i.tipo !== 'CAMBIO' ? `${jugador.nombre} · ` : ''}<NombreEquipo equipo={equipo} /></span>
                    {razon && <div className="suave razon">{razon}</div>}
                    {i.tipo === 'GOL' && asistente && <div className="suave asistencia">Asistencia: {asistente.nombre}</div>}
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
