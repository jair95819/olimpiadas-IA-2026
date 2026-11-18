import type { FilaEstadistica } from '@/lib/api'
import type { TipoEstadistica } from '@/lib/estadisticas'

// Una tabla de jugadores con el mismo estilo que las posiciones: puesto, jugador, país y el total en lima.
export function TablaEstadistica({ filas, tipo }: { filas: FilaEstadistica[]; tipo: TipoEstadistica }) {
  if (!filas.length) return <p className="vacio">{tipo.vacio}</p>
  return (
    <div className="tabla-scroll">
      <table>
        <thead>
          <tr>
            <th>POS</th>
            <th className="izq">JUGADOR</th>
            <th className="izq">PAÍS</th>
            <th className="pts">{tipo.columna}</th>
          </tr>
        </thead>
        <tbody>
          {filas.map((f) => (
            <tr key={f.jugador.id}>
              <td>{f.posicion}</td>
              <td className="izq">
                <div className="celda-equipo">
                  <span>{f.jugador.nombre}{f.jugador.dorsal !== null && <small> · #{f.jugador.dorsal}</small>}</span>
                </div>
              </td>
              <td className="izq">
                <div className="celda-equipo">
                  {f.equipo.pais.bandera_url && <img src={f.equipo.pais.bandera_url} alt="" />}
                  <span>{f.equipo.pais.nombre} <small>· {f.equipo.ciclo.nombre}</small></span>
                </div>
              </td>
              <td className="pts">{f.total}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}
