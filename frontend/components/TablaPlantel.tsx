import type { Deporte, JugadorDePlantel } from '@/lib/api'

// El plantel de un equipo: dorsal, jugador, partidos jugados y, en fútbol, goles y asistencias (en vóley no existen).
export function TablaPlantel({ jugadores, deporte }: { jugadores: JugadorDePlantel[]; deporte: Deporte }) {
  const conGoles = deporte === 'futbol'
  return (
    <div className="tabla-scroll plantel">
      <table>
        <thead>
          <tr>
            <th>#</th>
            <th className="izq">JUGADOR</th>
            <th title="Partidos jugados">PJ</th>
            {conGoles && <th title="Goles">GOLES</th>}
            {conGoles && <th title="Asistencias">ASIST.</th>}
          </tr>
        </thead>
        <tbody>
          {jugadores.map((j) => (
            <tr key={j.id}>
              <td>{j.dorsal ?? '–'}</td>
              <td className="izq">{j.nombre}</td>
              <td>{j.partidos}</td>
              {conGoles && <td>{j.goles}</td>}
              {conGoles && <td>{j.asistencias}</td>}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}
